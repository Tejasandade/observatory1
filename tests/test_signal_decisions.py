from copy import deepcopy
from types import SimpleNamespace

import pytest

from gold_observatory.signal_decisions import SignalDecisions, entry_checks
from gold_observatory.signal_policy import SignalPolicyStore
from gold_observatory.workspace_store import WorkspaceStore

NOW=1_800_000_000_000_000


def source():
    return dict(id='setup',instrument='delta:BTCUSD',timeframe='5m',side='long',stage='candidate',
                confirmed_us=NOW-2_000_000,entry_deadline_us=NOW+60_000_000,tick_size=.1,
                last_evidence_id='evidence',plan=dict(stop=99,target=103,entry_low=100,entry_high=101),
                geometry=dict(entry=100,risk=1,reward=3,additional_cost=.1,scenario_net_rr=2.9/1.1,
                              quote_event_us=NOW-1_000_000,quote_received_us=NOW-500_000,quote_event_id='quote'),
                last_quote=dict(bid=99.95,ask=100))


def service():
    policy=SignalPolicyStore(WorkspaceStore(':memory:'))
    rt=SimpleNamespace(offline=False,fatal=None,broker_blocks=lambda:{},products={'delta:BTCUSD':{'tick_size':.1},'delta:PAXGUSD':{'tick_size':.1}},
                       autonomous=SimpleNamespace(profile=lambda market:dict(allowance=.1,minimum_rr=1.5),items={'setup':source()}))
    svc=SignalDecisions(policy,rt)
    # Unit clocks are independent of the real on-disk headline cache.
    policy.release_provider=lambda now:{'status':'current','items':[]}
    return svc


@pytest.mark.parametrize('mutation,part',[
    (lambda x:x['geometry'].update(quote_received_us=NOW-6_000_000),'within 5 seconds'),
    (lambda x:x['geometry'].update(quote_event_us=NOW+1),'within 5 seconds'),
    (lambda x:x['geometry'].update(quote_event_us=NOW-3_000_000),'follow confirmation'),
    (lambda x:x.update(entry_deadline_us=NOW),'expired'),
    (lambda x:x['plan'].update(entry_high=99.9),'entry band'),
    (lambda x:x['geometry'].update(scenario_net_rr=99),'does not match'),
    (lambda x:x['last_quote'].update(ask=101),'Entry-side quote'),
    (lambda x:x.update(tick_size=None),'tick size'),
    (lambda x:x['geometry'].update(additional_cost=float('nan')),'explicit cost'),
])
def test_invalid_inputs_never_look_paper_eligible(mutation,part):
    x=source();mutation(x)
    assert any(part in r for r in entry_checks(x,NOW))


def test_ui_and_notification_share_identity_without_poll_writes():
    svc=service();x=source()
    ui=svc.evaluate('alice',x,NOW)
    assert ui['paper_entry_eligible'] and not ui['execution_eligible']
    assert svc.history('alice')==[]
    admitted=svc.admit('alice',x,NOW)
    delivery=svc.delivery('alice',dict(x,id='outbox',source_id='setup'),NOW+100)
    assert ui['decision_key']==admitted['decision_key']==delivery['decision_key']
    svc.delivery('alice',x,NOW+1000)
    assert len(svc.history('alice'))==2 and svc.history('bob')==[]
    assert svc.policy.workspace.db.execute('SELECT COUNT(*) FROM signal_reservations').fetchone()[0]==0
    svc.policy.workspace.close()


def test_outage_or_old_paper_is_not_a_new_eligible_entry():
    svc=service();x=source();x['paper']=dict(entry=100,entry_us=NOW,entry_quote=x['last_quote']);x['stage']='paper_active'
    svc.runtime.fatal='Capture stopped'
    d=svc.evaluate('alice',x,NOW)
    assert d['state']=='reference_paper_tracking' and d['status']=='blocked' and not d['paper_entry_eligible']
    svc.runtime.fatal=None
    assert not svc.evaluate('alice',x,NOW+6_000_000)['paper_entry_eligible']
    svc.runtime.autonomous.profile=lambda market:dict(allowance=.2,minimum_rr=1.5)
    assert any('Cost settings changed' in r for r in svc.evaluate('alice',source(),NOW)['reasons'])
    svc.policy.workspace.close()


