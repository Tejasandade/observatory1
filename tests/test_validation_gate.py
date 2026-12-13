from copy import deepcopy

import pytest

from gold_observatory.validation_gate import register,load,evaluate,supersede

NOW=1_800_000_000_000_000
HASHES={'candidate':'fixed'}


def record(i,**updates):
    return dict(id=str(i),instrument='delta:BTCUSD',timeframe='5m',family='break_retest',cost_profile_id='cost1',
                entry_us=NOW+1+(i%20)*86400_000_000,admission_seq=101+i,outcome='target_reached',net_r=1.,
                cost_r=.1,admission_available=True,admission_evidence_id='ev',research_code_hashes=HASHES,**updates)


def test_registration_is_immutable_and_detects_corruption(tmp_path):
    path=tmp_path/'plan.json';p=register(path,100,NOW,hashes=HASHES,cost_profiles={'delta:BTCUSD':'cost1'})
    assert load(path)==p
    with pytest.raises(FileExistsError):register(path,100,NOW,hashes=HASHES,cost_profiles={'delta:BTCUSD':'cost1'})
    path.write_text(path.read_text().replace('"cutoff_seq": 100','"cutoff_seq": 99'))
    with pytest.raises(ValueError):load(path)


def test_explicit_amendment_retains_the_original_and_moves_boundary_only_forward(tmp_path):
    path=tmp_path/'plan.json';old=register(path,100,NOW,hashes=HASHES)
    before=path.read_bytes()
    with pytest.raises(ValueError):supersede(path,99,'Fix decision provenance',NOW+1,hashes=HASHES)
    assert path.read_bytes()==before
    new=supersede(path,120,'Fix decision provenance; not based on outcome selection',NOW+1,hashes={'candidate':'next'})
    assert load(path)==new and new['supersedes']['checksum']==old['checksum']
    archived=path.parent/new['supersedes']['archive']
    assert archived.read_bytes()==before and load(archived)==old
    assert new['cutoff_seq']==120 and new['registered_us']>old['registered_us']


def test_old_seen_rows_cannot_be_used_as_new_validation(tmp_path):
    p=register(tmp_path/'p.json',100,NOW,hashes=HASHES,cost_profiles={'delta:BTCUSD':'cost1'})
    rows=[{**record(i),'admission_seq':99} for i in range(220)]
    rows += [{**record(i),'entry_us':NOW-1} for i in range(220)]
    assert evaluate(p,{'records':rows},NOW+31*86400_000_000,hashes=HASHES)['cohorts']==[]


def test_fixed_cohort_requires_closed_window_days_coverage_cost_stress_and_code(tmp_path):
    p=register(tmp_path/'p.json',100,NOW,hashes=HASHES,cost_profiles={'delta:BTCUSD':'cost1'});rows=[record(i) for i in range(220)]
    closed=NOW+31*86400_000_000
    result=evaluate(p,{'records':rows},closed,hashes=HASHES)
    assert result['cohorts'][0]['status']=='research_gate_passed'
    assert result['promotion_allowed'] is False and result['execution_enabled'] is False
    assert evaluate(p,{'records':rows},NOW+1,hashes=HASHES)['cohorts'][0]['status']=='not_established'
    assert evaluate(p,{'records':rows},closed,hashes={'candidate':'changed'})['cohorts'][0]['status']=='not_established'
    bad=deepcopy(rows)
    for r in bad[:20]:r.update(outcome='suspended',net_r=None)
    assert any('coverage' in s for s in evaluate(p,{'records':bad},closed,hashes=HASHES)['cohorts'][0]['reasons'])
    bad=deepcopy(rows)
    for r in bad:r['research_code_hashes']={'candidate':'different at admission'}
    assert evaluate(p,{'records':bad},closed,hashes=HASHES)['cohorts'][0]['resolved']==0
    bad=deepcopy(rows)
    for r in bad:r['net_r']=.05
    assert any('cost stress' in s for s in evaluate(p,{'records':bad},closed,hashes=HASHES)['cohorts'][0]['reasons'])
    bad=deepcopy(rows)
    for r in bad:r['entry_us']=NOW+1
    assert evaluate(p,{'records':bad},closed,hashes=HASHES)['cohorts'][0]['daily_mean_interval_95'] is None


def test_cohorts_are_not_pooled_to_manufacture_sample_size(tmp_path):
    p=register(tmp_path/'p.json',100,NOW,hashes=HASHES,cost_profiles={'delta:BTCUSD':'cost1'})
    rows=[record(i) for i in range(220)]
    for i,r in enumerate(rows):r['cost_profile_id']='cost'+str(i//110)
    cohorts=evaluate(p,{'records':rows},NOW+31*86400_000_000,hashes=HASHES)['cohorts']
    assert len(cohorts)==2 and all(c['resolved']==110 and c['status']=='not_established' for c in cohorts)
