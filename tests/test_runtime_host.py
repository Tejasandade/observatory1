import asyncio
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from gold_observatory.runtime_host import RuntimeHost
from gold_observatory.models import now_us
from gold_observatory.app import create_app
from gold_observatory.storage import Store
from gold_observatory.features import MarketEngine


class FakeRuntime:
    def __init__(self):self.telegram=SimpleNamespace();self.setup_alerts=SimpleNamespace()
    fatal = None
    offline = True
    performance = {}
    queue = SimpleNamespace(qsize=lambda: 0)
    live_chart = SimpleNamespace(touch=lambda *args: None)
    async def start(self): self.owner = threading.get_ident()
    async def stop(self): self.stopped = True
    def health_snapshot(self, now): return []
    def snapshot_live(self, instrument, frame):
        return {'instrument':instrument,'timeframe':frame,'server_us':now_us(),
                'quote':{'received_us':12,'event_us':11,'bid':100,'ask':101},'nested':{'value':1}}


def test_runtime_work_cannot_block_http_loop_and_runs_on_one_owner_thread():
    async def scenario():
        host = RuntimeHost(FakeRuntime);host.start();await host.wait_ready()
        owner = await host.call(threading.get_ident)
        assert owner != threading.get_ident() and owner == host.runtime.owner
        entered = threading.Event()
        def commit(): entered.set();time.sleep(.25);return 42
        slow = asyncio.create_task(host.call(commit))
        while not entered.is_set():await asyncio.sleep(.001)
        started=time.perf_counter();await asyncio.sleep(.01)
        assert time.perf_counter()-started < .15
        assert host.health()['runtime']['pending_requests']==1
        assert await slow==42
        await host.stop();assert host.runtime.stopped
    asyncio.run(scenario())


def test_bridge_bounds_pending_requests_and_published_views_are_detached():
    async def scenario():
        host=RuntimeHost(FakeRuntime,max_pending=1);host.start();await host.wait_ready()
        first=await host.live('delta:PAXGUSD','1m');first['nested']['value']=99
        second=await host.live('delta:PAXGUSD','1m');assert second['nested']['value']==1
        with host.lock:host.live_views[('delta:PAXGUSD','1m')]['server_us']=now_us()-7e6
        old=await host.live('delta:PAXGUSD','1m')
        assert old['runtime']['state']=='delayed' and old['quote']['received_us']==12
        assert old['server_us']>old['runtime']['snapshot_us']
        entered=threading.Event()
        def slow():entered.set();time.sleep(.1)
        job=asyncio.create_task(host.call(slow))
        while not entered.is_set():await asyncio.sleep(.001)
        with pytest.raises(HTTPException) as e:await host.call(lambda:None)
        assert e.value.status_code==503
        await job;await host.stop()
    asyncio.run(scenario())


def test_packet_transactions_commit_once_and_nested_errors_roll_back(tmp_path):
    from test_core import event
    store=Store(str(tmp_path/'journal.sqlite3'));engine=MarketEngine();trace=[]
    raw=store.raw('delta','test',1,{'saved':'before normalization'})
    store.db.set_trace_callback(trace.append)
    with store.db:
        store.db.execute('BEGIN IMMEDIATE')
        for n in range(10):store.ingest(event(n),raw,engine)
    assert sum(q=='COMMIT' for q in trace)==1
    assert store.stats()['events']==10 and store.stats()['features']==10
    with pytest.raises(RuntimeError):
        with store.db:
            store.db.execute('BEGIN IMMEDIATE')
            try:
                with store.db:
                    store.issue('delta','test','rolled back',raw)
                    raise ValueError('nested failure')
            except ValueError:pass
    assert store.stats()['quality_issues']==0 and store.stats()['raw_messages']==1
    store.close()


def test_fastapi_route_dispatch_keeps_validation_and_access_contract(tmp_path):
    app=create_app(str(tmp_path/'market.sqlite3'),True)
    with TestClient(app) as client:
        assert client.get('/api/health').status_code==200
        assert client.get('/api/readiness').json()['runtime']['state']=='ready'
        assert client.get('/api/state?instrument=invalid').status_code==400
        assert client.get('/api/chart-history?limit=invalid').status_code==422
        result=client.get('/api/live-snapshot?instrument=delta:PAXGUSD&timeframe=1m')
        assert result.status_code==200 and result.json()['instrument']=='delta:PAXGUSD'
        assert client.get('/api/state').status_code==200


def test_http_status_serves_while_archive_constructor_is_blocked(monkeypatch,tmp_path):
    import importlib
    module=importlib.import_module('gold_observatory.app')
    gate=threading.Event()
    def loading(*args):
        gate.wait(3)
        return FakeRuntime()
    monkeypatch.setattr(module,'Runtime',loading)
    app=module.create_app(str(tmp_path/'loading.sqlite3'),False)
    with TestClient(app) as client:
        try:
            started=time.perf_counter();response=client.get('/status')
            assert time.perf_counter()-started<.5
            assert response.status_code==200 and response.json()['state']=='starting'
            assert set(response.json())=={'state','ready','processing_age_s','updated_us'}
            assert client.get('/api/state').status_code==503
            gate.set();app.state.runtime_host.ready.result(timeout=2)
            assert client.get('/status').json()['state']=='ready'
        finally:gate.set()


def test_duplicate_panes_share_initial_read_and_cancellation_preserves_accepted_write():
    async def scenario():
        class CountingRuntime(FakeRuntime):
            count=0
            def snapshot_live(self,*args):
                self.count+=1
                time.sleep(.025)
                return super().snapshot_live(*args)
        host=RuntimeHost(CountingRuntime);host.start();await host.wait_ready()
        results=await asyncio.gather(*(host.live('delta:PAXGUSD','5m') for _ in range(4)))
        assert host.runtime.count==1
        results[0]['nested']['value']=999
        assert results[1]['nested']['value']==1
        entered=threading.Event();committed=threading.Event()
        def write():entered.set();time.sleep(.05);committed.set()
        request=asyncio.create_task(host.call(write))
        while not entered.is_set():await asyncio.sleep(.001)
        request.cancel()
        with pytest.raises(asyncio.CancelledError):await request
        while not committed.is_set():await asyncio.sleep(.001)
        assert host.health()['runtime']['pending_requests']==0
        await host.stop()
    asyncio.run(scenario())
