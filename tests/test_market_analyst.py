import json
import struct

import pytest

from gold_observatory.clock import UTCClock, consensus, decode_reply, NTP_EPOCH
from gold_observatory.features import MarketEngine
from gold_observatory.market_analyst import MarketAnalyst, closed_assessment, quote_for
from gold_observatory.models import Candle, Event, Quote, iso_us
from gold_observatory.providers import Packet
from gold_observatory.research import export_dataset, verify_export
from gold_observatory.runtime import Runtime
from gold_observatory.storage import Store

BASE = iso_us('2026-10-05T00:00:00Z')
MINUTE = 60_000_000


def candle(i, close=4000, high=4001, low=3999, received=None, market='delta:PAXGUSD', historical=False):
    c=Candle(timeframe='1m',start_us=BASE+i*MINUTE,end_us=BASE+(i+1)*MINUTE,
             open=4000,close=close,high=high,low=low,volume=100,volume_unit='contracts',
             price_basis='venue_trades',complete=True)
    return Event(instrument=market,event_us=c.end_us,received_us=received or c.end_us+10_000_000,
                 channel='candles:1m',historical=historical,payload=c)


def samples(offset=8):
    return [{'server':s,'offset_s':offset+d,'uncertainty_s':.02,'delay_s':.03,'stratum':2}
            for s,d in [('a',0),('b',.01)]]


def test_clock_consensus_requires_distinct_agreeing_sources():
    assert consensus(samples())[0]==pytest.approx(8.005)
    with pytest.raises(ValueError):consensus(samples()[:1])
    with pytest.raises(ValueError):consensus([samples()[0],{**samples()[1],'offset_s':15}])
    with pytest.raises(ValueError):consensus([samples()[0],{**samples()[1],'server':'a'}])


def test_sntp_origin_and_unsynchronized_clock_are_rejected():
    data=bytearray(48); data[0]=0x24;data[1]=2;data[24:32]=b'12345678'
    def put(at,t):
        seconds=t+NTP_EPOCH
        data[at:at+8]=struct.pack('!II',int(seconds),int(seconds%1*2**32))
    put(32,1008.01);put(40,1008.011)
    assert decode_reply(data,b'12345678',1000,1000.02,.02)['offset_s']==pytest.approx(8.0005,abs=1e-6)
    with pytest.raises(ValueError):decode_reply(data,b'badreply',1000,1000.02,.02)
    data[0]|=0xc0
    with pytest.raises(ValueError):decode_reply(data,b'12345678',1000,1000.02,.02)


def test_clock_uses_monotonic_anchor_and_expires(monkeypatch):
    import gold_observatory.clock as module
    wall, mono=[1000_000_000],[10.]
    monkeypatch.setattr(module.time,'time_ns',lambda:wall[0]*1000)
    monkeypatch.setattr(module.time,'perf_counter',lambda:mono[0])
    clock=UTCClock();clock.install(samples())
    assert clock.now_us()==1008_005_000
    wall[0]+=50_000_000;mono[0]+=1
    assert clock.now_us()==1009_005_000 # Windows clock jump cannot retime receipts.
    assert clock.status()['status']=='checked'
    mono[0]+=1801
    assert clock.status()['status']=='unchecked'


def test_break_reference_is_frozen_followthrough_and_failure():
    bars=[candle(i) for i in range(20)]
    bars.append(candle(20,close=4002,high=4003))
    a=closed_assessment(bars)
    assert a['state']=='break_awaiting_followthrough'
    assert a['watch']['boundary']==4001
    assert a['observation']['prior_high20']==4001
    bars.append(candle(21,close=4002.5,high=4004))
    b=closed_assessment(bars)
    assert b['state']=='holding_outside' and b['watch']['boundary']==4001
    assert b['watch']['bars_since_break']==1
    bars.append(candle(22,close=4000.5,high=4003))
    c=closed_assessment(bars)
    assert c['state']=='failed_break' and c['watch']['boundary']==4001
    assert a==closed_assessment(bars[:21]) # Later data cannot rewrite earlier view.


def test_two_sided_rejection_and_gap_warmup():
    bars=[candle(i) for i in range(21)]
    bars[-1]=candle(20,high=4002,low=3998)
    assert closed_assessment(bars)['state']=='two_sided_rejection'
    assert closed_assessment(bars[:10]+bars[11:])['state']=='warming_up'


def test_stale_quotes_and_offline_block_live_conclusions():
    store=Store(':memory:');engine=MarketEngine();analyst=MarketAnalyst(store)
    bars=[candle(i) for i in range(21)]
    for e in bars:engine.apply(e)
    now=bars[-1].received_us+1_000_000
    q=Event(instrument='delta:PAXGUSD',event_us=now,received_us=now,channel='quote',payload=Quote(bid=4000,ask=4000.2))
    engine.apply(q)
    forming={'open':4000,'high':4002,'low':3999,'close':4002,'volume':25,'volume_unit':'contracts','received_us':now}
    live={'status':'forming','forming':forming,'inspector':{'observation':{'open_return_bps':5,'range':3,'prior_atr14':2},'remaining_s':30}}
    a=analyst.snapshot(engine,'delta:PAXGUSD','1m',bars,live,now)
    assert a['status']=='live' and 'push above' in a['headline']
    assert a['sources'][0]['instrument']=='mt5:GOLD.i#' and a['sources'][1]['quote_status']=='unavailable'
    assert 'unavailable' not in a['observations'][0]
    late=analyst.snapshot(engine,'delta:PAXGUSD','1m',bars,live,now+20_000_000)
    assert late['status']=='confirmed_only' and any('stale' in x for x in late['cautions'])
    blocked=analyst.snapshot(engine,'delta:PAXGUSD','1m',bars,live,now,'Offline archive')
    assert blocked['status']=='limited' and 'Offline archive' in blocked['cautions']
    assert 'probability' not in json.dumps(a) and a['closed_assessment']['prediction']['status']=='not_validated'
    store.close()


