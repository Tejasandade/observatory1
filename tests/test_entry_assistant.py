from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from gold_observatory.app import create_app
from gold_observatory.entry_assistant import EntryAssistant, ThesisInput, geometry
from gold_observatory.features import MarketEngine
from gold_observatory.models import Candle, Event, Quote, Book, iso_us
from gold_observatory.storage import Store
from gold_observatory.mt5_probe import probe
from gold_observatory.research import export_dataset, verify_export

BASE=iso_us('2026-10-04T10:00:00Z'); MIN=60_000_000

def thesis(side='long', **changes):
    return ThesisInput(instrument='delta:BTCUSD',label='Client support',side=side,
        timeframe='1m',lower=99,upper=100,invalidation=95 if side=='long' else 105,
        target=120 if side=='long' else 80,cost_allowance=.1,**changes).model_dump()

def bar(i, o=102,h=103,l=101,c=102,**kwargs):
    start=BASE+i*MIN
    return Event(instrument='delta:BTCUSD',event_us=start+MIN,received_us=start+MIN+5_000_000,
        channel='candles:1m',payload=Candle(timeframe='1m',start_us=start,end_us=start+MIN,
        open=o,high=h,low=l,close=c,complete=True,price_basis='venue_trades'),**kwargs)

def make_env(side='long'):
    clock=[BASE+20*MIN+6_000_000];store=Store(':memory:');engine=MarketEngine()
    for i in range(20):engine.apply(bar(i))
    coach=EntryAssistant(store,lambda:clock[0]);t=coach.put(thesis(side))
    # The interval already open when the thesis was armed provides references,
    # but cannot create a retrospectively qualified zone contact.
    clock[0]=bar(20).received_us;engine.apply(bar(20))
    return clock,store,engine,coach,t

def send(env,event):
    clock,store,engine,coach,t=env
    clock[0]=event.received_us;f=engine.apply(event)[-1];coach.on_candle(event,f)
    return coach.states[t['id']]

def quote(env,bid,ask,**kwargs):
    clock,_,engine,coach,t=env
    # A newly observed quote follows the candle-processing decision.
    clock[0]+=1000
    event=Event(instrument=kwargs.pop('instrument','delta:BTCUSD'),channel='quote',
        event_us=kwargs.pop('event_us',clock[0]),received_us=kwargs.pop('received_us',clock[0]),
        payload=Quote(bid=bid,ask=ask),**kwargs)
    engine.apply(event);coach.tick(engine);return coach.states[t['id']]

def confirmed(env,short=False):
    if short:
        send(env,bar(21,o=100,h=101,l=98,c=98.5))
        return send(env,bar(22,o=98.5,h=99,l=97,c=97.5))
    send(env,bar(21,o=99.5,h=101,l=98.5,c=100.5))
    return send(env,bar(22,o=100.5,h=102,l=100.2,c=101.5))

@pytest.mark.parametrize('side',['long','short'])
def test_causal_contact_reclaim_follow_through_and_actual_quote_rr(side):
    env=make_env(side);s=confirmed(env,side=='short');assert s['stage']=='confirmed'
    s=quote(env,97.3,97.4) if side=='short' else quote(env,101.4,101.5)
    assert s['stage']=='entry_candidate' and s['validated'] is False and s['probability'] is None
    assert s['plan']['entry']==(97.3 if side=='short' else 101.5)
    assert s['confirmation']['feature_id'] and len(s['confirmation']['reference_event_ids'])==21
    assert s['plan']['estimated_net_rr']<s['plan']['gross_rr']
    saved=env[1].entry_history('delta:BTCUSD')[0]
    assert saved['plan']['quote_event_id']==s['plan']['quote_event_id']


@pytest.mark.parametrize('field',['event_us','received_us'])
def test_quote_must_follow_the_actual_confirmation_decision(field):
    env=make_env();s=confirmed(env);decision=s['confirmation']['confirmed_us']
    assert decision> s['confirmation']['end_us']
    s=quote(env,101.4,101.5,**{field:decision})
    assert s['stage']=='quote_blocked' and 'after' in s['reason']
    assert quote(env,101.4,101.5)['stage']=='entry_candidate'


