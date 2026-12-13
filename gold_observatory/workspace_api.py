"""Bounded workspace routes. Manual replay records never qualify live models."""
import json
import os
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool

from .models import INSTRUMENTS, now_us
from .replay import ReplayInput, load_replay
from .risk_preview import RiskScenario
from .timeframes import VIEW_FRAMES
from .trade_flow import TRADE_FRAMES
from .workspace_store import WorkspaceError


class SavedInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=80)
    revision: int | None = Field(default=None, ge=1)
    payload: dict

    @model_validator(mode='after')
    def bounded(self):
        if len(json.dumps(self.payload, allow_nan=False)) > 180_000:
            raise ValueError('Workspace payload too large')
        return self


class ArchiveInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=1)


def validate_layout(p):
    if set(p) - {'layout', 'panes', 'mode', 'selected', 'splitX', 'splitY', 'links'}:
        raise ValueError('Unknown layout setting')
    panes = p.get('panes', [])
    if not isinstance(panes, list) or not 1 <= len(panes) <= 4:
        raise ValueError('Layouts require 1–4 charts')
    for pane in panes:
        if not isinstance(pane, dict) or pane.get('market') not in INSTRUMENTS or pane.get('frame') not in VIEW_FRAMES and pane.get('frame') not in TRADE_FRAMES:
            raise ValueError('Unsupported saved chart')
        if len(json.dumps(pane)) > 8000:
            raise ValueError('Chart settings exceed their size budget')
    if p.get('mode', 'tiles') not in ('tiles', 'tabs'):
        raise ValueError('Unsupported chart view')
    if not 0 <= p.get('selected', 0) < len(panes):
        raise ValueError('Invalid selected chart')
    for key in ('splitX', 'splitY'):
        if key in p and not 0.2 <= p[key] <= 0.8:
            raise ValueError('Chart split is out of bounds')
    links = p.get('links', {})
    if not isinstance(links, dict) or set(links) - {'symbol', 'time', 'navigation'} or any(type(v) is not bool for v in links.values()):
        raise ValueError('Invalid chart links')
    return p


def install(app):
    def store(): return app.state.workspace_store
    def user(request): return (getattr(request.state, 'access_user', None) or {}).get('username', 'owner')

    @app.exception_handler(WorkspaceError)
    async def workspace_error(request, error):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail': str(error)}, error.status)

    @app.get('/api/workspace/{kind}')
    async def listing(kind: Literal['layouts','risk','sessions'], request: Request):
        return {'items': store().list(user(request), kind)}

    @app.get('/api/workspace/{kind}/{ident}')
    async def item(kind: Literal['layouts','risk','sessions'], ident: str, request: Request):
        return store().get(user(request), kind, ident)

    async def save(kind, body, request, ident=None):
        p = body.payload
        try:
            if kind == 'layouts': p = validate_layout(p)
            elif kind == 'risk':
                p = RiskScenario.model_validate(p).model_dump()
                if p['instrument'] not in INSTRUMENTS: raise ValueError('Unsupported risk market')
            else:
                if set(p) - {'input', 'state', 'notes', 'tags', 'checksum'}: raise ValueError('Unknown replay setting')
                settings = ReplayInput.model_validate(p['input'])
                if settings.before > now_us(): raise ValueError('Replay cutoff must be in the past')
                state = p.get('state', {})
                if not isinstance(state, dict) or set(state)-{'index','manual','pending','ticket','annotations'}: raise ValueError('Invalid replay state')
                if not isinstance(state.get('index',0), int) or not 0 <= state.get('index',0) <= 599: raise ValueError('Invalid replay cursor')
                manual=state.get('manual',[])
                if not isinstance(manual,list) or len(manual)>500 or any(not isinstance(t,dict) or t.get('outcome') not in ('open','stop','target','time_exit','manual_exit','ambiguous','unknown_gap') or t.get('net_r') is not None and not isinstance(t['net_r'],(float,int)) for t in manual):
                    raise ValueError('Invalid declared paper trade history')
                if len(p.get('notes','')) > 4000 or not isinstance(p.get('tags',[]),list) or len(p.get('tags',[]))>12 or any(not isinstance(t,str) or len(t)>32 for t in p.get('tags',[])): raise ValueError('Notes/tags exceed limits')
                if ident:
                    previous = store().get(user(request), kind, ident)['payload']
                    if settings.model_dump() != previous['input']: raise ValueError('Start a new session to change its frozen source')
                    report = previous['report']
                else:
                    rt = app.state.runtime
                    databases = [('live archive',rt.db_path),('research archive',os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3'))]
                    import asyncio
                    lock=getattr(app.state,'replay_lock',None)
                    if lock is None:lock=app.state.replay_lock=asyncio.Lock()
                    if lock.locked():raise HTTPException(409,'Another replay is loading; retry shortly')
                    async with lock:
                        report = await run_in_threadpool(load_replay,databases,os.getenv('GOLD_CANDLE_CACHE','data/candle-downloads/history-cache.sqlite3'),settings)
                if not report.get('bars') or state.get('index',0) >= len(report['bars']): raise ValueError('Replay cursor is outside the frozen source')
                if p.get('checksum') and report.get('checksum') != p['checksum']:
                    raise HTTPException(409,'The saved candle source changed. Reopen replay before saving; current results were not overwritten.')
                cutoff=report['bars'][state.get('index',0)]['end_us']
                for trade in manual:
                    if not isinstance(trade.get('entry_us'),(int,float)) or trade['entry_us']>=cutoff or trade.get('exit_us') is not None and (not isinstance(trade['exit_us'],(int,float)) or trade['exit_us']>cutoff):
                        raise ValueError('Paper history extends beyond the revealed replay close')
                p = {'input': settings.model_dump(), 'report': report, 'state': state,
                     'notes': p.get('notes',''), 'tags': p.get('tags',[]),
                     'cohort': 'declared_manual_replay', 'model_evidence_eligible': False}
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(422, str(e)) from None
        return store().put(user(request), kind, body.name, p, ident, body.revision)

    @app.post('/api/workspace/{kind}', status_code=201)
    async def create(kind: Literal['layouts','risk','sessions'], body: SavedInput, request: Request):
        return await save(kind, body, request)

    @app.put('/api/workspace/{kind}/{ident}')
    async def update(kind: Literal['layouts','risk','sessions'], ident: str, body: SavedInput, request: Request):
        return await save(kind, body, request, ident)

    @app.post('/api/workspace/{kind}/{ident}/archive')
    async def archive(kind: Literal['layouts','risk','sessions'], ident: str, body: ArchiveInput, request: Request):
        return store().archive(user(request), kind, ident, body.revision)
