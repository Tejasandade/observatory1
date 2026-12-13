import pytest

from gold_observatory.mt5_feed import MARKET, normalize_snapshot
from gold_observatory.providers import Packet
from gold_observatory.models import Candle, Event, digest, iso_us
from gold_observatory.runtime import Runtime
from gold_observatory.timeframes import aggregate
from gold_observatory.research import export_dataset, verify_export

BASE=iso_us('2026-10-05T11:00:00Z')
MINUTE=60_000_000


def packet(received=BASE+40_000_000, historical=False):
    raw=BASE//1_000_000+10800
    row=lambda t:dict(time=t,open=4100,high=4102,low=4099,close=4101,tick_volume=120,real_volume=0,spread=20)
    body={'symbol':'GOLD.i#','server':'XMGlobal-MT5 9','demo_verified':True,
          'clock_offset_s':10800,'clock_status':'estimated_not_verified','clock_residual_s':8,
          'quote_observed_us':received-1_000_000,
          'tick':{'time_msc':received//1000+10808000,'bid':4101,'ask':4101.2},
          'bars':{'1m':[row(raw-120),row(raw-60),row(raw)]},
          'specification':{'trade_tick_size':.01},'depth_status':'unavailable','version':'test'}
    return Packet('mt5','mt5_snapshot',body,received,historical=historical,instrument=MARKET)


def test_quote_receipt_basis_and_bar_finality():
    events,forming=normalize_snapshot(packet(received=BASE+20_000_000))
    quote=events[0]
    assert quote.event_us==BASE+19_000_000 and quote.payload.bid==4101
    bars=[e for e in events if isinstance(e.payload,Candle)]
    assert len(bars)==1 and bars[0].event_us==BASE-MINUTE
    assert forming['1m']['volume']==120 and forming['1m']['complete'] is False
    assert forming['1m']['volume_unit']=='ticks'
    events,_=normalize_snapshot(packet())
    assert len(events)==3 and events[-1].event_us==BASE


@pytest.mark.parametrize('mutate',[
    lambda b:b.update(server='another-server'),
    lambda b:b.update(demo_verified=False),
    lambda b:b.update(symbol='other-gold'),
    lambda b:b.update(clock_offset_s=7200),
    lambda b:b['tick'].update(time_msc=BASE//1000+10800000+100000),
    lambda b:b.update(quote_observed_us=BASE+100_000_000),
    lambda b:b['bars']['1m'][0].update(tick_volume=-1),
])
def test_bad_identity_clock_or_counts_rejected(mutate):
    p=packet();mutate(p.body)
    with pytest.raises((ValueError,TypeError)):normalize_snapshot(p)


def test_broker_sessions_are_not_forced_into_utc_and_units_do_not_leak():
    kwargs=dict(timeframe='4h',start_us=BASE-2*3600_000_000,end_us=BASE+2*3600_000_000,
                open=4100,high=4102,low=4099,close=4101,volume=120,volume_unit='ticks',
                complete=True,price_basis='broker_bid',interval_basis='broker_session_estimate',clock_offset_s=10800)
    c=Candle(**kwargs)
    e=Event(instrument=MARKET,event_us=c.end_us,received_us=c.end_us+40_000_000,channel='candles:4h',payload=c)
    with pytest.raises(ValueError):Event.model_validate({**e.model_dump(),'instrument':'delta:PAXGUSD'})
    with pytest.raises(ValueError):Candle(**{**kwargs,'interval_basis':'utc','clock_offset_s':0})
    # Legacy identities remain stable despite additive interval metadata.
    old=Event(instrument='delta:PAXGUSD',event_us=BASE,received_us=BASE+1_000_000,channel='candles:1m',
        payload=Candle(timeframe='1m',start_us=BASE-MINUTE,end_us=BASE,open=1,high=2,low=1,close=2,complete=True,price_basis='venue_trades'))
    body=old.model_dump(exclude={'received_us','historical'});body.pop('ingest_revision');body['payload'].pop('interval_basis');body['payload'].pop('clock_offset_s')
    assert old.identity()==digest(body)


def test_live_inspector_archive_replay_and_market_isolation(tmp_path):
    rt=Runtime(tmp_path/'broker.sqlite3',offline=True)
    p=packet(historical=True);rt.accept(p)
    bars=rt.engine.series[(MARKET,'1m')]
    assert len(bars)==2 and all(e.historical for e in bars)
    assert not rt.paper.snapshot(MARKET)['enabled']
    assert not rt.engine.series.get(('delta:PAXGUSD','1m'))
    live=rt.live_chart.snapshot(rt.engine,MARKET,'1m',p.received_us,False)
    assert live['forming']['volume_unit']=='ticks' and live['forming']['volume']==120
    from gold_observatory.live_observation import live_observation
    assert live_observation(rt.engine,MARKET,'1m',live)['status']=='provisional'
    assert rt.engine.features[(MARKET,'1m')][-1]['observation']['rolling20_bar_weighted_price_proxy'] is None
    rt.store.close()
    from gold_observatory.evaluation import evaluate
    diagnostics=evaluate(str(tmp_path/'broker.sqlite3'),str(tmp_path/'diagnostics'),tick_sizes={MARKET:.01})
    assert not diagnostics['results'] and 'clock mapping' in diagnostics['skipped'][0]['reason']
    export_dataset(str(tmp_path/'broker.sqlite3'),str(tmp_path/'export'))
    assert verify_export(str(tmp_path/'export'))['status']=='verified'


def test_broker_daily_aggregation_preserves_source_week_boundary():
    start=iso_us('2026-09-27T21:00:00Z')
    rows=[dict(start_us=start+i*86400_000_000,end_us=start+(i+1)*86400_000_000,
        open=1,high=2,low=1,close=2,volume=100,volume_unit='ticks',
        interval_basis='broker_session_estimate',clock_offset_s=10800) for i in range(7)]
    result,omitted=aggregate(rows,'1w')
    assert omitted==0 and result[0]['start_us']==start and result[0]['volume']==700


def test_collector_failure_blocks_only_its_market(tmp_path):
    rt=Runtime(tmp_path/'blocked.sqlite3',offline=True)
    rt.feed_error('mt5','mt5_snapshot','Clock check failed',MARKET)
    assert MARKET in rt.broker_blocks() and 'delta:BTCUSD' not in rt.broker_blocks()
    rt.store.close()


def test_live_lagged_reference_is_labeled_and_never_confirms_missing_bar():
    from gold_observatory.features import MarketEngine
    from gold_observatory.live_chart import LiveChart
    from gold_observatory.live_observation import live_observation
    p=packet(received=BASE+20_000_000)
    raw=BASE//1_000_000+10800
    template=p.body['bars']['1m'][0]
    p.body['bars']['1m']=[{**template,'time':raw-i*60} for i in range(22,-1,-1)]
    events,seeds=normalize_snapshot(p);engine=MarketEngine()
    for e in events:engine.apply(e)
    chart=LiveChart();chart.seeds[(MARKET,'1m')]=seeds['1m']
    live=chart.snapshot(engine,MARKET,'1m',p.received_us)
    obs=live_observation(engine,MARKET,'1m',live)
    assert obs['reference_prior_bars']==0 and not obs['developing_patterns']
    assert obs['lagged_reference']['end_us']==BASE-MINUTE
    assert obs['lagged_reference']['atr14']==3 and obs['lagged_reference']['volume_vs_full_bar_mean']==1
    assert engine.series[(MARKET,'1m')][-1].event_us==BASE-MINUTE
    live['server_us']=BASE+40_000_000
    assert live_observation(engine,MARKET,'1m',live)['lagged_reference'] is None


def test_bounded_startup_matches_full_projection_and_keeps_journal(tmp_path):
    from gold_observatory.storage import Store
    from gold_observatory.features import MarketEngine
    from gold_observatory.models import Quote,Trade
    store=Store(str(tmp_path/'replay.sqlite3'));engine=MarketEngine()
    # Deliberately out-of-order events and timestamp ties exercise latest rules.
    for i in range(130):
        stamp=BASE+(i%97)*1_000_000
        for kind,payload in [('quote',Quote(bid=4100+i,ask=4101+i)),
                             ('trade',Trade(price=4100+i,size=1))]:
            store.ingest(Event(instrument='delta:PAXGUSD',event_us=stamp,
                received_us=BASE+200_000_000+i,channel=kind,payload=payload),None,engine)
    for e in normalize_snapshot(packet())[0]:store.ingest(e,None,engine)
    count=store.stats()['events']
    full=store.replay(MarketEngine(),repair=False)
    bounded=store.replay(MarketEngine(),repair=False,bounded_live=True)
    assert bounded.fingerprint()==full.fingerprint()
    assert bounded.latest==full.latest and bounded.trades==full.trades
    assert store.stats()['events']==count
    store.close()
