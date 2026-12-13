from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from gold_observatory.models import digest
from gold_observatory.signal_execution import FeeSchedule, product_record, costs, MAX_AGE_US
from gold_observatory.signal_policy import SignalPolicyStore
from gold_observatory.signal_review import SignalReview
from gold_observatory.workspace_store import WorkspaceStore

NOW = 1_800_000_000_000_000


def product(symbol='BTCUSD', rate='.0005'):
    return dict(symbol=symbol, contract_type='perpetual_futures', state='live', trading_status='operational',
                taker_commission_rate=rate, tick_size='.1', contract_value='.001')


def source(market='delta:BTCUSD', allowance=.2):
    return dict(id='setup',instrument=market,timeframe='5m',side='long',stage='candidate',
                confirmed_us=NOW-2_000_000,entry_deadline_us=NOW+60_000_000,tick_size=.1,
                last_evidence_id='evidence',plan=dict(stop=99,target=103,entry_low=100,entry_high=101),
                geometry=dict(entry=100,risk=1,reward=3,additional_cost=allowance,scenario_net_rr=(3-allowance)/(1+allowance),
                              quote_event_us=NOW-1_000_000,quote_received_us=NOW-500_000,quote_event_id='quote'),
                last_quote=dict(bid=99.95,ask=100))


def service(tmp_path, allowance=.2):
    policy=SignalPolicyStore(WorkspaceStore(':memory:'))
    fee=FeeSchedule(tmp_path/'fees.json')
    for market in ('delta:BTCUSD','delta:PAXGUSD'):
        fee.rows[market]=product_record(market,product(market.split(':')[1]),NOW-1_000_000)
    rt=SimpleNamespace(offline=False,fatal=None,broker_blocks=lambda:{},performance={},
        products={m:dict(tick_size='.1',contract_value='.001') for m in fee.rows},
        autonomous=SimpleNamespace(profile=lambda market:dict(allowance=allowance,minimum_rr=1.5),items={'setup':source(allowance=allowance)}))
    svc=SignalReview(policy,rt,fee)
    policy.release_provider=lambda now:dict(status='current',items=[])
    return svc,fee


@pytest.mark.parametrize('change', [dict(taker_commission_rate='NaN'),dict(taker_commission_rate=True),
    dict(taker_commission_rate='-.1'),dict(contract_value='0'),dict(trading_status='halted'),dict(symbol='ETHUSD')])
def test_bad_product_metadata_cannot_create_a_fee_observation(change):
    with pytest.raises((ValueError,TypeError,KeyError)):
        product_record('delta:BTCUSD',product()|change,NOW)


def test_fee_observation_persists_and_failed_refresh_cannot_extend_its_age(tmp_path,monkeypatch):
    import gold_observatory.signal_execution as module
    monkeypatch.setattr(module,'now_us',lambda:NOW)
    path=tmp_path/'fees.json';fee=FeeSchedule(path)
    fee.refresh(lambda url:json.dumps(dict(success=True,result=product(url.rsplit('/',1)[1]))).encode())
    restored=FeeSchedule(path)
    assert restored.snapshot('delta:BTCUSD',NOW)['status']=='current'
    ident=restored.rows['delta:BTCUSD']['id']
    restored.refresh(lambda url:(_ for _ in ()).throw(TimeoutError()))
    assert restored.rows['delta:BTCUSD']['id']==ident
    assert restored.snapshot('delta:BTCUSD',NOW+MAX_AGE_US)['status']=='stale'
    assert FeeSchedule(path).rows['delta:BTCUSD']['id']==ident


def test_fee_floor_uses_both_legs_and_tax_without_counting_spread_twice():
    row=product_record('delta:BTCUSD',product(),NOW-1)
    snap=dict(status='current',product=row,valid_until_us=NOW+MAX_AGE_US)
    c=costs(source(),snap,dict(tick_size=.1,contract_value=.001),NOW)
    assert c['fee_floor']==pytest.approx((100+103)*.0005*1.18)
    assert c['status']=='covered' and c['remaining_cost_allowance']==pytest.approx(.2-c['fee_floor'])
    assert c['fee_adjusted_net_rr']==pytest.approx(2.8/1.2)
    assert c['required_win_rate']==pytest.approx(.3)
    assert costs(source(allowance=.1),snap,dict(tick_size=.1,contract_value=.001),NOW)['status']=='blocked'
    assert costs(source(),snap,dict(tick_size=.5,contract_value=.001),NOW)['status']=='blocked'


def test_missing_stale_or_future_fees_cannot_qualify_a_new_entry(tmp_path):
    svc,fee=service(tmp_path)
    for stamp in (NOW-MAX_AGE_US,NOW+1):
        fee.rows['delta:BTCUSD']=product_record('delta:BTCUSD',product(),stamp)
        result=svc.evaluate('alice',source(),NOW)
        assert not result['paper_entry_eligible'] and result['execution_costs']['status']=='blocked'
    fee.rows.clear()
    assert not svc.admit('alice',source(),NOW)['paper_entry_eligible']
    svc.policy.workspace.close()


