import copy

import pytest

from gold_observatory.directional_evidence import PROOF_RULES,evaluate


def fixture():
    start=1792575000000000
    plan={'model_id':'flow','plan_id':'plan','created_us':start-1,'start_us':start,'end_us':start+30*86400000000,'rules':copy.deepcopy(PROOF_RULES)}
    daily=[{'n':100,'selected':40,'selected_hits':30,'loss_gain_control':8.,'loss_gain_frozen':10.,'loss_gain_frequency':10.,
        'hit_gain_control':8,'hit_gain_frozen':9} for _ in range(30)]
    return plan,daily,{'possible':8640,'eligible':3000,'unknown':0},[{'probability_sum':900.,'hits':900}]


def test_early_streak_cannot_certify_and_fixed_window_can_fail():
    plan,daily,coverage,bins=fixture()
    r=evaluate(plan,daily,coverage,bins,plan['end_us']-1)
    assert not r['supported'] and r['reasons']==['registered_window_not_finished']
    r=evaluate(plan,daily[:2],coverage,bins,plan['end_us'])
    assert not r['supported'] and 'too_few_days' in r['reasons']


def test_family_adjusted_forward_gates_and_certificate_expiry():
    plan,daily,coverage,bins=fixture()
    r=evaluate(plan,daily,coverage,bins,plan['end_us'])
    assert r['supported'] and r['selected_accuracy']==.75 and not r['execution_eligible']
    assert all(v[0]>0 for v in r['family_adjusted_day_block_intervals'].values())
    assert not evaluate(plan,daily,coverage,bins,r['valid_until_us'])['supported']
    for d in daily:d['hit_gain_control']=-1
    r=evaluate(plan,daily,coverage,bins,plan['end_us'])
    assert not r['supported'] and 'hit_gain_control_not_established' in r['reasons']


def test_missing_capture_miscalibration_and_changed_rules_fail_closed():
    plan,daily,coverage,bins=fixture();coverage['unknown']=800
    r=evaluate(plan,daily,coverage,bins,plan['end_us'])
    assert not r['supported'] and 'too_many_unknown_targets' in r['reasons']
    coverage['unknown']=0;bins[0]['probability_sum']=1150
    assert 'selected_probabilities_not_calibrated' in evaluate(plan,daily,coverage,bins,plan['end_us'])['reasons']
    plan['rules']['minimum_targets']=10
    with pytest.raises(ValueError,match='rules'):evaluate(plan,daily,coverage,bins,plan['end_us'])


def test_clustered_wins_cannot_use_independent_call_bounds_for_reliability():
    plan,daily,coverage,bins=fixture()
    # Overall 60% with many calls, but twelve successful days and eight losing days.
    # An independent binomial bound would ignore this within-day dependence.
    daily=[{'n':100,'selected':100,'selected_hits':100 if i<12 else 0,
        'loss_gain_control':8.,'loss_gain_frozen':8.,'loss_gain_frequency':8.,
        'hit_gain_control':5,'hit_gain_frozen':5} for i in range(20)]
    coverage={'possible':8640,'eligible':2400,'unknown':0};bins=[{'probability_sum':1200.,'hits':1200}]
    r=evaluate(plan,daily,coverage,bins,plan['end_us'])
    assert r['selected_accuracy']==.6 and r['selected_accuracy_day_block_lower']<.55
    assert not r['supported'] and 'selected_day_block_accuracy_not_established' in r['reasons']
