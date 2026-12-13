from types import SimpleNamespace
import asyncio
import pytest

from gold_observatory.models import Candle, Event, iso_us
from gold_observatory.mt5_feed import MARKET, normalize_snapshot
from gold_observatory.timeframes import broker_bounds, base_frame, chart_view
from gold_observatory.runtime import Runtime
from gold_observatory.market_analyst import background_path, current
from test_mt5_feed import packet, BASE
from test_entry_assistant import make_env, quote


def calendar_packet(frame, start, history=False):
    p=packet();p.body['bars']={frame:[dict(time=iso_us(start)//1_000_000,open=4100,high=4102,low=4099,close=4101,tick_volume=120)]}
    if history:
        p.body['history_job']='history-test'
        p.historical=True
        p.channel='mt5_history'
    return p


@pytest.mark.parametrize('frame,start,end',[
    ('1w','2026-09-27T00:00:00Z','2026-10-04T00:00:00Z'),
    ('1M','2024-02-01T00:00:00Z','2024-03-01T00:00:00Z')])
def test_native_calendar_history_and_provenance(tmp_path,frame,start,end):
    p=calendar_packet(frame,start,True)
    events,forming=normalize_snapshot(p)
    assert not forming and len(events)==1 and events[0].historical
    c=events[0].payload
    assert c.end_us==iso_us(end)-10800_000_000
    assert c.start_us==iso_us(start)-10800_000_000
    with pytest.raises(ValueError):
        Event.model_validate({**events[0].model_dump(),'instrument':'delta:PAXGUSD'})
    rt=Runtime(tmp_path/'history.sqlite3',offline=True)
    rt.accept(packet())
    live_health=dict(rt.health[(MARKET,'quote')]);product=dict(rt.products[MARKET]);seed=dict(rt.live_chart.seeds[(MARKET,'1m')])
    rt.accept(p)
    bars,features,coverage=chart_view(rt.engine,MARKET,frame)
    assert len(bars)==1 and features[0]['historical_input'] and not coverage['derived']
    from gold_observatory.methodology import bars_for
    assert len(bars_for(rt.engine,MARKET,frame))==1
    assert rt.health[(MARKET,'quote')]==live_health and rt.products[MARKET]==product
    assert rt.live_chart.seeds[(MARKET,'1m')]==seed
    assert rt.store.db.execute('SELECT COUNT(*) FROM market_assessments').fetchone()[0]==0
    from gold_observatory.research import export_dataset,verify_export
    export_dataset(str(tmp_path/'history.sqlite3'),str(tmp_path/'export'))
    assert verify_export(str(tmp_path/'export'))['status']=='verified'
    rt.store.close()


def test_history_latest_completed_bar_is_not_discarded():
    p=packet(historical=True);p.body['history_job']='test';p.body['bars']['1m'].pop()
    # A stale quote carried with a historical response must not become a live quote.
    p.body['tick']['time_msc']-=1_000_000
    events,forming=normalize_snapshot(p)
    assert len(events)==2 and all(isinstance(e.payload,Candle) and e.historical for e in events)
    assert not forming and events[-1].event_us==BASE


def test_broker_calendar_is_separate_from_other_provider_aggregation():
    assert base_frame(MARKET,'1w')=='1w' and base_frame(MARKET,'3M')=='1M'
    assert base_frame('delta:PAXGUSD','1w')=='1d'
    start,end=broker_bounds(iso_us('2026-10-05T12:00:00Z'),'1w')
    assert start==iso_us('2026-10-04T00:00:00Z') and end==iso_us('2026-10-11T00:00:00Z')
    assert current({'timeframe':'1M','instrument':MARKET,'available_us':1,
                    'event_us':iso_us('2026-09-30T21:00:00Z')},iso_us('2026-10-15T00:00:00Z'))
    assert not current({'timeframe':'1M','instrument':MARKET,'available_us':1,
                        'event_us':iso_us('2026-09-30T21:00:00Z')},iso_us('2026-11-01T00:00:00Z'))


@pytest.mark.parametrize('side',['long','short'])
def test_live_entry_preview_uses_side_quote_without_confirming(side):
    env=make_env(side);clock,store,engine,coach,t=env
    quote(env,100,100.2)
    before=dict(coach.states[t['id']])
    bar={'start_us':clock[0]-60_000_000,'end_us':clock[0]+60_000_000,'received_us':clock[0],
         'open':99.5,'low':98,'high':102,'close':101}
    snap=coach.snapshot(t['instrument'],engine=engine,live_for_frame=lambda f:{'forming':bar},include_history=False)
    item=snap['items'][0]
    assert item['live_plan']['entry']==(100.2 if side=='long' else 100)
    assert item['live_plan']['stop']==t['invalidation'] and item['live_plan']['target']==t['target']
    assert not item['developing']['confirmed'] and item['developing']['state']!='developing_reclaim'
    assert coach.states[t['id']]==before and not snap['history']
    assert coach.snapshot(t['instrument'],unavailable=True,engine=engine)['items'][0]['live_plan'] is None
    store.close()


def test_background_gaps_do_not_become_confirmation():
    from test_market_analyst import candle
    from gold_observatory.market_analyst import closed_assessment
    bars=[candle(i) for i in range(22) if i!=15]
    row=background_path(bars,bars[-1].received_us)
    assert row['gap_count']==1 and row['bars']==21
    assert not closed_assessment(bars)['quality']['ready']
    assert background_path(bars,bars[0].received_us) is None


def test_broker_history_rpc_is_bounded_and_offline_safe(tmp_path):
    async def check():
        rt=Runtime(tmp_path/'rpc.sqlite3',offline=True)
        assert (await rt.request_broker_history('1w',BASE,300))['status']=='unavailable'
        rt.offline=False;rt.broker_blocks=lambda:{}
        task=asyncio.create_task(rt.request_broker_history('1w',BASE,99999))
        command=await rt.broker_history_requests.get()
        assert command['count']==740 and command['before_source_s']==BASE//1_000_000+10800
        rt._broker_history_pending[command['request_id']].set_result({'status':'loaded'})
        assert (await task)['status']=='loaded' and not rt._broker_history_pending
        assert (await rt.request_broker_history('unsupported',BASE,300))['status']=='busy'
        rt.store.close()
    asyncio.run(check())


def test_old_close_with_fresh_forming_candle_is_not_a_dead_feed(tmp_path):
    rt=Runtime(tmp_path/'health.sqlite3',offline=True)
    rt.offline=False
    rt.health[(MARKET,'candles:1d')]={'received_us':BASE,'event_us':BASE-3*86400_000_000,'error':None,'rejected':0}
    rt.health[(MARKET,'mt5_snapshot')]={'received_us':BASE,'event_us':BASE,'error':None,'rejected':0}
    rt.live_chart.seeds[(MARKET,'1d')]={'start_us':BASE-3600_000_000,'end_us':BASE+3600_000_000,'received_us':BASE}
    h=next(h for h in rt.health_snapshot(BASE) if h['instrument']==MARKET and h['channel']=='candles:1d')
    assert h['status']=='older_closed_history' and 'entry confirmation remains gated' in h['note']
    rt.live_chart.seeds[(MARKET,'1d')]['received_us']=BASE-11_000_000
    h=next(h for h in rt.health_snapshot(BASE) if h['instrument']==MARKET and h['channel']=='candles:1d')
    assert h['status']=='stale'
    rt.store.close()


def test_slow_terminal_history_is_not_backdated(tmp_path,monkeypatch):
    import io,json,sys
    from scripts import mt5_demo_collector as worker
    config={'terminal':'test','package_path':str(tmp_path),'symbol':'GOLD.i#','server':'XMGlobal-MT5 9','expected_login':1,'clock_offset_s':10800}
    path=tmp_path/'demo.json';path.write_text(json.dumps(config))
    elapsed=[100.];shutdown=[]
    account=SimpleNamespace(login=1,server=config['server'],trade_mode=0)
    spec=SimpleNamespace(visible=True,chart_mode=0)
    def rates(*args):
        elapsed[0]+=1  # Each terminal download takes a second.
        return []
    def tick(*args):
        return SimpleNamespace(time=100,time_msc=100000,bid=4100,ask=4100.2,last=0,volume_real=0,flags=0)
    api=SimpleNamespace(initialize=lambda *a,**k:True,account_info=lambda:account,
        terminal_info=lambda:SimpleNamespace(connected=True),symbol_info=lambda s:spec,
        symbol_info_tick=tick,copy_rates_from_pos=rates,shutdown=lambda:shutdown.append(True),
        ACCOUNT_TRADE_MODE_DEMO=0,SYMBOL_CHART_MODE_BID=0,
        **{name:i for i,name in enumerate(('TIMEFRAME_M1','TIMEFRAME_M5','TIMEFRAME_M15','TIMEFRAME_H1','TIMEFRAME_H4','TIMEFRAME_D1','TIMEFRAME_W1','TIMEFRAME_MN1'))})
    monkeypatch.setitem(sys.modules,'MetaTrader5',api)
    monkeypatch.setattr(sys,'argv',['collector',str(path)]);monkeypatch.setattr(sys,'stdin',io.StringIO(''))
    monkeypatch.setattr(sys,'path',list(sys.path))
    monkeypatch.setattr(worker,'time',SimpleNamespace(time_ns=lambda:int(elapsed[0]*1e9),perf_counter_ns=lambda:int(elapsed[0]*1e9),monotonic=lambda:elapsed[0],sleep=lambda s:None))
    captured=[]
    def output(body,**kwargs):
        captured.append(json.loads(body));raise BrokenPipeError
    monkeypatch.setattr(worker,'print',output,raising=False)
    with pytest.raises(BrokenPipeError):worker.collect()
    assert captured[0]['received_us']==108_000_000
    assert captured[0]['quote_observed_us']==108_000_000 and shutdown
