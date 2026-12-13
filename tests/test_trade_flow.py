import pytest
from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.models import Event, Trade, TradeSnapshot, now_us
from gold_observatory.storage import Store
from gold_observatory.trade_flow import TradeFlow

BASE=1_790_000_000_000_000


def test_hourly_footprint_uses_all_saved_receipts_and_discloses_gap(tmp_path,monkeypatch):
    import gold_observatory.trade_flow as module
    monkeypatch.setattr(module,'MAX_RECEIPTS',2)
    store=Store(str(tmp_path/'wide.db'));flow=TradeFlow(store)
    start=BASE//3_600_000_000*3_600_000_000
    for i in range(8):flow.record(trade(i,'buy' if i%2 else 'sell',size=3,time=start+10_000_000+i*1_000_000))
    flow.gap('delta:PAXGUSD','Test outage',start+20_000_000)
    result=flow.snapshot('delta:PAXGUSD','1h',now=start+3_600_000_000)
    bar=result['bars'][0]
    assert bar['prints']==8 and bar['volume']==24 and bar['delta']==0
    assert sum(c['buy']+c['sell']+c['unknown'] for c in bar['cells'])==24
    assert bar['gap_count']==1 and bar['coverage_status']=='partial'
    assert not result['truncated'] and result['receipt_budget'] is None
    store.close()


def trade(i,side='buy',size=3,price=4000,market='delta:PAXGUSD',time=None):
    return Event(instrument=market,channel='trades',event_us=time or BASE+i*1_000_000,
        received_us=BASE+i*1_000_000+100,payload=Trade(price=price,size=size,side=side))


def test_readonly_aggregation_preserves_totals_and_never_records_restart_gap(tmp_path):
    from gold_observatory.trade_flow import read_snapshot
    path=tmp_path/'readonly.db';store=Store(str(path));flow=TradeFlow(store)
    for i in range(20):flow.record(trade(i,'buy' if i%2 else 'sell'))
    expected=flow.snapshot('delta:PAXGUSD','1m',now=BASE+120_000_000)
    gaps=store.db.execute('SELECT COUNT(*) FROM chart_flow_gaps').fetchone()[0]
    actual=read_snapshot(path,'delta:PAXGUSD','1m',.01,now=BASE+120_000_000)
    assert actual==expected
    assert store.db.execute('SELECT COUNT(*) FROM chart_flow_gaps').fetchone()[0]==gaps
    store.close()


def test_seed_seeks_nonempty_buckets_without_grouping_all_retained_history(tmp_path):
    store=Store(str(tmp_path/'sparse.db'));flow=TradeFlow(store)
    minute=60_000_000
    start=BASE//minute*minute
    for i in range(20):
        stamp=start+i*86_400_000_000
        flow.record(Event(instrument='delta:PAXGUSD',channel='trades',event_us=stamp,
            received_us=stamp+100,payload=Trade(price=4000,size=i+1,side='buy')))
    sql=[];store.db.set_trace_callback(sql.append)
    body=flow.snapshot('delta:PAXGUSD','1m',limit=9,now=start+21*86_400_000_000)
    assert len(body['bars'])==9
    assert body['bars'][0]['start_us']==start+11*86_400_000_000
    assert sum(b['volume'] for b in body['bars'])==sum(range(12,21))
    grouping=next(q for q in sql if 'MIN(price) AS lo' in q)
    assert f'event_us>={start+11*86_400_000_000}' in grouping
    store.close()


def test_busy_flow_route_rejects_retry_without_queueing(tmp_path):
    import asyncio
    import time
    app=create_app(str(tmp_path/'busy.db'),offline=True)
    with TestClient(app) as client:
        async def occupy():
            app.state.runtime._flow_read_lock=asyncio.Lock()
            await app.state.runtime._flow_read_lock.acquire()
        client.portal.call(occupy)
        began=time.monotonic()
        response=client.get('/api/order-flow')
        assert response.status_code==503
        assert response.headers['retry-after']=='2'
        assert time.monotonic()-began<1
        client.portal.call(app.state.runtime._flow_read_lock.release)
        assert client.get('/api/order-flow').status_code==200


def test_order_flow_read_runs_on_worker_thread(tmp_path,monkeypatch):
    import threading
    import gold_observatory.trade_flow as module
    from fastapi import Request
    calls=[];loop=[];original=module.read_snapshot
    def read(*a,**kw):
        calls.append(threading.get_ident())
        return original(*a,**kw)
    monkeypatch.setattr(module,'read_snapshot',read)
    app=create_app(str(tmp_path/'thread.db'),offline=True)
    @app.middleware('http')
    async def identity(request:Request,call_next):
        loop.append(threading.get_ident())
        return await call_next(request)
    with TestClient(app) as client:
        assert client.get('/api/order-flow').status_code==200
    assert calls and loop and calls[0]!=loop[0]


