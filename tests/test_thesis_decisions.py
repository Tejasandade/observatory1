from types import SimpleNamespace

from gold_observatory.thesis_decisions import source,key
from gold_observatory.signal_decisions import SignalDecisions
from gold_observatory.signal_policy import SignalPolicyStore
from gold_observatory.workspace_store import WorkspaceStore
from gold_observatory.setup_alerts import SetupAlerts
from gold_observatory.telegram_messages import plain_message
from test_entry_assistant import make_env,confirmed,quote,thesis
from test_signal_policy import settings,profile,state


def fixture():
    env=make_env();confirmed(env);quote(env,101.4,101.5)
    clock,store,engine,entry,t=env
    runtime=SimpleNamespace(entry=entry,products={'delta:BTCUSD':{'tick_size':'.5'}},
        autonomous=SimpleNamespace(items={},profile=lambda m:None),offline=False,fatal=None,broker_blocks=lambda:{})
    policy=SignalPolicyStore(WorkspaceStore(':memory:'))
    svc=SignalDecisions(policy,runtime)
    policy.release_provider=lambda now:{'status':'current','items':[]}
    return env,svc


def test_client_thesis_uses_shared_checks_and_own_costs_without_becoming_paper_entry():
    env,svc=fixture();clock,store,engine,entry,t=env
    s=svc.thesis_source(t['id']);d=svc.evaluate('owner',s,clock[0])
    assert s['id']==key(t['id'],t['version']) and s['tick_size']==.5
    assert d['watch_conditions_eligible'] and not d['paper_entry_eligible'] and not d['execution_eligible']
    assert d['state']=='watch_conditions_qualified'
    assert not svc.evaluate('owner',s,clock[0]+6_000_000)['watch_conditions_eligible']
    s['plan']['stop']=95.1
    assert any('price grid' in r for r in svc.evaluate('owner',s,clock[0])['reasons'])
    store.close();svc.policy.workspace.close()


def test_watch_delivery_is_current_per_account_and_never_reserves_capital():
    env,svc=fixture();clock,store,engine,entry,t=env
    p=profile(contracts=[dict(instrument='delta:BTCUSD',cash_per_price_unit=10,quantity_step=1,minimum_quantity=1,maximum_quantity=100,cost_per_quantity=0)])
    svc.policy.write('alice',0,settings=settings(p),now=clock[0])
    raw={k:v for k,v in state(p).items() if k not in ('observed_us','trading_day','profile_hash')}
    svc.policy.write('alice',1,account=('test',raw),now=clock[0])
    frozen=svc.thesis_source(t['id'])
    row={'id':'notice','kind':'setup','source':'thesis','source_id':t['id'],'owner_username':'alice',
         'instrument':t['instrument'],'timeframe':t['timeframe'],'stage':'entry_candidate','label':'My watch',
         'updated_us':clock[0],'entry_assessment':frozen}
    d=svc.watch('alice',row,clock[0],record=True)
    assert d['watch_conditions_eligible'] and d['notification_role']=='watch_only'
    assert svc.policy.workspace.db.execute('SELECT COUNT(*) FROM signal_reservations').fetchone()[0]==0
    assert svc.history('bob')==[] and len(svc.history('alice'))==1
    text=plain_message({**row,'signal_decision':d})
    assert 'does not admit an entry or reserve account risk' in text
    entry.put(thesis(),t['id'])
    changed=svc.watch('alice',row,clock[0],record=True)
    assert not changed['watch_conditions_eligible'] and any('edited or archived' in r for r in changed['reasons'])
    store.close();svc.policy.workspace.close()


def test_setup_subscription_freezes_complete_assessment_without_altering_thesis():
    env,svc=fixture();clock,store,engine,entry,t=env
    alerts=SetupAlerts(store);alerts.decision_source=svc.watch_source
    entry.states[t['id']]['stage']='confirmed'
    alerts.create({'source':'thesis','source_id':t['id'],'approach_distance':0},'owner',entry.states[t['id']])
    entry.states[t['id']]['stage']='entry_candidate'
    alerts.observe(entry,svc.runtime.autonomous,engine,clock[0])
    n=alerts.notifications('owner')[0]
    assert n['entry_assessment']['geometry']['quote_event_id']==entry.states[t['id']]['plan']['quote_event_id']
    before=n['entry_assessment']['plan']['stop']
    entry.items[t['id']]['invalidation']=94
    assert alerts.notifications('owner')[0]['entry_assessment']['plan']['stop']==before
    store.close();svc.policy.workspace.close()


def test_watch_telegram_renders_each_subscribers_checks_and_owner_copy(tmp_path):
    import asyncio
    from gold_observatory.telegram_alerts import TelegramAlerts,save_config
    env,svc=fixture();clock,store,engine,entry,t=env;sent=[]
    svc.policy.write('alice',0,settings=settings(profile(rules_confirmed=False)),now=clock[0])
    alerts=SetupAlerts(store);alerts.decision_source=svc.watch_source
    path=tmp_path/'telegram.json'
    save_config(path,dict(token='synthetic-only',enabled=True,owner_chat_ids=['1'],user_chat_ids={'owner':['1'],'alice':['2']},enabled_since_us=clock[0]-1))
    class API:
        def __init__(self,token):pass
        def call(self,method,body):sent.append(body);return {'message_id':len(sent)}
    worker=TelegramAlerts(store,path,API,clock=lambda:clock[0]/1e6);worker.watch_policy=svc.watch
    entry.states[t['id']]['stage']='confirmed'
    for who in ('owner','alice'):alerts.create({'source':'thesis','source_id':t['id'],'approach_distance':0},who,entry.states[t['id']])
    entry.states[t['id']]['stage']='entry_candidate';alerts.observe(entry,svc.runtime.autonomous,engine,clock[0])
    asyncio.run(worker.tick())
    assert len(sent)==3
    own=[m for m in sent if '<b>Account:</b> owner' in m['text']]
    clients=[m for m in sent if '<b>Account:</b> alice' in m['text']]
    assert len(own)==1 and own[0]['chat_id']=='1' and 'Conditions fit' in own[0]['text']
    assert {m['chat_id'] for m in clients}=={'1','2'} and all('Unconfirmed / blocked' in m['text'] for m in clients)
    assert svc.policy.workspace.db.execute('SELECT COUNT(*) FROM signal_reservations').fetchone()[0]==0
    store.close();svc.policy.workspace.close()
