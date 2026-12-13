"""Read-only results and fixed-source calendar endpoints."""
import asyncio
import json
import time
from pathlib import Path

from fastapi import HTTPException,Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from .entry_baseline import build
from .models import digest
from .economic_calendar import view,refresh,DEFAULT_PATH

ROOT=Path(__file__).resolve().parents[1]


def saved_study(root,pointer_name):
    root=Path(root).resolve()
    try:
        pointer=json.loads((root/'artifacts'/pointer_name).read_text(encoding='utf-8'))
        path=(root/pointer['report'].replace('\\','/')).resolve()
        if not path.is_relative_to(root/'artifacts') or path.stat().st_size>8_000_000:raise ValueError()
        body=json.loads(path.read_text(encoding='utf-8'));checksum=body.pop('checksum')
        if digest(body)!=checksum or checksum!=pointer['checksum']:raise ValueError()
        hashes=body.get('code_hashes',body.get('specification',{}).get('code_hashes',{}))
        allowed={'entry_research.py','entry_variants.py','entry_timing.py','market_sessions.py','autonomous.py','replay.py','features.py'}
        matches=all(name in allowed and (root/'gold_observatory'/name).is_file() and digest((root/'gold_observatory'/name).read_text(encoding='utf-8'))==value for name,value in hashes.items()) if hashes else None
        return {**body,'checksum':checksum,'cohorts':[{k:v for k,v in r.items() if k!='entry_records'} for r in body['cohorts']],
                'status':'available','current_core_matches':matches}
    except (OSError,ValueError,KeyError,TypeError):return {'status':'unavailable','cohorts':[],'promotion_allowed':False}


def historical_summary(root=ROOT):return saved_study(root,'entry-study-latest.json')


def variants_summary(root=ROOT):return saved_study(root,'entry-variants-latest.json')


def timing_summary(root=ROOT):return saved_study(root,'entry-timing-latest.json')


def install(app):
    cache={};calendar_busy=False

    @app.get('/signal-results')
    async def page():return FileResponse(Path(__file__).parent/'static'/'signal-results.html')

    @app.get('/api/entry-results')
    async def results():
        stamp=time.monotonic()
        if stamp-cache.get('at',-1e9)>60:
            if not hasattr(app.state,'entry_results_lock'):app.state.entry_results_lock=asyncio.Lock()
            async with app.state.entry_results_lock:
                if time.monotonic()-cache.get('at',-1e9)>60:
                    baseline=await run_in_threadpool(build,app.state.runtime.db_path,include_records=True)
                    from .validation_gate import view as validation_view
                    validation=await run_in_threadpool(validation_view,baseline)
                    baseline={k:v for k,v in baseline.items() if k not in ('records','checksum')}
                    baseline['checksum']=digest(baseline)
                    history=await run_in_threadpool(historical_summary)
                    variants=await run_in_threadpool(variants_summary)
                    timing=await run_in_threadpool(timing_summary)
                    cache.update(at=time.monotonic(),body={'forward':baseline,'historical':history,'variants':variants,'timing':timing,'validation':validation,'execution_enabled':False})
        return cache['body']

    @app.get('/api/economic-calendar')
    async def calendar():return view()

    @app.get('/api/market-context')
    async def market_context():
        from .market_sessions import snapshot
        from .market_news import view as news_view
        from .event_awareness import calendar_view,awareness
        from .models import now_us
        stamp=now_us()
        calendar=calendar_view(now=stamp);headlines=news_view(now=stamp)
        return {'sessions':snapshot(stamp),'headlines':headlines,'calendar':calendar,
                'awareness':awareness(stamp,calendar,headlines),
                'calendar_widget':{'provider':'TradingView','engine_data':False},'asof_us':stamp}

    @app.post('/api/economic-calendar/refresh')
    async def refresh_calendar(request:Request):
        nonlocal calendar_busy
        user=getattr(request.state,'access_user',None)
        if user and user['role']!='owner':raise HTTPException(403,'Owner access required')
        body=view()
        from .models import now_us
        if now_us()-body.get('updated_us',0)<600e6:raise HTTPException(429,'Calendar checked recently; automatic refresh runs every six hours')
        if calendar_busy:raise HTTPException(409,'Calendar refresh is already running')
        calendar_busy=True
        try:await run_in_threadpool(refresh)
        finally:calendar_busy=False
        return view()
