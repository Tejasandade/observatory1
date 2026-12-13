from copy import deepcopy
from gold_observatory.entry_readiness import describe,next_condition
from gold_observatory.signal_execution import costs,opportunity,product_record,MAX_AGE_US
from test_signal_review import NOW,source,product,service


def watch():
    return dict(id='watch',instrument='delta:BTCUSD',timeframe='15m',side='long',
        stage='confirmation_pending',phase='awaiting_followthrough',geometry=None,
        confirmed_us=None,plan=dict(trigger=101,entry_low=101,entry_high=102,stop=99,target=110))


def test_unconfirmed_watch_has_precise_close_condition_and_no_false_fee_fault():
    s=watch();fee=product_record(s['instrument'],product(),NOW-1)
    check=costs(s,dict(status='current',product=fee,valid_until_us=NOW+MAX_AGE_US),dict(tick_size='.1',contract_value='.001'),NOW)
    assert check['status']=='pending' and 'entry quote' in check['reasons'][0]
    assert 'cannot be bound' not in ' '.join(check['reasons']) and check['reasons']
    r=describe(s,{'execution_costs':check,'account_reasons':check['reasons']},NOW,{'minimum_rr':1.5})
    assert r['verdict']=='WAIT' and r['step']=='confirmation'
    assert 'CLOSE at or above 101.00' in r['next_condition']
    assert r['entry'] is None and not r['entry_qualified'] and not r['live_order_signal']
    assert next(c for c in r['checks'] if c['id']=='costs')['status']=='pending'
    assert next(c for c in r['checks'] if c['id']=='account')['status']=='passed'


def test_price_confirmation_is_not_qualification_and_stale_quote_stays_wait(tmp_path):
    svc,fees=service(tmp_path);s=source();s['geometry']=None
    result=svc.evaluate('alice',s,NOW)
    assert not result['paper_entry_eligible']
    assert result['readiness']['step']=='entry_checks' and result['readiness']['verdict']=='WAIT'
    assert not result['readiness']['live_order_signal']
    s=source();s['geometry']['quote_received_us']=NOW-6e6
    assert svc.evaluate('alice',s,NOW)['readiness']['verdict']=='WAIT'
    svc.policy.workspace.close()


def test_paper_qualified_plan_matches_the_exact_shared_assessment(tmp_path):
    svc,fees=service(tmp_path);s=source();r=svc.evaluate('alice',s,NOW)
    assert r['paper_entry_eligible'] and r['readiness']['verdict']=='PAPER ENTRY'
    assert r['readiness']['entry']==100 and r['readiness']['stop']==99 and r['readiness']['target']==103
    assert r['brief']['readiness']==r['readiness'] and not r['readiness']['live_order_signal']
    s['stage']='paper_active';s['paper']={'entry':100}
    assert svc.evaluate('alice',s,NOW)['readiness']['verdict']=='PAPER POSITION'
    svc.policy.workspace.close()


def test_retest_and_short_close_rules_are_not_relabelled_as_entry_prices():
    s=watch();s.update(phase='awaiting_retest',boundary=100,side='short')
    assert 'bearish 15m' in next_condition(s) and 'close below' in next_condition(s)
    s['phase']='awaiting_followthrough'
    assert 'CLOSE at or below 101.00' in next_condition(s)
    s['stage']='invalidated';assert 'ended' in next_condition(s)


def test_economic_filter_rejects_a_whole_band_only_when_no_entry_can_meet_rr():
    fee=product_record('delta:BTCUSD',product(),NOW-1)
    snap={'status':'current','product':fee,'valid_until_us':NOW+MAX_AGE_US};spec={'tick_size':.1,'contract_value':.001}
    s=watch();s['plan'].update(entry_low=100,entry_high=101,stop=99,target=103)
    p={'allowance':.2,'minimum_rr':1.5};r=opportunity(s,snap,spec,p,NOW)
    assert r['status']=='possible' and r['entry_high']==100.4 and r['best_net_rr']>1.5
    s['plan']['target']=100.5;r=opportunity(s,snap,spec,p,NOW)
    assert r['status']=='infeasible' and r['entry_low'] is None
    for entry in [100+i/10 for i in range(11)]:
        assert (100.5-entry-.2)/(entry-99+.2)<1.5
    s['side']='short';s['plan'].update(stop=101,target=97)
    r=opportunity(s,snap,spec,p,NOW)
    assert r['status']=='blocked','A best entry on the stop has invalid geometry; do not invent a feasible trade'
    s['plan']['entry_high']=100.5;r=opportunity(s,snap,spec,p,NOW)
    assert r['status']=='possible' and r['entry_low']==100.0


def test_economic_filter_does_not_assume_fee_discounts_or_missing_costs():
    s=watch();fee=product_record(s['instrument'],product(),NOW-1);spec={'tick_size':.1,'contract_value':.001}
    snap={'status':'current','product':fee,'valid_until_us':NOW+MAX_AGE_US}
    assert opportunity(s,snap,spec,{'allowance':None,'minimum_rr':1.5},NOW)['status']=='pending'
    assert opportunity(s,snap,spec,{'allowance':0,'minimum_rr':1.5},NOW)['status']=='blocked'
    assert opportunity(s,{**snap,'status':'stale'},spec,{'allowance':2,'minimum_rr':1.5},NOW)['status']=='blocked'
