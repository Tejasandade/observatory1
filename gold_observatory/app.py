from __future__ import annotations

import asyncio
import logging
import gzip
import json
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .models import FRAMES, INSTRUMENTS, LevelInput, now_us, digest
from .runtime import Runtime
from .runtime_host import RuntimeHost, route_class
from .drawings import DrawingInput
from .chart_alerts import AlertInput
from .entry_assistant import ThesisInput
from .replay import ReplayInput,load_replay
from .setup_alerts import SetupWatchInput
from .autonomous import CostProfile
from .risk_preview import RiskScenario, preview as risk_preview
from .responsiveness import RequestTiming
from .resource_budget import ResourceBudgetMiddleware
from .workspace_store import WorkspaceStore
from .workspace_api import install as install_workspace
from .signal_policy import SignalPolicyStore
from .signal_policy_api import install as install_signal_policy
from .entry_results_api import install as install_entry_results
from .telegram_api import install as install_telegram
from .timeframes import VIEW_FRAMES
from .trade_flow import TRADE_FRAMES
from .access import AccessSettings, AccessStore, WorkstationSecurity, SESSION_SECONDS
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

STATIC = Path(__file__).parent / "static"


def chart_response(result, request):
    """Compress large chart pages only; never buffer the live event stream."""
    body=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    accepts=False
    for item in request.headers.get('accept-encoding','').lower().split(','):
        parts=[p.strip() for p in item.split(';')]
        if parts[0]!='gzip':continue
        try:accepts=next((float(p[2:]) for p in parts[1:] if p.startswith('q=')),1)>0
        except ValueError:accepts=False
    headers={'Vary':'Accept-Encoding'}
    if accepts and len(body)>4096:
        body=gzip.compress(body,compresslevel=3)
        headers['Content-Encoding']='gzip'
    return Response(body,media_type='application/json',headers=headers)


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=128)
    password: str = Field(min_length=15, max_length=128)


class UserGrant(LoginInput):
    role: str = Field(pattern='^(owner|trader|viewer)$')


class UserAction(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=128)
    action: str = Field(pattern='^(disable|revoke)$')