def test_analysis_journals_once_per_close_and_reproduces(tmp_path):
    path=tmp_path/'research.sqlite3';store=Store(str(path));engine=MarketEngine();analyst=MarketAnalyst(store)
    for i in range(21):
        e=candle(i,historical=i<20);store.ingest(e,None,engine)
        if not e.historical:analyst.record(e,engine)
    analyst.record(e,engine)
    for _ in range(5):analyst.assessment(e.instrument,'1m',engine.series[(e.instrument,'1m')])
    assert store.db.execute('SELECT COUNT(*) FROM market_assessments').fetchone()[0]==1
    calibration=UTCClock().install(samples());store.save_clock(calibration)
    raw_id=store.raw('delta','quote',e.received_us,{},e.instrument,{'clock_id':calibration['id'],'host_received_us':e.received_us-8_000_000})
    assert store.db.execute('SELECT clock_id FROM raw_messages WHERE id=?',(raw_id,)).fetchone()[0]==calibration['id']
    store.close()
    export_dataset(str(path),str(tmp_path/'export'))
    assert verify_export(str(tmp_path/'export'))['market_assessments']==1


def test_xm_raw_observation_clock_is_retained_and_translated():
    from test_mt5_feed import packet
    from gold_observatory.mt5_feed import normalize_snapshot
    p=packet();p.body['received_us']=p.received_us
    original=p.body['quote_observed_us'];p.received_us+=8_000_000
    events,_=normalize_snapshot(p)
    assert events[0].event_us==original+8_000_000
    assert p.body['quote_observed_us']==original


def test_xm_observation_age_survives_windows_clock_jump():
    from test_mt5_feed import packet
    from gold_observatory.mt5_feed import normalize_snapshot
    p=packet();p.body.update(received_us=p.received_us,received_mono_ns=10_000_000_000,
                            quote_observed_mono_ns=8_000_000_000)
    events,_=normalize_snapshot(p)
    assert events[0].event_us==p.received_us-2_000_000
    p.body['quote_observed_us']+=50_000_000 # Host wall-clock discontinuity.
    events,_=normalize_snapshot(p)
    assert events[0].event_us==p.received_us-2_000_000


def test_btc_context_does_not_mix_gold_sources():
    store=Store(':memory:')
    a=MarketAnalyst(store).snapshot(MarketEngine(),'delta:BTCUSD','1m',[],{},BASE)
    assert [s['instrument'] for s in a['sources']]==['delta:BTCUSD']
    store.close()


def test_live_horizon_preview_changes_without_rewriting_confirmed_state():
    store=Store(':memory:');engine=MarketEngine();analyst=MarketAnalyst(store)
    stamp=BASE+30*MINUTE
    engine.apply(Event(instrument='delta:PAXGUSD',channel='quote',event_us=stamp,received_us=stamp,payload=Quote(bid=4001,ask=4001.1)))
    developing={'open':4000,'high':4002,'low':3999,'close':4001,'start_us':stamp,'end_us':stamp+MINUTE,'received_us':stamp,'volume':30,'volume_unit':'contracts'}
    live={'status':'forming','forming':developing}
    a=analyst.snapshot(engine,'delta:PAXGUSD','1m',[],live,stamp,horizon_live={'1m':live})
    assert a['horizons'][0]['frames'][0]['live_preview']['now']==4001
    assert a['horizons'][0]['frames'][0]['status']=='waiting'
    paused=analyst.snapshot(engine,'delta:PAXGUSD','1m',[],live,stamp,blocked='Offline',horizon_live={'1m':live})
    assert paused['horizons'][0]['frames'][0]['live_preview'] is None
    store.close()


def test_sampled_quote_motion_handles_out_of_order_and_staleness():
    store=Store(':memory:');analyst=MarketAnalyst(store)
    def quote(i):
        return Event(instrument='delta:BTCUSD',event_us=BASE+i*1_000_000,received_us=BASE+i*1_000_000,
                     channel='quote',payload=Quote(bid=4000+i,ask=4000.5+i))
    for i in range(40):analyst.observe_quote(quote(i))
    analyst.observe_quote(quote(20))
    motion=analyst.quote_motion('delta:BTCUSD',BASE+39_000_000)
    assert motion['window_s']==8 and motion['mid_change']==8 and motion['samples']==40
    assert motion['spread_median']==.5
    assert analyst.quote_motion('delta:BTCUSD',BASE+60_000_000) is None
    store.close()