def test_quote_older_than_five_seconds_is_not_an_entry_or_live_preview():
    env=make_env();confirmed(env);quote(env,101.4,101.5)
    env[0][0]+=6_000_000;env[3].tick(env[2])
    assert env[3].states[env[4]['id']]['stage']=='quote_blocked'
    x=env[3].snapshot('delta:BTCUSD',engine=env[2])['items'][0]
    assert x['live_context'] is None and x['live_plan'] is None

def test_no_retrospective_candle_revision_or_different_market_confirmation():
    env=make_env();coach=env[3];t=env[4];clock=env[0]
    for event in [bar(20,o=99.5,h=102,l=99,c=101),bar(21,o=99.5,h=102,l=99,c=101,historical=True),
                  bar(21,o=99.5,h=102,l=99,c=101,ingest_revision=1),
                  bar(21,o=99.5,h=102,l=99,c=101).model_copy(update={'instrument':'delta:PAXGUSD'})]:
        clock[0]=event.received_us;f=env[2].apply(event)[-1];coach.on_candle(event,f)
    assert coach.states[t['id']]['touch'] is None

def test_gaps_reset_reclaim_and_no_future_confirmation():
    env=make_env();send(env,bar(21,o=99.5,h=101,l=98.5,c=100.5));s=send(env,bar(23,o=101,h=104,l=101,c=103))
    assert s['confirmation'] is None and s['reaction'] is None

def test_chase_costs_rr_spread_and_clock_guards():
    env=make_env();confirmed(env)
    assert quote(env,104,104.1)['stage']=='do_not_chase'
    assert quote(env,101,102)['stage']=='spread_blocked'
    env[3].items[env[4]['id']]['cost_allowance']=None
    assert quote(env,101.4,101.5)['stage']=='costs_missing'
    env[3].items[env[4]['id']]['cost_allowance']=10
    assert quote(env,101.4,101.5)['stage']=='rr_blocked'
    assert quote(env,101.4,101.5,event_us=env[0][0]+1_000_000)['stage']=='quote_blocked'
    env[0][0]+=30_000_000;env[3].tick(env[2]);assert env[3].states[env[4]['id']]['stage']=='quote_blocked'

def test_invalidation_expiry_and_restart_reset_are_audited():
    env=make_env();confirmed(env);s=quote(env,94.9,95);assert s['stage']=='invalidated'
    assert quote(env,101,101.1)['stage']=='invalidated'
    coach=EntryAssistant(env[1],lambda:env[0][0]);s=coach.states[env[4]['id']]
    assert s['stage']=='invalidated'  # restart never resurrects invalidated thesis
    env=make_env();confirmed(env);coach=EntryAssistant(env[1],lambda:env[0][0]);s=coach.states[env[4]['id']]
    assert s['stage']=='watching' and s['reaction'] is None
    env[0][0]+=25*3600_000_000;coach.tick(env[2]);assert s['stage']=='expired'

def test_lost_reclaim_needs_new_confirmation_and_offline_blocks_candidate():
    env=make_env();confirmed(env);quote(env,101.4,101.5)
    env[3].tick(env[2],unavailable=True);assert env[3].states[env[4]['id']]['stage']=='feed_blocked'
    s=quote(env,99.4,99.5);assert s['stage']=='watching' and s['confirmation'] is None
    assert quote(env,101.4,101.5)['stage']=='watching'

def test_live_quote_proximity_does_not_confirm_an_entry():
    env=make_env();quote(env,99.5,99.6)
    item=env[3].snapshot('delta:BTCUSD',engine=env[2])['items'][0]
    assert item['live_context']['zone_state']=='inside_zone'
    assert item['assessment']['touch'] is None and item['assessment']['stage']=='watching'
    assert next(c for c in item['explanation']['checks'] if c['label']=='Fresh post-confirmation quote')['status']=='pending'
    assert env[3].snapshot('delta:PAXGUSD',engine=env[2])['items']==[]


