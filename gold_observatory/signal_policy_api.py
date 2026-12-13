"""Self-only account signal policies and context. No order endpoints."""
from pathlib import Path

from fastapi import HTTPException,Request
from fastapi.responses import FileResponse
from pydantic import Field

from .models import StrictModel,now_us
from .signal_policy import PolicySettings,AccountState
from .signal_intelligence import correlations,parse_calendar
from .account_import import AccountExport,validate_export


class SettingsInput(StrictModel):
    revision:int=Field(ge=0)
    settings:PolicySettings


class SnapshotInput(StrictModel):
    revision:int=Field(ge=0)
    profile_id:str
    state:AccountState


class CalendarInput(StrictModel):
    text:str=Field(max_length=700000)


class ImportInput(StrictModel):
    revision:int=Field(ge=0)
    profile_id:str
    snapshot:AccountExport


def install(app):
    def user(request):return (getattr(request.state,'access_user',None) or {}).get('username','owner')
    def store():return app.state.signal_policy

    @app.get('/signal-settings')
    @app.get('/settings')
    async def page():return FileResponse(Path(__file__).parent/'static'/'signal-settings.html')

    @app.get('/api/settings/overview')
    async def overview(request:Request):
        from .autonomous import MARKETS
        rt=app.state.runtime;who=user(request)
        identity=getattr(request.state,'access_user',None) or {'role':'owner'}
        data=store().read(who)
        return {'mode':data['settings']['mode'],'profiles':len(data['settings']['profiles']),
                'can_configure_paper':identity['role']=='owner',
                'cost_profiles':[rt.autonomous.profile(m) for m in MARKETS]}

    @app.get('/api/signal-policy')
    async def read(request:Request):
        who=user(request);data=store().read(who)
        return {**data,'assessment':store().evaluate(who),'paper_only':True}

    @app.put('/api/signal-policy')
    async def save(body:SettingsInput,request:Request):
        return store().write(user(request),body.revision,settings=body.settings.model_dump())

    @app.post('/api/signal-policy/account')
    async def account(body:SnapshotInput,request:Request):
        return store().write(user(request),body.revision,account=(body.profile_id,body.state.model_dump()))

    @app.post('/api/signal-policy/calendar-preview')
    async def calendar(body:CalendarInput):
        try:return {'events':parse_calendar(body.text,now_us()),'verified':False}
        except (ValueError,KeyError) as e:raise HTTPException(422,str(e)) from None

    @app.post('/api/signal-policy/account/import')
    async def import_account(body:ImportInput,request:Request):
        who=user(request);data=store().read(who)
        profile=next((p for p in data['settings']['profiles'] if p['id']==body.profile_id),None)
        if not profile:raise HTTPException(404,'Profile not found')
        try:normalized=validate_export(body.snapshot,profile,now_us())
        except ValueError as e:raise HTTPException(422,str(e)) from None
        return store().write(who,body.revision,account=(body.profile_id,normalized['state']),
            account_observed_us=normalized['observed_us'],account_source=normalized['source'],account_ref_hash=normalized['account_ref_hash'])

    @app.get('/api/signal-policy/connection')
    async def connection(request:Request):
        data=store().read(user(request))
        return {'live_connected':False,'read_only_adapter_ready':True,'mt5_requires_terminal_host':True,
                'profiles':{key:{k:value.get(k) for k in ('observed_us','source','account_ref_hash')} for key,value in data['accounts'].items()},
                'message':'No broker account linked. Read-only export adapter and timestamp-preserving imports are ready; account/provider setup is still required.'}

    @app.get('/api/signal-policy/review')
    async def review(request:Request):
        rt=app.state.runtime;now=now_us();who=user(request)
        items=[]
        for source in rt.autonomous.items.values():
            if source.get('stage') in ('expired','cancelled','invalidated','stopped','target_reached','time_exit','suspended'):continue
            policy=app.state.signal_decisions.evaluate(who,source,now)
            items.append({'id':source['id'],'instrument':source['instrument'],'timeframe':source['timeframe'],
                          'side':source['side'],'stage':source['stage'],'policy':policy,
                          'updated_us':source.get('updated_us'), 'reason':source.get('reason',''),
                          'readiness':policy.get('readiness')})
        for identifier,state in rt.entry.states.items():
            if state['stage'] in ('expired','invalidated','target_reached'):continue
            source=app.state.signal_decisions.thesis_source(identifier)
            if source:
                items.append({'id':source['id'],'instrument':source['instrument'],'timeframe':source['timeframe'],
                              'side':source['side'],'stage':state['stage'],'origin':'client_thesis',
                              'policy':app.state.signal_decisions.evaluate(who,source,now)})
        from .setup_history import scan_status
        worker=rt.telegram
        prefs=worker.settings.preferences(worker.settings.read(),who) if hasattr(worker,'settings') else {}
        return {'server_us':now,'assessment':store().evaluate(who,now=now),'items':items,
                'developing_notifications':bool(prefs.get('developing_moves')),
                'engine_status':scan_status(rt,now,items,who),
                'context':{frame:correlations(rt.engine,now,frame) for frame in ('5m','1h')},
                'scope':'Account filter overlays shared experimental setups. Global paper paths are reference simulations, not funded-account positions.'}

    @app.get('/api/signal-policy/decisions')
    async def decisions(request:Request):
        return {'items':app.state.signal_decisions.history(user(request)),
                'scope':'Your notification admission and delivery assessments. UI polling does not reserve risk or write audit rows.'}
