import asyncio
import copy
from datetime import datetime,timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from gold_observatory.signal_policy import FirmProfile,PolicySettings,SignalPolicyStore,assess,trading_day
from gold_observatory.workspace_store import WorkspaceStore,WorkspaceError
from gold_observatory.models import digest,Candle,Event
from gold_observatory.signal_intelligence import correlations,parse_calendar
from gold_observatory.access import allowed_write

NOW=int(datetime(2026,11,2,10,tzinfo=timezone.utc).timestamp()*1e6)


def profile(**changes):
    return FirmProfile.model_validate(dict(id='test',name='Custom trial',rules_url='https://example.com/rules',rules_confirmed=True,
        initial_balance=100000,daily_loss_percent=5,total_loss_percent=10,reset_timezone='UTC',news_restricted=False,
        weekdays=list(range(7)),allow_overnight=True,allow_weekend=True,
        contracts=[dict(instrument='delta:PAXGUSD',cash_per_price_unit=10,quantity_step=1,minimum_quantity=1,maximum_quantity=100,cost_per_quantity=0)])|changes).model_dump()


def candidate(now=NOW):
    return dict(id='signal',instrument='delta:PAXGUSD',timeframe='5m',side='long',stage='candidate',updated_us=now,
        confirmed_us=now-2000000,reason='Qualified quote',plan=dict(stop=99,target=103,entry_low=100,entry_high=101),
        geometry=dict(entry=100,risk=1,reward=3,scenario_net_rr=3,additional_cost=0,quote_event_us=now-1000000,quote_received_us=now))


def state(p=None):
    p=p or profile()
    return dict(balance=100000,equity=100000,day_start_balance=100000,day_start_equity=100000,
        peak_eod_balance=100000,peak_equity=100000,open_risk=0,correlated_open_risk=0,trades_today=0,
        open_positions=0,trading_days=0,observed_us=NOW,trading_day=trading_day(p,NOW),profile_hash=digest(p))


def settings(p=None):return PolicySettings(mode='prop',active_profile='test',profiles=[p or profile()]).model_dump()


def test_normal_preserves_engine_mode_and_prop_requires_state():
    assert assess(PolicySettings().model_dump(),{},candidate(),NOW)['status']=='normal'
    assert assess(settings(),{},candidate(),NOW)['status']=='blocked'
    r=assess(settings(),{'test':state()},candidate(),NOW)
    assert r['status']=='within_declared_limits' and r['scenario_quantity']==25 and r['scenario_loss']==250
    assert r['execution_eligible'] is False


def test_assessment_expiry_respects_account_and_news_boundaries():
    now=NOW+299_000_000
    r=assess(settings(),{'test':state()},candidate(now),now)
    assert r['status']=='within_declared_limits' and r['valid_until_us']==NOW+300_000_000
    news=PolicySettings(news_guard=True,automatic_calendar=False,calendar_verified_until_us=NOW+86400_000_000).model_dump()
    news['_calendar_reviewed_us']=NOW
    news['calendar']=[dict(title='Release',at_us=NOW+3600_000_000+300_000_000+2_000_000,end_us=None,instruments=[])]
    before=assess(news,{},candidate(NOW),NOW)
    assert before['status']=='normal' and before['valid_until_us']==NOW+2_000_000
    assert assess(news,{},candidate(NOW+3_000_000),NOW+3_000_000)['status']=='blocked'


def test_client_watch_holding_time_is_not_inferred_from_confirmation_frame():
    c=candidate()|{'origin':'client_thesis','planned_hold_s':None}
    p=profile(allow_overnight=False)
    assert any('maximum holding' in r for r in assess(settings(p),{'test':state(p)},c,NOW)['reasons'])
    c['planned_hold_s']=3600
    assert not any('maximum holding' in r for r in assess(settings(p),{'test':state(p)},c,NOW)['reasons'])


@pytest.mark.parametrize('update,reason',[
    ({'equity':95000},'exhausted'),({'trades_today':3},'Daily trade'),({'open_positions':2},'Open-position'),
    ({'open_risk':1000},'exhausted'),({'open_risk':500,'correlated_open_risk':500},'exhausted')])
def test_account_limits_block(update,reason):
    r=assess(settings(),{'test':state()|update},candidate(),NOW)
    assert r['status']=='blocked' and any(reason in x for x in r['reasons'])


