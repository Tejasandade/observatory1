from copy import deepcopy
import pytest

from gold_observatory import session_net_engine as s


def bars():
    return [dict(start_us=(i+1)*s.HOUR,end_us=(i+2)*s.HOUR,
                 open=100.,high=100.3,low=99.7,close=100.,volume=100.) for i in range(160)]


def cost():
    return dict(market='delta:PAXGUSD',tick=.01,spread=.02,slippage=.01,costs=.1,fee_per_side=.0001)


def test_action_delays_one_whole_hour_and_charges_every_cost():
    b=bars();c=[{'atr':1.} for _ in b];p,why=s.simulate_action(b,c,70,1,cost(),s.SCENARIOS['base'])
    assert not why and p['entry_us']-p['signal_us']==s.HOUR
    assert p['status']=='time_exit' and p['fees']>0 and p['carry']>0
    assert p['net_r']==pytest.approx((p['exit']-p['entry']-p['fees']-p['carry'])/p['denominator'])
    assert p['net_r']<0


def test_stop_gap_and_stress_are_adverse_for_both_sides():
    for side in (1,-1):
        b=bars();c=[{'atr':1.} for _ in b]
        i=70;j=i+1+s.SCENARIOS['stress']['lag_hours'];k=j+1
        b[k].update(open=95 if side>0 else 105,low=94 if side>0 else 104,high=96 if side>0 else 106,close=95 if side>0 else 105)
        p,_=s.simulate_action(b,c,i,side,cost(),s.SCENARIOS['stress'])
        assert p['status']=='stop_gap'
        assert p['exit']<=94 if side>0 else p['exit']>=106
        assert p['net_r']<-1


def test_fit_boundaries_purge_future_outcomes():
    rows=[{'event_us':10,'trade':{'exit_us':19,'net_r':1}},
          {'event_us':11,'trade':{'exit_us':20,'net_r':1}},
          {'event_us':12,'trade':{'exit_us':18,'net_r':None}}]
    assert s.fit_rows(rows,0,20)==[rows[0]]


def test_selection_does_not_swap_a_rejected_side_using_future_outcomes():
    t=100*s.HOUR
    row={'market':'delta:PAXGUSD','event_us':t,'side':1,'trade':None}
    opposite={**row,'side':-1,'trade':{'entry_us':t+s.HOUR,'exit_us':t+4*s.HOUR,'net_r':10}}
    chosen,skips=s.select([row,opposite],[.9,.8],[.8,.8],0,200*s.HOUR,s.SCENARIOS['base'])
    assert not chosen and skips['selected_fill_rejected']==1


def test_side_selection_is_independent_of_future_payoff_and_positions_do_not_overlap():
    t=100*s.HOUR
    def record(delta,side,pnl):
        return {'market':'delta:PAXGUSD','event_us':t+delta*s.HOUR,'side':side,
                'trade':{'entry_us':t+(delta+1)*s.HOUR,'exit_us':t+(delta+20)*s.HOUR,'net_r':pnl,'side':side}}
    rows=[record(0,1,-1),record(0,-1,5),record(6,1,5)]
    a,skip=s.select(rows,[.7,.6,.9],[.8,.8,.9],0,200*s.HOUR,s.SCENARIOS['base'])
    assert len(a)==1 and a[0]['side']==1 and skip['overlap_skipped']==1
    changed=deepcopy(rows);changed[0]['trade']['net_r']=10;changed[1]['trade']['net_r']=-10
    b,_=s.select(changed,[.7,.6,.9],[.8,.8,.9],0,200*s.HOUR,s.SCENARIOS['base'])
    assert b[0]['side']==a[0]['side']


def test_missing_path_stays_unknown_and_cost_infeasibility_is_not_a_win():
    b=bars();c=[{'atr':1.} for _ in b];b[75]['start_us']+=s.HOUR
    p,_=s.simulate_action(b,c,70,1,cost(),s.SCENARIOS['base'])
    assert p['status']=='unknown_path' and p['net_r'] is None
    bad={**cost(),'costs':10};p,why=s.simulate_action(b,c,70,1,bad,s.SCENARIOS['base'])
    assert p is None and why=='cost_to_risk'


def test_future_bars_cannot_change_preceding_decision_features():
    b=bars();references=type('References',(),{'vector':lambda self,*a:[0.]*len(s.tq.ECONOMIC_NAMES)})()
    original,_=s.build(b,'delta:PAXGUSD',references,cost(),s.SCENARIOS['base'])
    altered=deepcopy(b)
    for row in altered[120:]:
        for field in ('open','high','low','close'):row[field]*=2
    changed,_=s.build(altered,'delta:PAXGUSD',references,cost(),s.SCENARIOS['base'])
    cutoff=b[120]['start_us']
    assert [(r['event_us'],r['side'],r['features']) for r in original if r['event_us']<=cutoff]==[(r['event_us'],r['side'],r['features']) for r in changed if r['event_us']<=cutoff]


def test_expectancy_policy_keeps_actual_probability_without_requiring_majority_wins():
    from gold_observatory.session_expectancy_policy import select
    t=100*s.HOUR;row={'market':'delta:PAXGUSD','event_us':t,'side':1,
        'trade':{'entry_us':t+s.HOUR,'exit_us':t+20*s.HOUR,'net_r':-1}}
    result,_=select([row],[.2],[.4],0,200*s.HOUR,s.SCENARIOS['base'])
    assert len(result)==1 and result[0]['probability_positive_net']==.4
    assert not result[0]['probability_is_candle_direction']
    assert select([row],[.14],[.99],0,200*s.HOUR,s.SCENARIOS['base'])[0]==[]
