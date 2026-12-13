import copy
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from gold_observatory.app import create_app
from gold_observatory.autonomous import AutonomousEngine, CostProfile, seed_rule
from gold_observatory.features import MarketEngine, analyze
from gold_observatory.models import Candle, Event, Quote, iso_us
from gold_observatory.research import export_dataset, verify_export
from gold_observatory.storage import Store

BASE=iso_us('2026-10-05T00:00:00Z');MIN=60_000_000;MARKET='delta:BTCUSD'
PRODUCT={'tick_size':.01};CLOCK={'status':'checked'}


def bar(i,o=100,h=105,l=95,c=100,market=MARKET,**changes):
    broker=market.startswith('mt5:')
    return Event(instrument=market,channel='candles:1m',event_us=BASE+(i+1)*MIN,
        received_us=BASE+(i+1)*MIN+31_000_000,payload=Candle(timeframe='1m',start_us=BASE+i*MIN,
        end_us=BASE+(i+1)*MIN,open=o,high=h,low=l,close=c,complete=True,
        volume=100,volume_unit='ticks' if broker else 'contracts',price_basis='broker_bid' if broker else 'venue_trades',
        interval_basis='broker_session_estimate' if broker else 'utc',clock_offset_s=10800 if broker else 0),**changes)


def env(market=MARKET):
    clock=[BASE+20*MIN+32_000_000];store=Store(':memory:');engine=MarketEngine()
    for i in range(20):store.ingest(bar(i,market=market,historical=True),None,engine)
    coach=AutonomousEngine(store,lambda:clock[0])
    return clock,store,engine,coach


def close(e,event,blocked=None,product=PRODUCT):
    clock,store,engine,coach=e;clock[0]=event.received_us
    store.ingest(event,None,engine)
    feature=engine.features[(event.instrument,'1m')][-1]
    coach.on_candle(event,feature,engine,product,CLOCK,blocked)
    return next(iter(coach.items.values()),None)


def quote(e,bid,ask=None,advance=1_000_000,market=MARKET,age=0,received_age=0,blocked=None,product=PRODUCT,**changes):
    clock,store,engine,coach=e;clock[0]+=advance
    q=Event(instrument=market,channel='quote',event_us=clock[0]-age,received_us=clock[0]-received_age,
            payload=Quote(bid=bid,ask=ask if ask is not None else bid+.02),**changes)
    store.ingest(q,None,engine);coach.on_quote(q,engine,product,CLOCK,blocked)
    return next(iter(coach.items.values()),None)


def failed_reclaim(e,short=False,market=MARKET):
    seed=bar(20,o=95,h=97,l=94,c=96.5,market=market) if not short else bar(20,o=105,h=106,l=103,c=103.5,market=market)
    item=close(e,seed);assert item['family']=='failed_break_reclaim'
    frozen=copy.deepcopy(item['plan'])
    follow=bar(21,o=96.5,h=98,l=96,c=97.2,market=market) if not short else bar(21,o=103.5,h=104,l=102,c=102.8,market=market)
    item=close(e,follow);assert item['stage']=='candidate';assert item['plan']==frozen
    return item


@pytest.mark.parametrize('market',[MARKET,'mt5:GOLD.i#'])
@pytest.mark.parametrize('short',[False,True])
def test_independent_confirmation_quote_gates_and_costed_paper(market,short):
    e=env(market);item=failed_reclaim(e,short,market)
    assert item['probability'] is None and not item['validated']
    before=copy.deepcopy(item['plan'])
    item=quote(e,102.75 if short else 97.2,market=market)
    assert item['stage']=='risk_blocked' and 'costs unknown' in item['reason']
    profile=e[3].configure(CostProfile(instrument=market,allowance=.1,paper_enabled=True,label='Explicit test costs').model_dump())
    item=quote(e,102.75 if short else 97.2,market=market)
    assert item['stage']=='paper_active'
    assert item['paper']['entry']==(102.75 if short else 97.22)
    assert item['paper']['cost_profile']['id']==profile['id']
    assert item['geometry']['scenario_net_rr']<item['geometry']['gross_rr']
    assert item['plan']==before
    e[3].configure(CostProfile(instrument=market,allowance=2,paper_enabled=False).model_dump())
    item=quote(e,94.8 if short else 105.2,market=market)
    assert item['stage']=='target_reached'
    assert item['paper']['additional_cost']==.1 # profile frozen at entry
    assert item['paper']['net_r']<item['paper']['gross_r']
    assert item['paper']['exit']==(94.82 if short else 105.2)
    snapshot=e[3].snapshot(e[2],market,e[0][0])
    assert snapshot['items']==[] and snapshot['statistics']['resolved_paper']==1
    history=e[1].autonomous_history(market)['items'];assert len(history)==1
    assert history[0]['stage']=='target_reached'