def test_stale_reset_and_profile_edit_never_reuse_state():
    s=settings();st=state()
    assert assess(s,{'test':st},candidate(NOW+301000000),NOW+301000000)['status']=='blocked'
    assert assess(s,{'test':st|{'observed_us':NOW+86400e6}},candidate(NOW+86400e6),NOW+86400e6)['status']=='blocked'
    s['profiles'][0]['risk_percent']=.1
    assert assess(s,{'test':st},candidate(),NOW)['status']=='blocked'


def test_trailing_drawdown_uses_declared_high_water_mark():
    p=profile(drawdown_basis='intraday_equity');st=state(p)|{'peak_equity':110000}
    r=assess(settings(p),{'test':st},candidate(),NOW)
    assert r['total_floor']==100000 and r['status']=='blocked'


def test_net_costs_quantity_rounding_and_minimum_trade():
    p=profile(risk_percent=.01);p['contracts'][0]['cost_per_quantity']=2.0
    st=state(p);r=assess(settings(p),{'test':st},candidate(),NOW)
    assert r['status']=='blocked' and any('minimum trade quantity' in x for x in r['reasons'])
    p['risk_percent']=.1;r=assess(settings(p),{'test':state(p)},candidate(),NOW)
    assert r['scenario_quantity']==8 and r['scenario_loss']==96


def test_weekend_hold_and_news_calendar_windows():
    p=profile(allow_weekend=False);t=int(datetime(2026,11,6,23,30,tzinfo=timezone.utc).timestamp()*1e6)
    st=state(p)|{'observed_us':t,'trading_day':trading_day(p,t)}
    assert any('weekend' in x for x in assess(settings(p),{'test':st},candidate(t),t)['reasons'])
    p=profile(news_restricted=True);s=settings(p);s['_calendar_reviewed_us']=NOW
    s['calendar_verified_until_us']=NOW+7200e6
    assert assess(s,{'test':state(p)},candidate(),NOW)['status']=='within_declared_limits'
    s['calendar']=[dict(title='CPI',at_us=NOW+1800e6,source='BLS',instruments=[])]
    assert any('CPI' in x for x in assess(s,{'test':state(p)},candidate(),NOW)['reasons'])
    s['calendar']=[];s['_calendar_reviewed_us']=NOW-86401e6
    assert assess(s,{'test':state(p)},candidate(),NOW)['status']=='blocked'


def test_reset_timezone_handles_dst():
    p=profile(reset_timezone='Europe/Prague')
    assert trading_day(p,int(datetime(2026,10,24,22,30,tzinfo=timezone.utc).timestamp()*1e6))=='2026-10-25'
    assert trading_day(p,int(datetime(2026,10,25,22,30,tzinfo=timezone.utc).timestamp()*1e6))=='2026-10-25'


def test_scoped_durable_store_revision_deletion_and_monotonic_peaks(tmp_path):
    w=WorkspaceStore(tmp_path/'workspace.db');s=SignalPolicyStore(w)
    d=s.write('alice',0,settings=settings(),now=NOW)
    assert s.read('bob')['settings']['mode']=='normal'
    raw={k:v for k,v in state().items() if k not in ('observed_us','trading_day','profile_hash')}
    d=s.write('alice',1,account=('test',raw),now=NOW)
    assert s.evaluate('alice',candidate(),NOW)['status']=='within_declared_limits'
    with pytest.raises(WorkspaceError):s.write('alice',1,settings=settings())
    with pytest.raises(WorkspaceError):s.write('alice',2,account=('test',raw|{'peak_equity':99999,'equity':99998}),now=NOW)
    d=s.write('alice',2,settings=PolicySettings().model_dump(),now=NOW)
    assert not d['accounts'] and d['settings']['mode']=='normal'
    w.close();w=WorkspaceStore(tmp_path/'workspace.db');assert SignalPolicyStore(w).read('alice')['revision']==3;w.close()


def test_validation_rejects_unsafe_values_and_missing_profile():
    with pytest.raises(ValidationError):profile(risk_percent=float('nan'))
    with pytest.raises(ValidationError):profile(rules_url='')
    with pytest.raises(ValidationError):PolicySettings(mode='prop')
    with pytest.raises(ValidationError):profile(reset_timezone='made/up')
    assert allowed_write('viewer','PUT','/api/signal-policy')
    assert not allowed_write('viewer','PUT','/api/autonomous/cost-profile')