def test_prop_admission_budget_is_atomic_and_separate_for_each_user():
    from test_signal_policy import settings,state
    svc=service();p=settings();svc.policy.write('alice',0,settings=p,now=NOW)
    raw=state(p['profiles'][0])
    raw={k:v for k,v in raw.items() if k not in ('observed_us','trading_day','profile_hash')}
    svc.policy.write('alice',1,account=('test',raw),now=NOW)
    x=source()
    # This fixture's prop contract supports PAXG rather than BTC.
    x['instrument']='delta:PAXGUSD'
    svc.runtime.autonomous.items[x['id']]=x
    first=svc.admit('alice',x,NOW)
    assert first['account_revision']==2
    assert first['status']=='within_declared_limits',first['reasons']
    assert svc.policy.workspace.db.execute('SELECT COUNT(*) FROM signal_reservations').fetchone()[0]==1
    svc.admit('alice',x,NOW+100)
    assert svc.policy.workspace.db.execute('SELECT COUNT(*) FROM signal_reservations').fetchone()[0]==1
    second=deepcopy(x);second['id']='other'
    svc.runtime.autonomous.items[second['id']]=second
    svc.admit('alice',second,NOW+100)
    third=deepcopy(x);third['id']='third'
    svc.runtime.autonomous.items[third['id']]=third
    assert svc.admit('alice',third,NOW+100)['status']=='blocked'
    # The Normal-mode account never inherits Alice's rules or reservations.
    assert svc.evaluate('bob',x,NOW)['mode']=='normal'
    svc.policy.workspace.close()


def test_queued_paper_entry_ages_into_status_without_a_new_admission(tmp_path):
    import asyncio
    from gold_observatory.storage import Store
    from gold_observatory.telegram_alerts import TelegramAlerts,save_config
    store=Store(str(tmp_path/'market.db'));path=tmp_path/'telegram.json';sent=[];clock=[NOW/1e6]
    save_config(path,dict(token='fixture-only',enabled=True,owner_chat_ids=['1'],user_chat_ids={'alice':['2']},enabled_since_us=NOW-1))
    class API:
        def __init__(self,token):pass
        def call(self,method,body):sent.append(body);return {'message_id':len(sent)}
    worker=TelegramAlerts(store,path,API,clock=lambda:clock[0],collector_only=True,cursor_prefix='fixture:')
    svc=service();worker.signal_admit=svc.admit;worker.signal_policy=svc.delivery
    x=source();x.update(stage='paper_active',updated_us=NOW,reason='Reference admission',family='break_retest',horizon='scalp',paper=dict(entry=100,entry_us=NOW,entry_quote=x['last_quote']))
    svc.runtime.autonomous.items[x['id']]=x
    store.save_autonomous(x);asyncio.run(worker.tick())
    assert not sent and len(svc.history('alice'))==1
    clock[0]+=6;worker.collector_only=False;asyncio.run(worker.tick())
    assert len(sent)==2 and all('DELAYED DELIVERY' in r['text'] and 'NOT A NEW ENTRY' in r['text'] for r in sent)
    assert len(svc.history('alice'))==1
    store.close();svc.policy.workspace.close()


def test_delivery_re_reserves_after_account_refresh_before_sending_old_queue():
    from test_signal_policy import settings,state
    svc=service();p=settings();svc.policy.write('alice',0,settings=p,now=NOW)
    raw={k:v for k,v in state(p['profiles'][0]).items() if k not in ('observed_us','trading_day','profile_hash')}
    svc.policy.write('alice',1,account=('test',raw),now=NOW)
    x=source();x['instrument']='delta:PAXGUSD'
    y=deepcopy(x);y['id']='old-second'
    svc.runtime.autonomous.items.update({x['id']:x,y['id']:y})
    assert svc.admit('alice',x,NOW)['paper_entry_eligible']
    assert svc.admit('alice',y,NOW)['paper_entry_eligible']
    svc.policy.write('alice',2,account=('test',raw),now=NOW+100)
    z=deepcopy(x);z['id']='new-after-refresh'
    svc.runtime.autonomous.items[z['id']]=z
    assert svc.admit('alice',z,NOW+100)['paper_entry_eligible']
    assert svc.delivery('alice',x,NOW+200)['paper_entry_eligible']
    assert not svc.delivery('alice',y,NOW+200)['paper_entry_eligible']
    assert svc.policy.workspace.db.execute('SELECT COUNT(*) FROM signal_reservations').fetchone()[0]==2
    svc.policy.workspace.close()


def test_notification_rechecks_latest_lifecycle_without_replacing_recorded_quote():
    svc=service();x=source();assert svc.admit('alice',x,NOW)['paper_entry_eligible']
    svc.runtime.autonomous.items[x['id']]['stage']='cancelled'
    d=svc.delivery('alice',x,NOW+1)
    assert not d['paper_entry_eligible'] and any('no longer' in r for r in d['reasons'])
    svc.runtime.autonomous.items.clear()
    assert not svc.delivery('alice',x,NOW+1)['paper_entry_eligible']
    svc.runtime.autonomous.items[x['id']]=deepcopy(x)
    svc.runtime.autonomous.items[x['id']]['geometry']['quote_event_us']=NOW-6_000_000
    assert any('Current setup' in r for r in svc.delivery('alice',x,NOW)['reasons'])
    svc.policy.workspace.close()
