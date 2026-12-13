"""Lightweight operational assessment; availability is separate from edge."""
import shutil
from pathlib import Path

from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from .models import now_us
from .clock import CLOCK


def market_readiness(runtime, now):
    from .autonomous import MARKETS
    from .market_analyst import quote_for
    rows=[]
    for market in MARKETS:
        q=quote_for(runtime.engine,market,now)
        ready=all(isinstance(q.get(k),(int,float)) and 0<=q[k]<=5 for k in ('age_s','receipt_age_s'))
        reason='Offline archive' if runtime.offline else runtime.fatal or runtime.broker_blocks().get(market)
        rows.append({'instrument':market,'quote_ready':ready and not bool(reason),
                     'event_age_s':q.get('age_s'),'receipt_age_s':q.get('receipt_age_s'),
                     'reason':reason or (None if ready else 'Same-market quote is missing, future-dated or older than 5 seconds')})
    return {'assessed_us':now,'markets':rows,'clock_status':CLOCK.status()['status']}


def disk_state(path):
    if path==':memory:':return {'status':'fixture','journal_bytes':0,'wal_bytes':0,'free_bytes':None}
    path=Path(path).resolve()
    try:
        free=shutil.disk_usage(path.parent).free
        return {'status':'critical' if free<512*1024**2 else 'attention' if free<5*1024**3 else 'ok',
                'free_bytes':free,'journal_bytes':path.stat().st_size,
                'wal_bytes':Path(str(path)+'-wal').stat().st_size if Path(str(path)+'-wal').exists() else 0}
    except OSError:return {'status':'unavailable','free_bytes':None}


def assessment(health, disk, now):
    readiness=health.get('entry_readiness',{})
    age=(now-readiness.get('assessed_us',0))/1e6
    current=0<=age<=5 and health['runtime']['state']=='ready' and not health.get('offline')
    markets=[{**m,'quote_ready':bool(current and m['quote_ready']),
              'reason':m['reason'] if current else 'Runtime assessment is unavailable or stale'} for m in readiness.get('markets',[])]
    operation='paused' if not current or disk['status'] in ('critical','unavailable') else 'attention' if any(not m['quote_ready'] for m in markets) or disk['status']=='attention' else 'ready'
    return {'asof_us':now,'operational_status':operation,'runtime':health['runtime'],
            'markets':markets,'clock_status':readiness.get('clock_status','unknown') if current else 'unknown',
            'queue_depth':health.get('queue_depth'),'performance':health.get('performance',{}),
            'continuity':health.get('continuity',{}),'disk':disk,'feeds':health.get('feeds',[]),
            'strategy_status':'not_established','forecast_role':'advisory_only','execution_enabled':False,
            'recovery':{'status':'independent_restore_not_verified','message':'Local backup tools and verified archives exist. A current full off-machine journal restore has not been demonstrated.'},
            'scope':'Runtime and quote freshness are operational checks, not a profitability score. Weekend/session closures can explain unavailable broker quotes. Laptop sleep or network loss interrupts capture.'}


def install(app):
    cache={}

    @app.get('/reliability')
    async def page():return FileResponse(Path(__file__).parent/'static/reliability.html')

    @app.get('/api/reliability')
    async def read():
        # Read detached health even if the market actor is blocked. Do not run a
        # journal query or await the blocked actor to explain an outage.
        import time
        stamp=time.monotonic()
        if stamp-cache.get('at',-1e9)>15:
            rt=app.state.runtime_host.runtime
            path=rt.db_path if rt else ':memory:'
            cache.update(at=stamp,disk=await run_in_threadpool(disk_state,path))
        return assessment(app.state.runtime_host.health(),cache['disk'],now_us())
