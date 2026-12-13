"""Authenticated private Telegram setup; account ownership is server supplied."""
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import Field, model_validator
from starlette.concurrency import run_in_threadpool

from .models import StrictModel, FRAMES
from .autonomous import MARKETS
from .telegram_alerts import TelegramError


class BotInput(StrictModel):
    token: str = Field(min_length=25,max_length=180,pattern=r'^\d+:[A-Za-z0-9_-]+$')


class PreferencesInput(StrictModel):
    price_alerts: bool = True
    setup_updates: bool = True
    entry_signals: bool = True
    trade_updates: bool = True
    news_alerts: bool | None = None
    developing_moves: bool | None = None
    instruments: list[str] = Field(max_length=20)
    timeframes: list[str] = Field(max_length=6)

    @model_validator(mode='after')
    def supported(self):
        if any(x not in MARKETS for x in self.instruments) or any(x not in FRAMES for x in self.timeframes):
            raise ValueError('Unsupported alert market or timeframe')
        return self


def install(app,settings):
    def identity(request):
        if not settings.enabled:raise HTTPException(403,'Private account access is required for Telegram setup')
        return request.state.access_user

    def worker():return app.state.runtime.telegram

    def owner(request):
        if identity(request)['role']!='owner':raise HTTPException(403,'Private owner access required')

    @app.get('/notifications')
    async def page(request: Request):
        identity(request)
        return FileResponse(Path(__file__).parent/'static'/'notifications.html')

    @app.get('/api/telegram/me')
    async def me(request: Request):
        u=identity(request);w=worker()
        return {**w.settings.status(u['username']),'username':u['username'],'role':u['role'],
                'delivery':w.status(u['username']),'instruments':list(MARKETS),'timeframes':list(FRAMES)}

    @app.get('/api/telegram/admin')
    async def admin(request: Request):
        owner(request);w=worker();c=w.settings.read()
        return {'accounts':[{'username':u['username'],'role':u['role'],'enabled':bool(u['enabled']),
                            'paired':bool(c.get('user_chat_ids',{}).get(u['username']))} for u in app.state.access.users()]}

    @app.post('/api/telegram/admin/configure')
    async def configure(data: BotInput,request: Request):
        owner(request)
        try:return await run_in_threadpool(worker().settings.configure,data.token)
        except (TelegramError,ValueError) as error:raise HTTPException(400,str(error)) from None

    @app.post('/api/telegram/pair')
    async def pair(request: Request):
        u=identity(request)
        try:return worker().settings.pair(u['username'],u['role'])
        except ValueError as error:raise HTTPException(400,str(error)) from None

    @app.put('/api/telegram/preferences')
    async def preferences(data: PreferencesInput,request: Request):
        who=identity(request)['username'];value=data.model_dump(exclude_none=True)
        previous=worker().settings.preferences(worker().settings.read(),who)
        for key in ('news_alerts','developing_moves'):
            if getattr(data,key) is None:value[key]=previous[key]
        return worker().settings.preferences_update(who,value)

    @app.post('/api/telegram/unlink')
    async def unlink(request: Request):
        return worker().settings.unlink(identity(request)['username'])

    @app.post('/api/telegram/test')
    async def test(request: Request):
        try:return worker().connection_test(identity(request)['username'])
        except ValueError as error:raise HTTPException(400,str(error)) from None

    @app.get('/api/telegram/delivery/{identifier}')
    async def delivery(identifier: str,request: Request):
        u=identity(request);w=worker()
        row=w.store.db.execute('SELECT owner FROM telegram_outbox WHERE id=?',(identifier,)).fetchone()
        if not row or row[0]!=u['username']:raise HTTPException(404,'Delivery not found')
        return {'deliveries':w.deliveries([identifier]).get(identifier,[])}
