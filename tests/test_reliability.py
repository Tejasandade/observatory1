import asyncio
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient

from gold_observatory.reliability import assessment
from gold_observatory.app import create_app
from gold_observatory.access import AccessSettings


def test_new_health_timestamp_does_not_make_an_old_quote_ready():
    now=1_800_000_000_000_000
    h={'runtime':{'state':'ready'},'entry_readiness':{'assessed_us':now-6_000_000,'clock_status':'checked',
       'markets':[{'instrument':'delta:BTCUSD','quote_ready':True,'reason':None}]}}
    d=assessment(h,{'status':'ok'},now)
    assert d['operational_status']=='paused' and not d['markets'][0]['quote_ready']
    h['entry_readiness']['assessed_us']=now
    assert assessment(h,{'status':'ok'},now)['operational_status']=='ready'
    assert assessment(h,{'status':'critical'},now)['operational_status']=='paused'


def test_diagnostics_remain_responsive_while_market_actor_is_busy(tmp_path):
    app=create_app(str(tmp_path/'market.sqlite3'),True,AccessSettings(mode='local'))
    with TestClient(app) as client:
        import threading
        entered=threading.Event()
        async def block():entered.set();time.sleep(.7)
        future=asyncio.run_coroutine_threadsafe(block(),app.state.runtime_host.loop)
        assert entered.wait(2)
        started=time.perf_counter();r=client.get('/api/reliability')
        assert r.status_code==200 and time.perf_counter()-started<.5
        assert r.json()['execution_enabled'] is False and r.json()['operational_status']=='paused'
        assert client.get('/reliability').status_code==200
        future.result(3)