def test_chart_admission_delivery_share_exact_review_and_polling_never_writes(tmp_path):
    svc,fee=service(tmp_path)
    ui=svc.evaluate('alice',source(),NOW)
    assert ui['paper_entry_eligible'] and not ui['execution_eligible']
    assert ui['brief']['costs']['required_win_rate']==pytest.approx(.3)
    assert svc.history('alice')==[]
    admitted=svc.admit('alice',source(),NOW)
    delivered=svc.delivery('alice',source(),NOW+100)
    assert ui['decision_key']==admitted['decision_key']==delivered['decision_key']
    assert ui['brief']['quote_event_id']=='quote' and len(svc.history('alice'))==2
    fee.rows['delta:BTCUSD']=product_record('delta:BTCUSD',product(rate='.002'),NOW)
    changed=svc.delivery('alice',source(),NOW+100)
    assert not changed['paper_entry_eligible'] and changed['decision_key']!=delivered['decision_key']
    assert any('below the current taker-fee' in r for r in changed['reasons'])
    svc.policy.workspace.close()


def test_fee_failure_precedes_atomic_reservation_and_owner_batch_is_idempotent(tmp_path):
    from test_signal_policy import settings,state
    svc,fee=service(tmp_path,allowance=.1)
    p=settings();svc.policy.write('alice',0,settings=p,now=NOW)
    account={k:v for k,v in state(p['profiles'][0]).items() if k not in ('observed_us','trading_day','profile_hash')}
    svc.policy.write('alice',1,account=('test',account),now=NOW)
    s=source('delta:PAXGUSD',.1);svc.runtime.autonomous.items['setup']=s
    assert not svc.admit('alice',s,NOW)['paper_entry_eligible']
    assert svc.policy.workspace.db.execute('SELECT count(*) FROM signal_reservations').fetchone()[0]==0
    s=source('delta:PAXGUSD',.2);svc.runtime.autonomous.items['setup']=s
    svc.runtime.autonomous.profile=lambda market:dict(allowance=.2,minimum_rr=1.5)
    for _ in range(2):assert svc.admit('alice',s,NOW)['paper_entry_eligible']
    assert svc.policy.workspace.db.execute('SELECT count(*) FROM signal_reservations').fetchone()[0]==1
    second=deepcopy(s);second['id']='second';svc.runtime.autonomous.items['second']=second
    assert svc.admit('alice',second,NOW)['paper_entry_eligible']
    third=deepcopy(s);third['id']='third';svc.runtime.autonomous.items['third']=third
    assert not svc.admit('alice',third,NOW)['paper_entry_eligible']
    assert svc.evaluate('bob',s,NOW)['pending_entry_reservations']==0
    svc.policy.workspace.close()


def test_brief_uses_only_already_observed_news_and_distinguishes_break_even_from_prediction(tmp_path):
    svc,_=service(tmp_path)
    item=dict(id='news',title='<Release & update>',url='https://www.bls.gov/news.release/test.htm',
              category='Economic release',published_us=NOW-3600_000_000,observed_us=NOW-3500_000_000)
    svc.policy.release_provider=lambda now:dict(status='current',items=[item,item|dict(id='future',observed_us=NOW+1)])
    s=source();s['context_checks']={'frames':[dict(timeframe='1h',state='directional_up',event_us=NOW-3600_000_000,ready=True,status='current')]}
    b=svc.evaluate('alice',s,NOW)['brief']
    assert [r['id'] for r in b['recent_official_releases']]==['news']
    assert 'not a prediction' in b['validation'] and b['frames_at_setup'][0]['event_us']==NOW-3600_000_000
    from gold_observatory.telegram_messages import payload
    message=payload(s|dict(kind='signal',signal_decision={'brief':b},updated_us=NOW))['text']
    assert '&lt;Release &amp; update&gt;' in message
    assert 'Break-even win rate' in message and '30.0%' in message
    svc.policy.workspace.close()


def test_real_api_and_delivery_callback_use_the_same_review_without_network(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from gold_observatory.app import create_app
    import gold_observatory.signal_policy_api as api
    monkeypatch.setattr(api,'now_us',lambda:NOW)
    app=create_app(str(tmp_path/'offline.sqlite3'),offline=True)
    with TestClient(app) as client:
        rt=app.state.runtime
        rt.fatal=None;rt.broker_blocks=lambda:{}
        rt.autonomous.tick=lambda *args,**kwargs:None  # Keep the synthetic setup stable; test the API adapter, not the market clock.
        rt.products['delta:BTCUSD']=dict(tick_size='.1',contract_value='.001')
        rt.autonomous.profiles['delta:BTCUSD']=dict(allowance=.2,minimum_rr=1.5,paper_enabled=False)
        rt.autonomous.items['setup']=source()
        app.state.execution_fees.rows['delta:BTCUSD']=product_record('delta:BTCUSD',product(),NOW-1)
        app.state.signal_policy.release_provider=lambda now:dict(status='current',items=[])
        response=client.get('/api/signal-policy/review')
        assert response.status_code==200,response.text
        ui=response.json()['items'][0]['policy']
        delivery=rt.telegram.signal_policy('owner',source(),NOW)
        assert not ui['paper_entry_eligible'] and ui['decision_key']==delivery['decision_key'],ui['reasons']
        assert ui['execution_costs']['status']=='covered'
        assert any('Offline archive' in reason for reason in ui['reasons'])
        assert ui['brief']['version']=='signal-review-v2'
        assert 'trade-ticket.js?v=85' in client.get('/').text
        app.state.execution_fees.rows.clear()
        assert not rt.telegram.signal_policy('owner',source(),NOW)['paper_entry_eligible']