def test_held_retest_requires_two_later_closed_candles():
    e=env();item=close(e,bar(20,o=104,h=107,l=103,c=106))
    assert item['family']=='break_retest' and item['boundary']==105 and item['plan']['trigger'] is None
    item=close(e,bar(21,o=105,h=107,l=104.8,c=106.5))
    assert item['stage']=='confirmation_pending' and item['plan']['trigger']==107.01
    frozen=copy.deepcopy(item['plan'])
    item=close(e,bar(22,o=106.5,h=109,l=106,c=107.2))
    assert item['stage']=='candidate' and item['plan']==frozen and item['upper']==105
    assert item['plan']['target']==115 # original measured range, not fixed 2R


def test_directional_pullback_and_no_lookahead_seed():
    bars=[bar(i,o=100+i,h=101+i,l=99+i,c=100+i) for i in range(21)]
    event=bar(21,o=120,h=120.5,l=118,c=118.5)
    f=analyze(bars[-20:]+[event]);prior=analyze(bars[-21:])
    proposal=seed_rule(event,f,prior)
    assert proposal['family']=='directional_pullback' and proposal['objective']==121
    assert proposal==seed_rule(event,f,prior)
    assert proposal['structure']==118


def test_stale_future_quotes_history_revisions_clock_and_product_guards():
    e=env()
    for event in [bar(20,o=95,h=97,l=94,c=96.5,historical=True),bar(20,o=95,h=97,l=94,c=96.5,ingest_revision=1)]:close(e,event)
    assert not e[3].items
    close(e,bar(21,o=95,h=97,l=94,c=96.5),blocked='Collector blocked');assert not e[3].items
    e=env();item=failed_reclaim(e)
    assert quote(e,97.2,age=6_000_000)['stage']=='candidate'
    assert quote(e,97.2,received_age=6_000_000,age=2_000_000)['stage']=='candidate'
    assert quote(e,97.2,age=-1_000_000)['stage']=='candidate'
    assert quote(e,97.2,historical=True)['stage']=='candidate'
    assert quote(e,97.2,product={'tick_size':.1})['stage']=='suspended'
    e=env();failed_reclaim(e)
    assert quote(e,97.2,blocked='UTC clock unchecked')['stage']=='suspended'


def test_chase_spread_rr_expiry_and_structural_invalidation():
    e=env();failed_reclaim(e)
    assert quote(e,101)['stage']=='cancelled'
    e=env();failed_reclaim(e)
    assert quote(e,97.2,ask=97.8)['stage']=='risk_blocked'
    assert 'Spread' in next(iter(e[3].items.values()))['reason']
    e[3].configure(CostProfile(instrument=MARKET,allowance=5,paper_enabled=True).model_dump())
    assert quote(e,97.2)['stage']=='risk_blocked'
    assert 'net R:R' in next(iter(e[3].items.values()))['reason']
    e[0][0]+=61_000_000;e[3].tick();assert not e[3].items
    assert e[1].autonomous_history(MARKET)['items'][0]['stage']=='expired'
    e=env();failed_reclaim(e)
    assert quote(e,92.9)['stage']=='invalidated'


def test_missing_closed_interval_and_quote_path_are_unknown_not_wins():
    e=env();close(e,bar(20,o=95,h=97,l=94,c=96.5))
    assert close(e,bar(22,o=96.5,h=98,l=96,c=97.2))['stage']=='suspended'
    e=env();failed_reclaim(e);e[3].configure(CostProfile(instrument=MARKET,allowance=.1,paper_enabled=True).model_dump())
    quote(e,97.2);item=quote(e,105.2,advance=16_000_000)
    assert item['stage']=='suspended' and item['paper'].get('net_r') is None
    assert e[3].snapshot(e[2],MARKET,e[0][0])['statistics']['unknown_paper_paths']==1


def test_restart_suspends_active_experiment_without_recreating_from_history():
    e=env();failed_reclaim(e);e[3].configure(CostProfile(instrument=MARKET,allowance=.1,paper_enabled=True).model_dump());quote(e,97.2)
    restarted=AutonomousEngine(e[1],lambda:e[0][0]+1_000_000)
    assert not restarted.items
    item=e[1].autonomous_history(MARKET)['items'][0]
    assert item['stage']=='suspended' and item['paper'].get('net_r') is None
    assert restarted.profile(MARKET)['allowance']==.1