def create_app(path=None, offline=None, access_settings=None):
    access_settings = access_settings or AccessSettings.from_environment()
    @asynccontextmanager
    async def lifespan(app):
        access = AccessStore(access_settings.database) if access_settings.enabled else None
        app.state.access = access
        app.state.login_lock = asyncio.Lock()
        workspace_path = (':memory:' if str(path)==':memory:' else str(Path(path).with_name(Path(path).stem+'-workspace.sqlite3'))) if path else os.getenv('GOLD_WORKSPACE_DB','data/workspace.sqlite3')
        app.state.workspace_store = WorkspaceStore(workspace_path)
        app.state.signal_policy = SignalPolicyStore(app.state.workspace_store)
        from .event_awareness import calendar_view
        app.state.signal_policy.calendar_provider=calendar_view
        app.state.paper_candidate=None
        app.state.history_slots=asyncio.Semaphore(2)
        from .signal_execution import FeeSchedule
        app.state.execution_fees=FeeSchedule()
        fees_task=None
        awareness_task=None
        try:
            if access and not access.has_owner():
                raise RuntimeError("Private mode requires an owner. Run the access grant command first.")
            def publish(runtime):
                from .signal_review import SignalReview
                app.state.signal_decisions = SignalReview(app.state.signal_policy,runtime,app.state.execution_fees)
                from .watch_lifecycle import ObservedAutonomous
                lifecycle=app.state.signal_decisions.watch_lifecycle
                runtime.autonomous=ObservedAutonomous(runtime.autonomous,lifecycle)
                runtime.telegram.accounts = (lambda: {u['username']:u for u in access.users()}) if access else None
                runtime.telegram.signal_policy = app.state.signal_decisions.delivery
                runtime.telegram.signal_admit = app.state.signal_decisions.admit
                runtime.telegram.watch_policy = app.state.signal_decisions.watch
                runtime.telegram.watch_signal_current = lambda identifier:lifecycle.current(runtime.autonomous.items.get(identifier),now_us())
                from .signal_execution import opportunity
                runtime.telegram.watch_economics = lambda source,stamp:({'status':'infeasible','reason':'Watch objective was observed before entry.'} if lifecycle.get(source,stamp) else opportunity(source,app.state.execution_fees.snapshot(source['instrument'],stamp),runtime.products.get(source['instrument'],{}),runtime.autonomous.profile(source['instrument']),stamp))
                def objective_notice(source,stamp):
                    from .developing_alerts import rows
                    # The copied notification clock is the observation time;
                    # the frozen source and journal transition are untouched.
                    notification={**source,'updated_us':stamp}
                    config=runtime.telegram.settings.read()
                    for row in rows(runtime.telegram,notification,config):runtime.telegram.enqueue(row,config)
                lifecycle.notify=objective_notice
                runtime.setup_alerts.decision_source = app.state.signal_decisions.watch_source
                app.state.runtime = runtime
                if not runtime.offline:
                    from .paper_candidate_service import CandidateService
                    service=CandidateService(runtime.db_path,lambda:host.health())
                    runtime._candidate_code_identity=digest(service.loaded_code_hashes)
                    app.state.paper_candidate=service
                    service.start()
                    if str(runtime.db_path) != ':memory:':
                        from .trend_paper import TrendPaper
                        database = Path(runtime.db_path)
                        try:
                            runtime.trend_paper = TrendPaper(database.with_name(database.stem + '-trend-paper.sqlite3'))
                        except sqlite3.Error:
                            runtime.trend_paper = None
                            logging.getLogger(__name__).exception('Trend paper journal could not open')
            host = RuntimeHost(lambda: Runtime(path, offline),
                               publish=publish,
                               telemetry_path=os.getenv('GOLD_RUNTIME_STATUS','artifacts/runtime-status.json') if path is None and not offline else None)
            app.state.runtime_host = host
            if not (offline if offline is not None else os.getenv('GOLD_OFFLINE')=='1'):
                fees_task=asyncio.create_task(app.state.execution_fees.maintain())
                from .event_awareness import maintain as maintain_awareness
                awareness_task=asyncio.create_task(maintain_awareness())
            host.start()
            # Offline fixtures are immediately usable. Live archive replay runs
            # behind the already-serving login/readiness page.
            if offline:
                await host.wait_ready()
            try:
                yield
            finally:
                if app.state.paper_candidate:
                    await asyncio.to_thread(app.state.paper_candidate.stop)
                await host.stop()
        finally:
            if awareness_task:
                awareness_task.cancel()
                try:await awareness_task
                except asyncio.CancelledError:pass
            if fees_task:
                fees_task.cancel()
                try:await fees_task
                except asyncio.CancelledError:pass
            app.state.workspace_store.close()
            if access:
                access.close()

    app = FastAPI(title="Gold Observatory", version="0.17.0", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.router.route_class = route_class(app)
    install_workspace(app)
    install_signal_policy(app)
    install_entry_results(app)
    from .paper_candidate_api import install as install_paper_candidate
    install_paper_candidate(app)
    install_telegram(app,access_settings)
    hosts = ["localhost", "127.0.0.1", "[::1]", "testserver"]
    if access_settings.enabled:
        from urllib.parse import urlsplit
        hosts.append(urlsplit(access_settings.origin).hostname)
    # Private middleware enforces the exact managed public origin and optional
    # exact loopback origin on every request, including after tunnel rotation.
    if not access_settings.enabled:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    app.add_middleware(ResourceBudgetMiddleware)
    app.add_middleware(WorkstationSecurity, settings=access_settings)
    app.add_middleware(RequestTiming)

    @app.exception_handler(RequestValidationError)
    async def safe_validation(request: Request, error: RequestValidationError):
        if request.url.path == '/api/access/login' or request.url.path.startswith('/api/access/admin/'):
            return JSONResponse({'detail':'Invalid sign-in request'}, 422)
        # Pydantic otherwise includes the rejected input in its response. Keep
        # locations/messages useful without reflecting credentials or payloads.
        return JSONResponse({'detail':[{'loc':e['loc'], 'msg':e['msg'], 'type':e['type']} for e in error.errors()]}, 422)

    @app.get('/login')
    async def login_page():
        return FileResponse(STATIC / 'login.html') if access_settings.enabled else RedirectResponse('/')

    @app.get('/status')
    async def service_status():
        # Public readiness only: no market data, account or queue information.
        health=app.state.runtime_host.health()['runtime'];state=health['state']
        return JSONResponse({'state':state,'ready':state=='ready','processing_age_s':health['heartbeat_age_s'],'updated_us':now_us()},
                            headers={'Cache-Control':'no-store'})

    @app.post('/api/access/login')
    async def login(credentials: LoginInput, request: Request):
        if not access_settings.enabled:
            raise HTTPException(403, 'Private access is not enabled on this local workstation')
        # One expensive password verification at a time bounds memory use and
        # keeps the market event loop free. Limits also persist across restarts.
        async with app.state.login_lock:
            token, result = await run_in_threadpool(app.state.access.login, credentials.username, credentials.password)
        if result == 'limited':
            return JSONResponse({'detail':'Too many sign-in attempts. Try again later.'}, 429, headers={'Retry-After':'900'})
        if not token:
            raise HTTPException(401, 'Sign-in failed')
        cfg = request.state.access_settings
        response = JSONResponse({'status':'signed_in'})
        response.set_cookie(cfg.cookie, token, max_age=SESSION_SECONDS,
                            httponly=True, secure=cfg.secure, samesite='strict', path='/')
        return response

    @app.get('/api/access/me')
    async def access_me(request: Request):
        if not access_settings.enabled:
            return {'enabled':False, 'role':'owner', 'workspace':'Local workstation', 'live_transport':access_settings.live_transport}
        user = request.state.access_user
        return {'enabled':True, 'username':user['username'], 'role':user['role'],
                'expires':user['expires'], 'workspace':access_settings.workspace, 'live_transport':access_settings.live_transport}

    @app.post('/api/access/logout')
    async def logout(request: Request):
        if not access_settings.enabled:
            raise HTTPException(403, 'Private access is not enabled')
        cfg = request.state.access_settings
        app.state.access.logout(request.cookies.get(cfg.cookie))
        response = JSONResponse({'status':'signed_out'})
        response.delete_cookie(cfg.cookie, path='/', secure=cfg.secure,
                               httponly=True, samesite='strict')
        return response

    def owner(request):
        if not access_settings.enabled or request.state.access_user['role'] != 'owner':
            raise HTTPException(403, 'Private owner access required')
        return request.state.access_user['username']

    @app.get('/api/trend-paper')
    async def trend_paper(request: Request):
        owner(request)
        service = getattr(getattr(app.state, 'runtime', None), 'trend_paper', None)
        if service is None:
            return {'status': 'unavailable', 'mode': 'independent_paper'}
        return service.snapshot()

    @app.get('/owner')
    async def owner_page(request: Request):
        owner(request)
        return FileResponse(STATIC / 'owner.html')

    @app.get('/api/access/admin/users')
    async def access_users(request: Request):
        owner(request)
        return {'users':app.state.access.users(), 'workspace':access_settings.workspace,
                'audit':app.state.access.audit_history()}

    @app.post('/api/access/admin/users', status_code=201)
    async def grant_user(credentials: UserGrant, request: Request):
        actor = owner(request)
        try:
            async with app.state.login_lock:
                await run_in_threadpool(app.state.access.grant, credentials.username, credentials.password, credentials.role, False, actor)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        return {'status':'granted'}

    @app.put('/api/access/admin/users')
    async def reset_user(credentials: UserGrant, request: Request):
        actor = owner(request)
        if not any(u['username'] == credentials.username.strip().lower() for u in app.state.access.users()):
            raise HTTPException(404, 'User does not exist')
        try:
            async with app.state.login_lock:
                await run_in_threadpool(app.state.access.grant, credentials.username, credentials.password, credentials.role, True, actor)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        return {'status':'reset', 'sessions':'revoked'}

    @app.post('/api/access/admin/action')
    async def user_action(action: UserAction, request: Request):
        actor = owner(request)
        try:
            app.state.access.revoke(action.username, action.action == 'disable', actor)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        return {'status':action.action, 'sessions':'revoked'}

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/instruments")
    async def instruments():
        return {"instruments": list(INSTRUMENTS.values())}

    @app.get("/api/state")
    async def state(instrument: str = "delta:PAXGUSD", timeframe: str = "1m"):
        if instrument not in INSTRUMENTS or not (timeframe in VIEW_FRAMES or instrument.startswith('delta:') and timeframe in TRADE_FRAMES):
            raise HTTPException(400, "Unsupported instrument or timeframe")
        result = app.state.runtime.snapshot(instrument, timeframe)
        result['delivery'] = {'live_transport':access_settings.live_transport, 'poll_interval_ms':1000}
        return result

    @app.get("/api/health")
    async def health():
        value = app.state.runtime_host.health()
        return JSONResponse(value, status_code=200 if value['status']=='running' else 503)

    from .reliability import install as install_reliability
    install_reliability(app)

    @app.get('/api/readiness')
    async def readiness():
        value = app.state.runtime_host.health()
        return JSONResponse({'status': value['status'], 'runtime': value['runtime']},
                            status_code=200 if value['runtime']['state']=='ready' else 503,
                            headers={'Cache-Control':'no-store'})

    @app.get('/api/live')
    async def live(request: Request, instrument: str='delta:PAXGUSD', timeframe: str='1m'):
        if instrument not in INSTRUMENTS or not (timeframe in VIEW_FRAMES or instrument.startswith('delta:') and timeframe in TRADE_FRAMES):
            raise HTTPException(400, 'Unsupported instrument or timeframe')
        host = app.state.runtime_host
        async def stream():
            while not await request.is_disconnected():
                if access_settings.enabled and not app.state.access.authenticate_hash(request.state.access_session_hash):
                    yield 'event: access-revoked\ndata: {}\n\n'
                    break
                yield 'data: '+json.dumps(await host.live(instrument,timeframe),allow_nan=False,separators=(',',':'))+'\n\n'
                await asyncio.sleep(.5)
        return StreamingResponse(stream(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no','Cache-Control':'no-store'})

    @app.get('/api/live-snapshot')
    async def live_snapshot(instrument: str='delta:PAXGUSD', timeframe: str='1m'):
        if instrument not in INSTRUMENTS or not (timeframe in VIEW_FRAMES or instrument.startswith('delta:') and timeframe in TRADE_FRAMES):
            raise HTTPException(400, 'Unsupported instrument or timeframe')
        return await app.state.runtime_host.live(instrument, timeframe)

    @app.get('/api/quant')
    async def quant(instrument: str='delta:PAXGUSD', timeframe: str='1m', level: float|None=None,
                    invalidation: float|None=None, horizon: int=6, compare: str=''):
        from .forecast import MODELS
        from .forecast_intervals import DEFAULT_COMPARE
        import math
        if instrument not in INSTRUMENTS or timeframe not in VIEW_FRAMES:
            raise HTTPException(400, 'Unsupported market or interval')
        if not 2 <= horizon <= 12 or any(v is not None and (not math.isfinite(v) or not 0 < v < 1e10) for v in (level,invalidation)):
            raise HTTPException(400, 'Invalid level or forecast horizon')
        comparison_frames=list(dict.fromkeys(compare.split(',') if compare else DEFAULT_COMPARE))
        if len(comparison_frames)>12 or any(f not in VIEW_FRAMES for f in comparison_frames):
            raise HTTPException(400,'Choose up to twelve supported comparison intervals')
        rt = app.state.runtime
        blocked = 'Offline archive' if rt.offline else rt.fatal or rt.broker_blocks().get(instrument)
        if not blocked:rt.forecasts.intervals.touch(instrument,timeframe)
        current = rt.forecasts.snapshot(instrument, timeframe)
        live = rt.live_chart.snapshot(rt.engine, instrument, timeframe, now_us(), bool(blocked))
        estimate = rt.forecasts.nowcast(instrument, timeframe, live, level, invalidation, min(6,horizon))
        research = rt.forecasts.research.snapshot(instrument, timeframe, now_us())
        minute_model = rt.forecasts.minute_model.snapshot(instrument,timeframe,now_us())
        price_projection = rt.forecasts.price_ranges.snapshot(instrument,timeframe,now_us())
        flow_model = rt.forecasts.flow_model.snapshot(instrument,timeframe,now_us())
        joint_model = rt.forecasts.joint_model.snapshot(instrument,timeframe,now_us())
        if level is not None and research.get('id'):
            research['level_estimate'] = rt.forecasts.research.probe(research,level,invalidation,min(horizon,len(research['points'])))
        if blocked:
            current['status'] = 'blocked'
            current['message'] = blocked
            estimate = {'status': 'blocked', 'message': blocked, 'execution_eligible': False}
            research = {'status': 'blocked', 'message': blocked, 'execution_eligible': False}
            minute_model = {'status':'blocked','message':blocked,'execution_eligible':False}
            price_projection = {'status':'blocked','message':blocked,'execution_eligible':False}
            flow_model = {'status':'blocked','message':blocked,'execution_eligible':False}
            joint_model = {'status':'blocked','message':blocked,'execution_eligible':False}
        metrics = (current.get('diagnostic') or {}).get('metrics', {})
        demonstrated = metrics.get('brier_skill', 0) is not None and metrics.get('brier_skill', 0) > 0 and metrics.get('mae', float('inf')) < metrics.get('naive_mae', 0)
        comparison=rt.forecasts.intervals.comparison(instrument,comparison_frames) if not blocked else {
            'items':[],'catalog':[],'server_us':now_us(),'message':blocked,'execution_eligible':False}
        return {'forecast': current, 'nowcast': estimate, 'research': research, 'models': MODELS, 'refresh_ms': 3000,
                'timeframe_outlook':comparison,
                'minute_model':minute_model,
                'price_projection':price_projection,
                'flow_model':flow_model,
                'joint_model':joint_model,
                'forward_quality':rt.forecasts.forward_quality(instrument,timeframe),
                'quality': {'status': 'candidate_only' if demonstrated else 'no_demonstrated_edge',
                            'label': 'Research candidate; forward validation pending' if demonstrated else 'No demonstrated advantage over baseline',
                            'live_estimate_validated': False, 'execution_eligible': False},
                'frames': [{'timeframe': f, 'status': rt.forecasts.snapshot(instrument, f)['status'],
                            'id': rt.forecasts.cache.get((instrument, f), {}).get('id')}
                           for f in FRAMES],
                'paper': rt.autonomous.snapshot(rt.engine, instrument, now_us(), blocked,
                    product=rt.products.get(instrument, {})),
                'execution': {'mode': 'research_and_paper', 'live_orders_enabled': False,
                              'forecast_controls_paper': False,
                              'reason': 'Forecasts are measured experiments. Paper plans use the existing independent rules and explicit cost profile. Live execution is not connected.'}}

    @app.get('/api/forecasts/history')
    async def forecast_history(instrument: str='delta:PAXGUSD', timeframe: str='1m', limit: int=20):
        from .forecast import MARKETS, summarize
        if instrument not in MARKETS or timeframe not in VIEW_FRAMES or not 1 <= limit <= 60:
            raise HTTPException(400, 'Unsupported forecast history request')
        items = app.state.runtime.forecasts.journal.history(instrument, timeframe, limit)
        outcomes = [x['outcome'] for x in items if x['outcome']]
        forward = [x for x in outcomes if x.get('observation_mode') == 'later_recorded_closed_candles']
        from .forecast import VERSION
        # Different methods and update policies must not share an accuracy score.
        by_model = {version: summarize([x for x in forward if x.get('model_version') == version])
                    for version in sorted({x['forecast']['model_version'] for x in items})}
        return {'items': items, 'metrics': by_model.get(VERSION, {'scored_targets': 0}), 'metrics_by_model': by_model,
                'resolved_origins': sum(x['status'] == 'resolved' for x in forward),
                'unknown_origins': sum(x['status'] != 'resolved' for x in outcomes),
                'reconstructed_origins': sum(x.get('observation_mode') == 'after_restart_reconstruction' for x in outcomes),
                'note': 'Metrics use the displayed recent forward origins only; restarted reconstructions are excluded. Targets and successive origins overlap. These are candle forecast scores, not trade returns.'}

    @app.post('/api/quant/risk-preview')
    async def quant_risk_preview(scenario: RiskScenario):
        from .autonomous import quote_for
        if scenario.instrument not in INSTRUMENTS:
            raise HTTPException(400,'Unsupported risk-preview market')
        rt = app.state.runtime
        quote = quote_for(rt.engine,scenario.instrument,now_us())
        fresh = (not rt.offline and not rt.fatal and not rt.broker_blocks().get(scenario.instrument)
                 and quote.get('fresh',False) and 0<=quote.get('age_s',999)<=5 and 0<=quote.get('receipt_age_s',999)<=5)
        return risk_preview(scenario,bool(fresh))

    @app.get('/api/chart-history')
    async def chart_history(request:Request,instrument:str='delta:PAXGUSD',timeframe:str='1m',before:int=0,around:int=0,limit:int=300):
        import os
        from starlette.concurrency import run_in_threadpool
        from .chart_history import history_page, read_count
        if timeframe in TRADE_FRAMES and instrument in INSTRUMENTS and instrument.startswith('delta:') and 1<=limit<=300 and before>=0 and not around:
            flow=app.state.runtime.flow_snapshot(instrument,timeframe,before,limit)
            candles=[b for b in flow['bars'] if b['complete']]
            return {'instrument':instrument,'timeframe':timeframe,'candles':candles,'features':[],
                'has_more':bool(candles) and candles[0]['start_us']>(flow['capture_start_us'] or 0),
                'next_before':candles[0]['start_us'] if candles and candles[0]['start_us']>(flow['capture_start_us'] or 0) else None,
                'sources':['captured Delta websocket receipts'],'note':flow['note'],'flow':flow}
        if instrument not in INSTRUMENTS or timeframe not in VIEW_FRAMES or not 1<=limit<=600 or min(before,around)<0 or (before and around) or max(before,around)>now_us()+60_000_000:
            raise HTTPException(400,'Invalid chart history request')
        live=str(app.state.runtime.store.db.execute('PRAGMA database_list').fetchone()[2])
        research=os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3')
        archives=[('live archive',live),('research archive',research)]
        download_cache=os.getenv('GOLD_CANDLE_CACHE','data/candle-downloads/history-cache.sqlite3')
        result=await run_in_threadpool(history_page,archives,instrument,timeframe,before,around,limit,download_cache)
        provider_history=None
        if instrument.startswith('mt5:') and not app.state.runtime.offline and len(result['candles'])<limit:
            from .timeframes import base_frame,broker_bounds
            base=base_frame(instrument,timeframe)
            seconds=VIEW_FRAMES[timeframe][0] or int(timeframe[:-1])*31*86400
            base_seconds=VIEW_FRAMES[base][0] or 31*86400
            cutoff=min(before or now_us(),now_us())
            if around:
                cutoff=min(broker_bounds(around+10800_000_000,timeframe)[1]-10800_000_000,now_us())
            provider_history=await app.state.runtime.request_broker_history(base,cutoff,min(740,read_count(instrument,timeframe,limit)))
            result=await run_in_threadpool(history_page,archives,instrument,timeframe,before,around,limit,download_cache)
        if instrument.startswith('delta:') and len(result['candles'])<limit:
            from .chart_downloads import download_page
            from .timeframes import base_frame, bounds
            cutoff=min(before or now_us(),now_us())
            if around:cutoff=min(bounds(around,timeframe)[1],now_us())
            base=base_frame(instrument,timeframe)
            seconds=VIEW_FRAMES[timeframe][0] or int(timeframe[:-1])*31*86400
            provider_history=await download_page(app.state.runtime,instrument,base,cutoff,read_count(instrument,timeframe,limit))
            if provider_history['status']=='complete':
                result=await run_in_threadpool(history_page,archives,instrument,timeframe,before,around,limit,download_cache)
        result['provider_history']=provider_history
        result['load_delay_ms']=3600 if provider_history else 250
        return chart_response(result,request)

    @app.put('/api/autonomous/cost-profile')
    async def cost_profile(profile: CostProfile):
        return app.state.runtime.autonomous.configure(profile.model_dump())

    @app.post('/api/replay')
    async def replay_research(body:ReplayInput,request:Request):
        import os
        if body.before>now_us():raise HTTPException(400,'Replay cutoff must be in the past')
        runtime=app.state.runtime
        # Bound expensive requests without blocking capture or writing live evidence.
        lock=getattr(app.state,'replay_lock',None)
        if lock is None:lock=app.state.replay_lock=asyncio.Lock()
        if lock.locked():raise HTTPException(409,'Another replay is loading; retry shortly')
        async with lock:
            databases=[('live archive',runtime.db_path),('research archive',os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3'))]
            result=await run_in_threadpool(load_replay,databases,os.getenv('GOLD_CANDLE_CACHE','data/candle-downloads/history-cache.sqlite3'),body)
        return chart_response(result,request)

    @app.get('/api/performance')
    async def performance(instrument:str='delta:PAXGUSD'):
        from .performance import forward_report
        if instrument not in INSTRUMENTS:raise HTTPException(400,'Unknown market')
        return forward_report(app.state.runtime.store,instrument)

    @app.get('/api/replay-flow')
    async def replay_flow(request:Request,instrument:str,timeframe:str,start:int,end:int,limit:int=600):
        from .replay_flow import recorded_flow
        if instrument not in INSTRUMENTS or not instrument.startswith('delta:') or timeframe not in FRAMES or not 1<=limit<=600 or start<=0 or end<=start or end>now_us():
            raise HTTPException(400,'Choose a bounded past Delta replay window')
        if end-start>FRAMES[timeframe]*1_000_000*600:
            raise HTTPException(400,'Replay receipt window exceeds 600 intervals')
        rt=app.state.runtime
        database=str(rt.store.db.execute('PRAGMA database_list').fetchone()[2])
        if not database:raise HTTPException(409,'Saved receipt archive unavailable')
        result=await run_in_threadpool(recorded_flow,database,instrument,timeframe,start,end,limit,rt.products.get(instrument,{}).get('tick_size') or .01)
        return chart_response(result,request)

    @app.get('/api/data-coverage')
    async def selected_coverage(instrument:str='delta:PAXGUSD',timeframe:str='1m',start:int=0):
        import os
        from .data_coverage import interval_coverage
        from .chart_history import history_page
        if instrument not in INSTRUMENTS or timeframe not in FRAMES or start<=0 or start>now_us():raise HTTPException(400,'Select a past native-frame candle')
        rt=app.state.runtime
        page=await run_in_threadpool(history_page,[('live archive',rt.db_path),('research archive',os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3'))],instrument,timeframe,0,start,1,os.getenv('GOLD_CANDLE_CACHE','data/candle-downloads/history-cache.sqlite3'))
        candle=next((c for c in page['candles'] if c['start_us']==start),None)
        if not candle:raise HTTPException(404,'This candle is not in local history')
        return interval_coverage(rt.store,instrument,start,candle['end_us'],candle.get('volume'))

    @app.get('/api/coverage-window')
    async def coverage_timeline(instrument:str='delta:PAXGUSD',timeframe:str='1m',start:int=0,end:int=0,bins:int=48):
        from .coverage_window import coverage_window
        if instrument not in INSTRUMENTS or timeframe not in FRAMES or start<=0 or end<=start or end>now_us() or end-start>600*FRAMES[timeframe]*1_000_000 or not 1<=bins<=96:
            raise HTTPException(400,'Choose a closed window of at most 600 native candles')
        rt=app.state.runtime
        if not hasattr(rt,'_coverage_lock'):rt._coverage_lock=asyncio.Lock()
        if rt._coverage_lock.locked():raise HTTPException(503,'Coverage read is busy; retry shortly',headers={'Retry-After':'2'})
        async with rt._coverage_lock:
            try:return await run_in_threadpool(coverage_window,rt.db_path,os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3'),os.getenv('GOLD_CANDLE_CACHE','data/candle-downloads/history-cache.sqlite3'),instrument,timeframe,start,end,bins)
            except sqlite3.OperationalError:raise HTTPException(503,'Coverage read timed out; try a smaller window',headers={'Retry-After':'2'})

    @app.get('/api/setup-watches')
    async def setup_watches(request:Request,since:int=0):
        user=getattr(request.state,'access_user',None);owner=user['username'] if user else 'owner'
        rt=app.state.runtime
        notifications=rt.setup_alerts.notifications(owner,since)
        notifications=[{**row,'signal_decision':app.state.signal_decisions.watch(owner,row)} for row in notifications]
        return {'items':rt.setup_alerts.rows(owner),'notifications':notifications,'deliveries':rt.telegram.deliveries([x['id'] for x in notifications]),'telegram':rt.telegram.status(owner)}

    @app.post('/api/setup-watches',status_code=201)
    async def add_setup_watch(body:SetupWatchInput,request:Request):
        user=getattr(request.state,'access_user',None);owner=user['username'] if user else 'owner';rt=app.state.runtime
        source=rt.entry.states.get(body.source_id) if body.source=='thesis' else rt.autonomous.items.get(body.source_id)
        if source is None:raise HTTPException(404,'Active setup not found')
        try:return rt.setup_alerts.create(body.model_dump(),owner,source)
        except ValueError as error:raise HTTPException(409,str(error))

    @app.post('/api/setup-watches/{identifier}/archive')
    async def remove_setup_watch(identifier:str,request:Request):
        user=getattr(request.state,'access_user',None);owner=user['username'] if user else 'owner'
        if not app.state.runtime.setup_alerts.delete(identifier,owner):raise HTTPException(404,'Setup watch not found')
        return {'status':'removed'}

    @app.get('/api/order-flow')
    async def order_flow(request:Request,instrument:str='delta:PAXGUSD',timeframe:str='1m',before:int=0,limit:int=120,details:bool=True):
        if not instrument.startswith('delta:') or instrument not in INSTRUMENTS or timeframe not in {*VIEW_FRAMES,*TRADE_FRAMES} or before<0 or not 1<=limit<=600:
            raise HTTPException(400,'Captured trade views require a Delta instrument and supported interval')
        # Historical footprints can aggregate many receipts. Never monopolize
        # the capture loop or share its writer connection with the SQL worker.
        import asyncio
        import sqlite3
        from starlette.concurrency import run_in_threadpool
        from .trade_flow import read_snapshot
        rt=app.state.runtime
        path=rt.store.db.execute('PRAGMA database_list').fetchone()[2]
        if not path:
            return chart_response(rt.flow_snapshot(instrument,timeframe,before,limit),request)
        if not hasattr(rt,'_flow_read_lock'):rt._flow_read_lock=asyncio.Lock()
        tick=rt.products.get(instrument,{}).get('tick_size') or (.5 if instrument=='delta:BTCUSD' else .1)
        # Browser aborts do not necessarily cancel an ASGI request. Never let
        # retries wait minutes behind one expensive historical aggregation.
        try:
            await asyncio.wait_for(rt._flow_read_lock.acquire(),timeout=.05)
        except asyncio.TimeoutError:
            raise HTTPException(503,'Trade history is busy; retry shortly.',headers={'Retry-After':'2'})
        try:
            body=await run_in_threadpool(read_snapshot,path,instrument,timeframe,tick,before,limit,details=details)
        except sqlite3.OperationalError:
            raise HTTPException(503,'Captured history read timed out; retry a smaller window.',headers={'Retry-After':'2'})
        finally:
            rt._flow_read_lock.release()
        return chart_response(body,request)

    @app.get('/api/depth-snapshot')
    async def latest_depth(instrument:str='delta:PAXGUSD'):
        from .depth_snapshot import snapshot
        if instrument not in INSTRUMENTS or not instrument.startswith('delta:'):
            raise HTTPException(400,'Choose a Delta market for exchange depth')
        return snapshot(app.state.runtime,instrument,now_us())

    @app.get('/api/depth-history')
    async def recorded_depth(request:Request,instrument:str='delta:PAXGUSD',start:int=0,end:int=0,limit:int=1200,price_min:float=0,price_max:float=0):
        import math
        from .depth_history import depth_history
        if instrument not in INSTRUMENTS or not instrument.startswith('delta:') or not 1<=limit<=1200 or start<=0 or end<=start or end-start>366*86400_000_000 or end>now_us()+60_000_000:
            raise HTTPException(400,'Recorded Delta depth requires a bounded past chart window')
        database=str(app.state.runtime.store.db.execute('PRAGMA database_list').fetchone()[2])
        if not math.isfinite(price_min+price_max) or bool(price_min)!=bool(price_max) or price_min<0 or price_max and price_max<=price_min:
            raise HTTPException(400,'Invalid displayed depth price window')
        result=await run_in_threadpool(depth_history,database,instrument,start,end,limit,price_min,price_max)
        return chart_response(result,request)

    @app.get('/api/candle-audit')
    async def audit_candle(request:Request,instrument:str='delta:PAXGUSD',timeframe:str='1m',start:int=0):
        import os
        from .candle_audit import candle_audit
        if instrument not in INSTRUMENTS or timeframe not in VIEW_FRAMES or start<=0 or start>now_us():
            raise HTTPException(400,'Choose a supported past candle')
        rt=app.state.runtime
        result=await run_in_threadpool(candle_audit,[('live archive',rt.db_path),('research archive',os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3'))],instrument,timeframe,start,os.getenv('GOLD_CANDLE_CACHE','data/candle-downloads/history-cache.sqlite3'))
        return chart_response(result,request)

    @app.get('/api/chart-alerts')
    async def chart_alerts(request: Request,instrument: str='mt5:GOLD.i#'):
        if instrument not in INSTRUMENTS and instrument!='all':
            raise HTTPException(400,'Unknown market')
        runtime=app.state.runtime
        items=runtime.chart_alerts.rows(None if instrument=='all' else instrument)
        user=getattr(request.state,'access_user',None)
        if user and user['role']!='owner':
            items=[r for r in items if r.get('owner_username','owner')==user['username']]
        return {'items':items,'watches':runtime.chart_alerts.watches(items),
                'telegram':runtime.telegram.status(user['username'] if user else None),'deliveries':runtime.telegram.deliveries([r['id'] for r in items]),
                'basis':'Fresh same-market bid/ask crossings; Delta uses displayed top of book. One shot, no historical reconstruction.'}

    @app.post('/api/chart-alerts',status_code=201)
    async def add_chart_alert(body: AlertInput,request: Request):
        try:
            user=getattr(request.state,'access_user',None)
            return app.state.runtime.chart_alerts.create({**body.model_dump(),'owner_username':user['username'] if user else 'owner'})
        except ValueError as error:
            raise HTTPException(409,str(error))

    @app.post('/api/chart-alerts/{identifier}/archive')
    async def cancel_chart_alert(identifier: str,request: Request):
        user=getattr(request.state,'access_user',None)
        existing=next((r for r in app.state.runtime.chart_alerts.rows() if r['id']==identifier),None)
        if user and user['role']!='owner' and existing and existing.get('owner_username','owner')!=user['username']:
            raise HTTPException(404,'Alert not found')
        row=app.state.runtime.chart_alerts.archive(identifier)
        if row is None:raise HTTPException(404,'Alert not found')
        return row

    async def autonomous_history(instrument: str='mt5:GOLD.i#', before: int=0, scope: str='all'):
        if instrument not in INSTRUMENTS or before<0 or scope not in ('all','paper'):
            raise HTTPException(400,'Invalid independent history request')
        from .setup_history import page,page_path
        rt=getattr(app.state,'runtime',None)
        if rt is None:raise HTTPException(503,'History is loading; retry after the service is ready')
        if rt.db_path==':memory:':
            async def memory_page():return page(rt.store.db,instrument,before,scope)
            return await app.state.runtime_host.call(memory_page)
        try:
            async with app.state.history_slots:
                return await run_in_threadpool(page_path,rt.db_path,instrument,before,scope)
        except sqlite3.OperationalError:raise HTTPException(503,'History is busy; please retry') from None
    # History has its own read connection. Security middleware still applies;
    # the route does not queue disk work on the live market actor.
    app.router.add_api_route('/api/autonomous/history',autonomous_history,methods=['GET'],route_class_override=APIRoute)

    @app.get('/api/autonomous/evidence/{identifier}')
    async def autonomous_evidence(identifier: str):
        row=app.state.runtime.store.db.execute('SELECT body FROM decision_evidence WHERE id=?',(identifier,)).fetchone()
        if not row:raise HTTPException(404,'Decision evidence not found')
        return json.loads(row[0])

    @app.get('/api/autonomous/trace/{identifier}')
    async def autonomous_trace(identifier: str, before: int=0):
        if len(identifier)>64 or before<0:
            raise HTTPException(400,'Invalid lifecycle request')
        return app.state.runtime.store.autonomous_trace(identifier,before)

    @app.post("/api/levels", status_code=201)
    async def create_level(level: LevelInput):
        level_id = str(uuid4())
        app.state.runtime.store.add_level(level.model_dump(), level_id, now_us())
        return {"id": level_id}

    def validate_thesis(thesis, runtime):
        if thesis.drawing_id:
            d = next((d for d in runtime.store.drawings() if d['id'] == thesis.drawing_id and d['status'] == 'active'), None)
            if not d or d['instrument'] != thesis.instrument or d['kind'] not in ('horizontal', 'rectangle'):
                raise HTTPException(400, 'Select an active same-market level or zone')

    @app.post('/api/theses', status_code=201)
    async def create_thesis(thesis: ThesisInput):
        runtime = app.state.runtime
        if len(runtime.entry.items) >= 50:
            raise HTTPException(409, 'Archive older theses before adding more (50 active limit)')
        validate_thesis(thesis, runtime)
        return runtime.entry.put(thesis.model_dump())

    @app.put('/api/theses/{identifier}')
    async def update_thesis(identifier: str, thesis: ThesisInput):
        runtime = app.state.runtime
        if identifier not in runtime.entry.items:
            raise HTTPException(404, 'Active thesis not found')
        validate_thesis(thesis, runtime)
        return runtime.entry.put(thesis.model_dump(), identifier)

    @app.post('/api/theses/{identifier}/archive')
    async def archive_thesis(identifier: str):
        if not app.state.runtime.entry.archive(identifier):
            raise HTTPException(404, 'Active thesis not found')
        return {'status': 'archived'}

    @app.get('/api/methodology')
    async def methodology(instrument:str='delta:PAXGUSD',leg_id:str=''):
        import os
        import time
        from starlette.concurrency import run_in_threadpool
        from .methodology_history import archive_leg
        if instrument not in INSTRUMENTS or len(leg_id)>64:
            raise HTTPException(400,'Invalid methodology request')
        runtime=app.state.runtime
        async with runtime._mtl_lock:
            leg=next((d for d in runtime.store.drawings() if d['status']=='active' and d['kind']=='leg' and d['instrument']==instrument and (not leg_id or d['id']==leg_id)),None)
            if not leg:
                raise HTTPException(404,'Draw an A–B leg first. Archived legs do not produce overlays.')
            key=(leg['id'],leg['created_us'])
            cached=runtime._mtl_cache.get(key)
            if cached and time.monotonic()-cached[0]<60:
                return cached[1]
            live=str(runtime.store.db.execute('PRAGMA database_list').fetchone()[2])
            result=await run_in_threadpool(archive_leg,[('live archive',live),('research archive',os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3'))],instrument,leg)
            if len(runtime._mtl_cache)>=4:
                runtime._mtl_cache.pop(next(iter(runtime._mtl_cache)))
            runtime._mtl_cache[key]=(time.monotonic(),result)
            return result

    @app.post("/api/levels/{level_id}/archive")
    async def archive_level(level_id: str):
        if not app.state.runtime.store.archive_level(level_id):
            raise HTTPException(404, "Level not found")
        return {"status": "archived"}

    @app.post("/api/drawings", status_code=201)
    async def create_drawing(drawing: DrawingInput):
        store = app.state.runtime.store
        if len([d for d in store.drawings() if d["status"] == "active"]) >= 200:
            raise HTTPException(409, "Archive older drawings before adding more (200 active limit)")
        identifier = str(uuid4())
        return store.save_drawing(drawing.model_dump(), identifier)

    @app.put("/api/drawings/{identifier}")
    async def update_drawing(identifier: str, drawing: DrawingInput):
        store = app.state.runtime.store
        prior = next((d for d in store.drawings() if d["id"] == identifier and d["status"] == "active"), None)
        if not prior or prior["instrument"] != drawing.instrument:
            raise HTTPException(404, "Active drawing not found in this market")
        return store.save_drawing(drawing.model_dump(), identifier)

    @app.post("/api/drawings/{identifier}/archive")
    async def archive_drawing(identifier: str):
        store = app.state.runtime.store
        prior = next((d for d in store.drawings() if d["id"] == identifier and d["status"] == "active"), None)
        if not prior:
            raise HTTPException(404, "Drawing not found")
        store.save_drawing(DrawingInput.model_validate({k: v for k, v in prior.items() if k not in ("id", "created_us", "status")}).model_dump(), identifier, "archived")
        return {"status": "archived"}

    @app.get("/api/research")
    async def research_report():
        import json
        report = Path("artifacts/research/latest.json")
        return json.loads(report.read_text()) if report.exists() else {"status": "not_run", "message": "No historical evaluation has been run."}

    @app.get("/api/paper-history")
    async def paper_history(instrument: str="delta:PAXGUSD", before: int=0, status: str="all"):
        if instrument not in INSTRUMENTS or status not in ("all","expired","cancelled","suspended","stopped","target_reached","time_exit") or before<0:
            raise HTTPException(400,"Invalid history filter")
        return app.state.runtime.store.signal_history(instrument,before,status)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


app = create_app()