def test_newer_quote_is_used_instead_of_an_older_cached_book():
    env=make_env();confirmed(env);clock,_,engine,coach,t=env
    engine.apply(Event(instrument='delta:BTCUSD',channel='ob_l2',event_us=clock[0]-6_000_000,received_us=clock[0]-6_000_000,
        payload=Book(bids=[dict(price=101,size=1)],asks=[dict(price=101.5,size=1)],coverage='top_15_snapshot')))
    assert quote(env,101.4,101.5)['stage']=='entry_candidate'
    assert coach.snapshot('delta:BTCUSD',engine=engine)['items'][0]['live_context']['bid']==101.4

def test_edit_version_and_entry_window_reset_without_fills():
    env=make_env();confirmed(env);t=env[4]
    updated=env[3].put(thesis(),t['id']);assert updated['version']==2 and env[3].states[t['id']]['touch'] is None
    assert len(env[1].db.execute('SELECT * FROM trade_theses').fetchall())==2
    env=make_env();confirmed(env);env[0][0]+=4*MIN;env[3].tick(env[2]);s=env[3].states[env[4]['id']]
    assert s['stage']=='watching' and s['confirmation'] is None and s['plan'] is None

def test_input_geometry_and_nonfinite_values():
    for data in [{'target':99},{'lower':101},{'cost_allowance':float('nan')},{'invalidation':100}]:
        with pytest.raises(ValidationError):ThesisInput.model_validate({**thesis(),**data})
    assert geometry(thesis(),101)['stop']==95

def test_api_validates_drawing_link_and_export_preserves_theses(tmp_path):
    path=str(tmp_path/'test.sqlite')
    with TestClient(create_app(path,offline=True)) as client:
        invalid=client.post('/api/theses',json={**thesis(),'drawing_id':'missing'})
        assert invalid.status_code==400
        r=client.post('/api/theses',json=thesis());assert r.status_code==201
        state=client.get('/api/state?instrument=delta:BTCUSD').json()
        assert state['entry_assistant']['items'][0]['id']==r.json()['id']
        assert client.put('/api/theses/'+r.json()['id'],json=thesis()).json()['version']==2
        assert client.post('/api/theses/'+r.json()['id']+'/archive',json={}).status_code==200
    manifest=export_dataset(path,str(tmp_path/'export'))
    assert manifest['files']['trade_theses.jsonl']['rows']==3
    assert manifest['files']['entry_assessments.jsonl']['rows']==2
    assert verify_export(str(tmp_path/'export'))['status']=='verified'

class FakeMT5:
    TIMEFRAME_M1=1
    def __init__(self):self.account=SimpleNamespace(server='Server-A',login=123,trade_allowed=False);self.closed=False
    def initialize(self,path,timeout):return True
    def terminal_info(self):return SimpleNamespace(connected=True)
    def account_info(self):return self.account
    def symbol_info(self,symbol):return SimpleNamespace(name=symbol,visible=True,trade_tick_size=.01)
    def symbol_info_tick(self,symbol):return SimpleNamespace(time_msc=BASE//1000,bid=4000,ask=4000.1)
    def copy_rates_from_pos(self,*args):return [{'time':BASE//1_000_000,'open':4000,'high':4001,'low':3999,'close':4000,'tick_volume':17,'spread':10,'real_volume':0}]
    def shutdown(self):self.closed=True

def test_mt5_probe_is_pinned_market_data_only_and_fails_on_trading_permission():
    api=FakeMT5();r=probe(api,'explicit.exe','Server-A','GOLDm',123)
    assert api.closed and 'login' not in r and 'balance' not in r and r['symbol']=='GOLDm'
    assert r['raw_m1_bars'][0]['tick_volume']==17 and r['raw_m1_bars'][0]['real_volume']==0
    for change in [{'server':'wrong'},{'login':124},{'trade_allowed':True}]:
        api=FakeMT5();api.account=SimpleNamespace(**{**vars(api.account),**change})
        with pytest.raises(ValueError):probe(api,'explicit.exe','Server-A','GOLDm',123)
        assert api.closed