def test_source_isolation_provisional_preview_and_immutable_evidence():
    e=env();item=close(e,bar(20,o=95,h=97,l=94,c=96.5))
    quote(e,97.2,market='delta:PAXGUSD')
    assert item['stage']=='confirmation_pending'
    quote(e,97.2)
    frozen=copy.deepcopy(item)
    live=lambda f:{'status':'forming','forming':{'start_us':item['last_end_us'],'end_us':item['last_end_us']+MIN,'close':97.2}}
    snapshot=e[3].snapshot(e[2],MARKET,e[0][0],live_getter=live)
    assert snapshot['items'][0]['live_preview']['entry']==97.22
    assert snapshot['items'][0]['developing']['crosses_trigger']
    assert item==frozen # preview never advances persisted confirmation
    row=json.loads(e[1].db.execute('SELECT body FROM decision_evidence').fetchone()[0])
    assert [x['instrument'] for x in row['sources']]==[MARKET]
    assert row['decision_feature']['available_us']<=row['available_us']
    assert e[3].snapshot(e[2],'tiingo:XAUUSD',e[0][0])['supported'] is False


def test_export_checks_decision_inputs_versions_and_hashes(tmp_path):
    e=env();failed_reclaim(e);e[3].configure(CostProfile(instrument=MARKET,allowance=.1,paper_enabled=True).model_dump());quote(e,97.2);quote(e,105.2)
    db=tmp_path/'study.sqlite3'
    import sqlite3
    with sqlite3.connect(db) as out:e[1].db.backup(out)
    target=tmp_path/'export';manifest=export_dataset(str(db),str(target))
    assert manifest['independent_decision_version']=='independent-entry-v1'
    checked=verify_export(str(target));assert checked['independent_decisions']>=3
    assert manifest['files']['autonomous_updates.jsonl']['rows']>=4


def test_cost_validation_and_api_separates_client_theses(tmp_path):
    with pytest.raises(ValidationError):CostProfile(instrument=MARKET,paper_enabled=True)
    with pytest.raises(ValidationError):CostProfile(instrument='tiingo:XAUUSD',allowance=0)
    app=create_app(str(tmp_path/'local.sqlite3'),offline=True)
    with TestClient(app) as client:
        assert client.put('/api/autonomous/cost-profile',json={'instrument':MARKET,'paper_enabled':True}).status_code==422
        result=client.put('/api/autonomous/cost-profile',json={'instrument':MARKET,'allowance':0,'paper_enabled':True,'label':'Explicit zero cost scenario'})
        assert result.status_code==200 and result.json()['version']==1
        result=client.get('/api/state',params={'instrument':MARKET}).json()
        assert result['live']['autonomous']['status']=='data_blocked'
        assert result['entry_assistant']['items']==[]
        assert client.get('/api/autonomous/history',params={'instrument':MARKET}).json()['items']==[]
        assert client.get('/api/autonomous/evidence/missing').status_code==404


def test_provider_decimal_strings_and_bad_specifications_do_not_crash_capture():
    e=env();item=close(e,bar(20,o=95,h=97,l=94,c=96.5),product={'tick_size':'0.01'})
    assert item['tick_size']==.01
    close(e,bar(21,o=96.5,h=98,l=96,c=97.2),product={'tick_size':'0.01'})
    assert quote(e,97.2,product={'tick_size':'0.01'})['stage']=='risk_blocked'
    assert quote(e,97.2,product={'tick_size':'invalid'})['stage']=='suspended'
    for value in [None,'','invalid',float('nan'),'-1']:
        e=env();assert close(e,bar(20,o=95,h=97,l=94,c=96.5),product={'tick_size':value}) is None


def test_live_quote_status_does_not_depend_on_missing_swing_context():
    e=env();quote(e,100)
    view=e[3].snapshot(e[2],MARKET,e[0][0],product=PRODUCT)
    assert view['status']=='live' and view['block_reason'] is None
    assert view['frames'][-1]['stage']=='waiting'
    e[0][0]+=6_000_000
    view=e[3].snapshot(e[2],MARKET,e[0][0],product=PRODUCT)
    assert view['status']=='data_blocked' and all(f['stage']=='data_blocked' for f in view['frames'])


def test_observed_stop_time_exit_and_lifecycle_do_not_rewrite_original_plan():
    for mode in ('stop','time'):
        e=env();item=failed_reclaim(e);frozen=copy.deepcopy(item['plan'])
        e[3].configure(CostProfile(instrument=MARKET,allowance=.1,paper_enabled=True).model_dump());quote(e,97.2)
        if mode=='stop':quote(e,92.8)
        else:
            item['paper']['hold_deadline_us']=e[0][0]+1_000_000
            quote(e,98,advance=2_000_000)
        assert item['stage']==('stopped' if mode=='stop' else 'time_exit') and item['plan']==frozen
        trace=e[1].autonomous_trace(item['id'])['items']
        assert [x['stage'] for x in trace]==['confirmation_pending','candidate','paper_active',item['stage']]
        assert trace[-1]['paper']['exit_quote']['bid']==(92.8 if mode=='stop' else 98)
        assert trace[0]['plan']==frozen