def test_side_totals_footprint_conservation_and_rest_exclusion(tmp_path):
    store=Store(str(tmp_path/'flow.db'));flow=TradeFlow(store)
    for i,side in enumerate(['buy','sell','unknown','buy']):flow.record(trade(i,side,price=4000+i*.1))
    flow.record(trade(0)) # same receipt identity does not count twice
    flow.record(Event(instrument='delta:PAXGUSD',channel='trades_rest',event_us=BASE,
        received_us=BASE+100,payload=TradeSnapshot(trades=[{'event_us':BASE,'payload':Trade(price=4000,size=999)}])))
    result=flow.snapshot('delta:PAXGUSD','1m',now=BASE+120_000_000)
    assert result['coverage']=='unverified'
    assert sum(b['volume'] for b in result['bars'])==12
    assert sum(b['buy'] for b in result['bars'])==6
    assert sum(b['sell'] for b in result['bars'])==3
    assert sum(b['unknown'] for b in result['bars'])==3
    assert sum(sum(c['buy']+c['sell']+c['unknown'] for c in b['cells']) for b in result['bars'])==12
    assert result['bars'][0]['complete'] # bucket ended, still not complete tape
    store.close()


def test_seconds_have_no_fabricated_empty_intervals_and_duplicate_ambiguity(tmp_path):
    store=Store(str(tmp_path/'flow.db'));flow=TradeFlow(store)
    flow.record(trade(0,time=BASE));flow.record(trade(1,time=BASE))
    flow.record(trade(10))
    result=flow.snapshot('delta:PAXGUSD','1s',now=BASE+11_000_000)
    assert len(result['bars'])==2
    assert result['bars'][0]['ambiguous_identical_receipts']==1
    assert result['bars'][0]['volume']==6
    store.close()


def test_tick_groups_and_unique_axis_survive_restart_and_window_change(tmp_path):
    store=Store(str(tmp_path/'flow.db'));flow=TradeFlow(store)
    for i in range(21):flow.record(trade(i,time=BASE,price=4000+i))
    first=flow.snapshot('delta:PAXGUSD','10t',now=BASE+30_000_000)
    assert [b['prints'] for b in first['bars']]==[10,10,1]
    assert [b['complete'] for b in first['bars']]==[True,True,False]
    assert first['bars'][-1]['prints_remaining']==9
    assert len({b['start_us'] for b in first['bars']})==3
    restarted=TradeFlow(store)
    restarted.record(trade(21,time=BASE,price=4021))
    last=restarted.snapshot('delta:PAXGUSD','10t',limit=2,now=BASE+31_000_000)
    assert last['bars'][0]['start_us']==first['bars'][1]['start_us']
    assert last['bars'][-1]['prints']==2
    assert last['coverage']=='unverified'
    store.close()


def test_delta_only_routes_native_analysis_and_no_research_features(tmp_path):
    with TestClient(create_app(str(tmp_path/'db.sqlite3'),offline=True)) as c:
        runtime=c.app.state.runtime
        runtime.products['delta:PAXGUSD']={'tick_size':'0.1'}
        t=now_us()-2_000_000
        runtime.trade_flow.record(Event(instrument='delta:PAXGUSD',channel='trades',event_us=t,
            received_us=t+100,payload=Trade(price=4000,size=12,side='sell')))
        body=c.get('/api/state?instrument=delta:PAXGUSD&timeframe=1s').json()
        assert body['analysis_frame']=='1m' and body['features']==[]
        assert body['candles'][0]['volume']==12
        assert body['flow']['coverage']=='unverified'
        assert c.get('/api/live-snapshot?instrument=delta:PAXGUSD&timeframe=10t').status_code==200
        assert c.get('/api/state?instrument=mt5:GOLD.i%23&timeframe=1s').status_code==400
        assert c.get('/api/order-flow?instrument=tiingo:XAUUSD').status_code==400
        history=c.get('/api/chart-history?instrument=delta:PAXGUSD&timeframe=1s').json()
        assert history['sources']==['captured Delta websocket receipts']
        assert c.get('/api/order-flow?limit=100000').status_code==400


def test_live_tail_keeps_all_receipts_in_recent_buckets(tmp_path,monkeypatch):
    import gold_observatory.trade_flow as module
    monkeypatch.setattr(module,'MAX_RECEIPTS',2)
    store=Store(str(tmp_path/'tail.db'));flow=TradeFlow(store)
    start=BASE//60_000_000*60_000_000
    for i in range(12):
        flow.record(trade(i,'buy' if i%2 else 'sell',size=3,time=start+1_000_000+i*1_000_000))
    flow.record(trade(100,size=100,time=start-10*60_000_000))
    body=flow.snapshot('delta:PAXGUSD','1m',limit=4,now=start+30_000_000)
    assert len(body['bars'])==1
    b=body['bars'][0]
    assert b['volume']==36 and b['buy']==18 and b['sell']==18
    assert sum(c['buy']+c['sell']+c['unknown'] for c in b['cells'])==36
    assert body['receipt_budget'] is None and body['coverage']=='unverified'
    # Historic requests still use their explicit cursor, not the live time window.
    old=flow.snapshot('delta:PAXGUSD','1m',limit=4,before=start-9*60_000_000,now=start+30_000_000)
    assert old['bars'][0]['volume']==100
    store.close()


