import pytest

from gold_observatory.features import MarketEngine
from gold_observatory.live_chart import LiveChart
from gold_observatory.models import Candle, Event, Trade, iso_us
from gold_observatory.providers import Packet, normalize
from gold_observatory.runtime import Runtime
from gold_observatory.decision_context import decision_context
from gold_observatory.live_observation import live_observation

BASE=iso_us('2026-10-04T10:00:00Z')
MINUTE=60_000_000

def test_intrabar_metrics_are_provisional_prior_only_and_do_not_mutate_engine():
    engine=MarketEngine();cache=LiveChart()
    for i in range(20):engine.apply(closed(BASE+(i-20)*MINUTE))
    fingerprint=engine.fingerprint();cache.observe_rest(packet(volume=12),1)
    live=cache.snapshot(engine,'delta:BTCUSD','1m',BASE+25_000_000)
    info=live_observation(engine,'delta:BTCUSD','1m',live)
    assert info['status']=='provisional' and info['progress']==25/60
    assert info['observation']['prior_atr14']==4
    assert info['observation']['volume_vs_full_bar_mean']==3
    assert 'relative_volume20' not in info['observation']
    assert engine.fingerprint()==fingerprint
    assert live_observation(engine,'delta:BTCUSD','1m',{'forming':None})['observation'] is None

def packet(start=BASE, received=None, instrument='delta:BTCUSD', volume=12):
    return Packet('delta','live_candles:1m',{'result':[{'time':start//1_000_000,
        'open':100,'high':103,'low':99,'close':102,'volume':volume}]},
        received or start+20_000_000,instrument=instrument)

def closed(start, instrument='delta:BTCUSD', volume=4):
    p=Candle(timeframe='1m',start_us=start,end_us=start+MINUTE,open=100,high=103,low=99,
        close=102,volume=volume,volume_unit='contracts' if volume is not None else None,
        complete=True,price_basis='venue_trades')
    return Event(instrument=instrument,event_us=p.end_us,received_us=p.end_us+6_000_000,
        channel='candles:1m',payload=p)

def test_forming_never_becomes_research_event(tmp_path):
    rt=Runtime(tmp_path/'live.sqlite',offline=True)
    rt.accept(packet())
    assert not rt.engine.series
    assert rt.revision==0
    assert rt.store.stats()['features']==0
    rt.accept(packet(start=BASE,received=BASE+MINUTE+6_000_000))
    assert len(rt.engine.series[('delta:BTCUSD','1m')])==1
    assert rt.engine.series[('delta:BTCUSD','1m')][0].payload.complete
    rt.store.close()

def test_live_normalizer_keeps_close_grace_and_native_alignment():
    assert normalize(packet(received=BASE+MINUTE+4_000_000))==[]
    assert len(normalize(packet(received=BASE+MINUTE+5_000_000)))==1
    cache=LiveChart()
    with pytest.raises(ValueError):cache.observe_rest(packet(start=BASE+1_000_000),1)
    cache.observe_rest(packet(start=BASE,received=BASE-2_000_000),1)
    assert cache.snapshot(MarketEngine(),'delta:BTCUSD','1m',BASE-1_000_000)['forming'] is None
    assert cache.snapshot(MarketEngine(),'delta:BTCUSD','1m',BASE)['forming'] is not None

def test_price_preview_isolated_volume_not_summed_and_reconciled():
    cache=LiveChart();engine=MarketEngine();cache.observe_rest(packet(),1)
    trade=Event(instrument='delta:BTCUSD',channel='trades',event_us=BASE+22_000_000,
        received_us=BASE+23_000_000,payload=Trade(price=105,size=100,side='buy'))
    cache.observe_trade(trade);cache.observe_trade(trade)
    live=cache.snapshot(engine,'delta:BTCUSD','1m',BASE+24_000_000)
    assert live['forming']['high']==105 and live['forming']['close']==105
    assert live['forming']['volume']==12
    assert cache.snapshot(engine,'delta:PAXGUSD','1m',BASE+24_000_000)['forming'] is None
    assert not engine.series and not engine.features
    cache.observe_rest(packet(received=BASE+30_000_000,volume=15),2)
    assert cache.snapshot(engine,'delta:BTCUSD','1m',BASE+31_000_000)['forming']['volume']==15
    assert cache.snapshot(engine,'delta:BTCUSD','1m',BASE+MINUTE)['forming'] is None
    assert cache.snapshot(engine,'delta:BTCUSD','1m',BASE+31_000_000,offline=True)['forming'] is None

def test_derived_preview_requires_complete_contiguous_native_prefix():
    cache=LiveChart();engine=MarketEngine()
    cache.observe_rest(packet(start=BASE+2*MINUTE),1)
    for i in [0,1]:engine.apply(closed(BASE+i*MINUTE))
    live=cache.snapshot(engine,'delta:BTCUSD','3m',BASE+2*MINUTE+25_000_000)
    assert live['forming']['start_us']==BASE and live['forming']['end_us']==BASE+3*MINUTE
    assert live['forming']['volume']==20
    info=live_observation(engine,'delta:BTCUSD','3m',live)
    assert info['status']=='provisional' and info['observation']['range']==4
    engine.series[('delta:BTCUSD','1m')].pop(0)
    assert cache.snapshot(engine,'delta:BTCUSD','3m',BASE+2*MINUTE+25_000_000)['forming'] is None

def test_active_views_share_native_request_and_expire(monkeypatch):
    clock=[10.0];monkeypatch.setattr('gold_observatory.live_chart.time.monotonic',lambda:clock[0])
    cache=LiveChart();cache.touch('delta:BTCUSD','1h');cache.touch('delta:BTCUSD','2h')
    assert cache.wanted()==[('delta:BTCUSD','1h')]
    cache.touch('tiingo:XAUUSD','1m');clock[0]+=21
    assert cache.wanted()==[]

def test_explanations_do_not_invent_available_data_or_quotes():
    info=decision_context('delta:BTCUSD','1m',[],None,[],None,BASE)
    assert info['range_reference'] is None
    assert info['cards'][0]['value']=='Waiting / stale'
    assert info['cards'][3]['value']=='Quote stale / unavailable'
    engine=MarketEngine()
    for i in range(21):engine.apply(closed(BASE+i*MINUTE))
    bars=engine.series[('delta:BTCUSD','1m')];feature=engine.features[('delta:BTCUSD','1m')][-1]
    quote={'bid':100,'ask':101,'event_us':BASE,'received_us':BASE}
    info=decision_context('delta:BTCUSD','1m',bars,feature,[],quote,BASE+22*MINUTE)
    assert info['range_reference']['bars']==20
    assert info['cards'][3]['value']=='Quote stale / unavailable'
    old=decision_context('delta:BTCUSD','1m',bars,feature,[],quote,BASE+30*MINUTE)
    assert old['range_reference'] is None