def test_correlation_uses_aligned_returns_excludes_future_and_gaps():
    series={}
    for market,sign in [('delta:BTCUSD',1),('delta:PAXGUSD',-1)]:
        events=[];price=100
        for i in range(45):
            start=NOW-(45-i)*3600_000_000;prior=price;price*=1+sign*(i%3+1)*.001
            events.append(Event(instrument=market,event_us=start+3600_000_000,received_us=start+3600_000_000,channel='candles:1h',
                payload=Candle(timeframe='1h',start_us=start,end_us=start+3600_000_000,open=prior,high=max(prior,price),low=min(prior,price),close=price,complete=True,price_basis='venue_trades')))
        series[market,'1h']=events
    engine=SimpleNamespace(series=series)
    r=correlations(engine,NOW)['pairs'][0]
    assert r['samples']==44 and r['correlation']<-.99 and r['status']=='measured'
    engine.series['delta:PAXGUSD','1h']=engine.series['delta:PAXGUSD','1h'][-10:]
    assert correlations(engine,NOW)['pairs'][0]['status']=='insufficient_data'


def test_ics_requires_explicit_times_and_import_does_not_certify_coverage():
    text='BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20261103T133000Z\nSUMMARY:CPI\nEND:VEVENT\nEND:VCALENDAR'
    r=parse_calendar(text,NOW);assert r[0]['title']=='CPI'
    with pytest.raises(ValueError):parse_calendar(text.replace('DTSTART:20261103T133000Z','DTSTART:20261103T133000'),NOW)
    with pytest.raises(ValueError):parse_calendar(text.replace('SUMMARY:CPI','SUMMARY:CPI\nRRULE:FREQ=DAILY'),NOW)


def test_personal_entry_filter_does_not_block_other_subscriber_or_exit(tmp_path):
    from gold_observatory.storage import Store
    from gold_observatory.telegram_alerts import TelegramAlerts,save_config
    journal=Store(str(tmp_path/'market.db'));w=WorkspaceStore(tmp_path/'workspace.db');policies=SignalPolicyStore(w)
    policies.write('alice',0,settings=settings(),now=NOW)  # no fresh account state: blocked
    config=dict(token='fixture-only',enabled=True,enabled_since_us=NOW-1,owner_chat_ids=['1'],user_chat_ids={'alice':['1'],'bob':['2']})
    path=tmp_path/'telegram.json';save_config(path,config)
    worker=TelegramAlerts(journal,path,clock=lambda:NOW/1e6);worker.signal_policy=policies.evaluate
    rows=worker.signal_rows(candidate(),config)
    assert [r['owner_username'] for r in rows]==['bob']
    outcome=candidate()|{'stage':'target_reached','paper':{'entry':100,'exit':103,'net_r':3}}
    assert {r['owner_username'] for r in worker.signal_rows(outcome,config)}=={'alice','bob'}
    journal.close();w.close()


def test_delivery_rechecks_policy_after_enqueue_without_sending(tmp_path):
    from gold_observatory.storage import Store
    from gold_observatory.telegram_alerts import TelegramAlerts,save_config
    journal=Store(str(tmp_path/'market.db'));path=tmp_path/'telegram.json'
    config=dict(token='fixture-only',enabled=True,enabled_since_us=NOW-1,owner_chat_ids=['1'],user_chat_ids={'alice':['1']})
    save_config(path,config);sent=[]
    class API:
        def __init__(self,token):pass
        def call(self,*args):sent.append(args);return {'message_id':1}
    worker=TelegramAlerts(journal,path,API,clock=lambda:NOW/1e6)
    row=worker.signal_rows(candidate(),config)[0]
    with journal.db:worker.enqueue(row,config)
    worker.signal_policy=lambda *args:{'status':'blocked','reasons':['stale account']}
    asyncio.run(worker.tick())
    assert not sent and worker.deliveries([row['id']])[row['id']][0]['status']=='cancelled'
    journal.close()


def test_prop_alerts_reserve_shared_budget_until_next_account_declaration(tmp_path):
    w=WorkspaceStore(tmp_path/'workspace.db');store=SignalPolicyStore(w)
    store.write('alice',0,settings=settings(profile(max_positions=1)),now=NOW)
    raw={k:v for k,v in state().items() if k not in ('observed_us','trading_day','profile_hash')}
    store.write('alice',1,account=('test',raw),now=NOW)
    first=store.admit('alice',candidate(),NOW)
    assert first['status']=='within_declared_limits'
    assert store.evaluate('alice',candidate(),NOW)['status']=='within_declared_limits'  # own queued alert not double counted
    second=store.admit('alice',candidate()|{'id':'other'},NOW)
    assert second['status']=='blocked'
    assert store.evaluate('alice',candidate()|{'id':'other'},NOW)['pending_entry_reservations']==1
    store.write('alice',2,account=('test',raw),now=NOW+1)
    assert store.evaluate('alice',candidate()|{'id':'other'},NOW+1)['status']=='within_declared_limits'
    w.close()