def archive(store,event):
    with store.db:
        store.db.execute('INSERT INTO events(id,instrument,kind,event_us,received_us,body) VALUES(?,?,?,?,?,?)',
            (event.identity(),event.instrument,event.payload.kind,event.event_us,event.received_us,event.model_dump_json()))


def test_time_footprints_recover_saved_journal_deduplicate_and_keep_ticks(tmp_path):
    store=Store(str(tmp_path/'archive.db'));flow=TradeFlow(store)
    old=trade(0,size=5,time=BASE)
    archive(store,old)
    current=Event(instrument='delta:PAXGUSD',channel='trades',event_us=BASE+86_400_000_000,received_us=BASE+86_400_000_000+100,payload=Trade(price=4000,size=7,side='sell'))
    archive(store,current);flow.record(current)
    # The old journal is a real execution source, not candle volume or REST trades.
    bad=trade(2,size=1000,time=BASE).model_copy(update={'channel':'trades_rest'})
    archive(store,bad)
    flow.recover_archive()
    flow.recover_archive() # repeating recovery is idempotent
    for frame in ('1m','2h','4h','1d','1w','1M','3M','12M'):
        body=flow.snapshot('delta:PAXGUSD',frame,now=BASE+2*86_400_000_000)
        assert sum(b['volume'] for b in body['bars'])==12
        assert sum(b['buy'] for b in body['bars'])==5
        assert sum(b['sell'] for b in body['bars'])==7
        for b in body['bars']:
            assert sum(c['buy']+c['sell']+c['unknown'] for c in b['cells'])==b['volume']
            from gold_observatory.timeframes import bounds
            assert (b['start_us'],b['end_us'])==bounds(b['start_us'],frame)
        assert body['capture_start_us']==BASE and body['coverage']=='unverified'
    tick=flow.snapshot('delta:PAXGUSD','10t',now=BASE+2*86_400_000_000)
    assert sum(b['volume'] for b in tick['bars'])==7
    assert flow.next['delta:PAXGUSD']==1 # archival recovery never renumbers tick receipt groups
    flow.record(old) # a redelivery moves the source atomically, never doubles it
    flow.recover_archive()
    body=flow.snapshot('delta:PAXGUSD','1d',now=BASE+2*86_400_000_000)
    assert sum(b['volume'] for b in body['bars'])==12
    assert store.db.execute('SELECT COUNT(*) FROM chart_archived_trade_receipts WHERE id=?',(old.identity(),)).fetchone()[0]==0
    store.close()


def test_totals_only_matches_full_hour_daily_and_weekly_flow(tmp_path):
    from gold_observatory.trade_flow import read_snapshot
    path=tmp_path/'totals.db';store=Store(str(path));flow=TradeFlow(store)
    start=BASE//86_400_000_000*86_400_000_000
    for i in range(75):
        stamp=start+i*3_600_000_000
        flow.record(Event(instrument='delta:BTCUSD',channel='trades',event_us=stamp,
            received_us=stamp+100,payload=Trade(price=80000+i,size=i+1,side=['buy','sell','unknown'][i%3])))
    flow.gap('delta:BTCUSD','outage',start+50_000_000)
    for frame in ['1h','4h','1d','1w','1M']:
        full=read_snapshot(path,'delta:BTCUSD',frame,.5,limit=4,now=start+80*3_600_000_000)
        light=read_snapshot(path,'delta:BTCUSD',frame,.5,limit=4,now=start+80*3_600_000_000,details=False)
        assert len(full['bars'])==len(light['bars'])
        for a,b in zip(full['bars'],light['bars']):
            for field in ['start_us','end_us','buy','sell','unknown','volume','delta','prints','gap_count','coverage_status']:
                assert a[field]==b[field], (frame,field)
            assert b['cells']==[] and b['details_available'] is False
    store.close()


def test_single_calendar_summary_matches_multi_bucket_result(tmp_path):
    from gold_observatory.trade_flow import read_snapshot
    path=tmp_path/'single.db';store=Store(str(path));flow=TradeFlow(store)
    for i in range(20):flow.record(trade(i,side='sell' if i%2 else 'buy'))
    for frame in ['1h','1d','1w','1M','3M']:
        multiple=read_snapshot(path,'delta:PAXGUSD',frame,.01,limit=4,now=BASE+30_000_000,details=False)
        single=read_snapshot(path,'delta:PAXGUSD',frame,.01,limit=1,now=BASE+30_000_000,details=False)
        assert single['bars']==multiple['bars'][-1:]
    store.close()

