import copy
import json
from types import SimpleNamespace

import pytest

from gold_observatory.entry_variants import decide,features_at,policy_for,shadow_checks,sweep_depth
from gold_observatory.replay import simulate_replay
from test_replay_workspace import bars,config
from test_autonomous import bar,env,failed_reclaim,quote,MIN,MARKET
from gold_observatory.autonomous import CostProfile
from gold_observatory.entry_results_api import variants_summary
from gold_observatory.models import digest


OBS={'prior_atr14':10,'body_ratio':.7,'range_to_prior_atr':1,'sweep_depth_atr':.2}


@pytest.mark.parametrize('policy',['structural_quality','higher_frame_cost','sweep_reclaim'])
def test_policies_fail_closed_and_keep_version_on_missing_context(policy):
    assert decide(policy,'long','failed_break_reclaim',OBS,1,10,1)['allowed']
    missing=decide(policy,'long','failed_break_reclaim',{},1,10,1)
    assert not missing['allowed'] and missing['version'] and missing['parameters_hash']
    assert 'probability' not in missing
    with pytest.raises(ValueError):decide('unknown','long','failed_break_reclaim',OBS,1,10,1)


def test_structure_cost_and_origin_sweep_requirements():
    assert not decide('structural_quality','long','directional_pullback',OBS,1,10,1)['allowed']
    assert not decide('structural_quality','long','break_retest',OBS|{'range_to_prior_atr':3},1,10,1)['allowed']
    assert not decide('higher_frame_cost','long','break_retest',OBS,None,10,1)['allowed']
    assert not decide('higher_frame_cost','long','break_retest',OBS,-1,10,1)['allowed']
    assert not decide('higher_frame_cost','long','break_retest',OBS,1,10,3)['allowed']
    assert not decide('sweep_reclaim','long','failed_break_reclaim',OBS|{'sweep_depth_atr':.09},1,10,1)['allowed']
    assert sweep_depth({'atr':10,'lower':95,'upper':105,'structure':94},'long')==.1
    assert sweep_depth({'atr':10,'lower':95,'upper':105,'structure':106},'short')==.1
    assert sweep_depth({},'long') is None


def test_features_and_policy_do_not_use_future_candles():
    rows=bars();cutoff=rows[21]['end_us'];feature=features_at(rows,cutoff)
    changed=copy.deepcopy(rows);changed[-1].update(high=1000,low=1,close=500)
    assert features_at(changed,cutoff)==feature
    # Confirmation body is weak; the later bullish bar cannot improve it.
    trade={'signal_us':cutoff,'side':'long','family':'failed_break_reclaim','risk':10,
           'origin':{'atr':10,'lower':95,'upper':105,'structure':94}}
    assert policy_for('sweep_reclaim',rows,[],config())(trade)==policy_for('sweep_reclaim',changed,[],config())(trade)


def test_admission_sees_only_frozen_signal_and_open_fill_before_extrema():
    rows=bars();seen=[]
    def allow(trade):
        seen.append(copy.deepcopy(trade));return {'allowed':True,'policy':'baseline','reason':'test'}
    baseline=simulate_replay(rows,config());actual=simulate_replay(rows,config(),admission_policy=allow)
    assert actual==baseline and len(seen)==1
    frozen=seen[0]
    assert frozen['outcome']=='open' and frozen['held']==0 and frozen['net_r'] is None
    assert not any(k in frozen for k in ('high','low','close','exit','exit_us'))
    changed=copy.deepcopy(rows);changed[-1].update(high=110,low=90,close=105)
    seen.clear();simulate_replay(changed,config(),admission_policy=allow)
    assert seen==[frozen]


def test_rejected_entry_rearms_for_later_setups_without_fake_trade():
    rows=bars()+[bar(i).payload.model_dump() for i in range(23,43)]
    rows += [bar(43,o=95,h=97,l=94,c=96.5).payload.model_dump(),bar(44,o=96.5,h=98,l=96,c=97.2).payload.model_dump(),bar(45,o=97.5,h=99,l=97,c=98).payload.model_dump()]
    attempts=[]
    def reject_first(trade):
        attempts.append(trade['entry_us']);return {'allowed':len(attempts)>1,'policy':'fixture','reason':'Rejected by fixture'}
    result=simulate_replay(rows,config(),admission_policy=reject_first)
    assert len(attempts)>=2 and result['trades']
    assert all(t['entry_us']>attempts[0] for t in result['trades'])
    assert result['skipped'][0]['research_policy']=='fixture'


def test_shadow_uses_exact_confirmation_feature_and_received_cutoff():
    cutoff=10_000_000_000
    item={'instrument':MARKET,'timeframe':'1m','side':'long','family':'failed_break_reclaim',
          'confirmed_us':cutoff,'confirmation_feature_id':'frozen','atr':10,'lower':95,'upper':105,'structure':94}
    feature={'id':'frozen','event_us':cutoff-1,'available_us':cutoff,'observation':OBS,'quality':{'ready':True}}
    engine=SimpleNamespace(features={(MARKET,'1m'):[feature]},series={})
    original=shadow_checks(engine,item,10,1,cutoff+100)
    assert not original['execution_eligible'] and original['policies'][0]['allowed']
    engine.features[(MARKET,'1m')].append(feature|{'available_us':cutoff+1,'observation':OBS|{'body_ratio':.1}})
    assert shadow_checks(engine,item,10,1,cutoff+100)==original
    engine.features[(MARKET,'1m')]=[feature|{'available_us':cutoff+1}]
    assert not any(p['allowed'] for p in shadow_checks(engine,item,10,1,cutoff+100)['policies'])


def test_live_paper_admission_records_shadow_without_changing_plan_or_entry():
    context=env();item=failed_reclaim(context);plan=copy.deepcopy(item['plan'])
    context[3].configure(CostProfile(instrument=MARKET,allowance=.1,paper_enabled=True).model_dump())
    admitted=quote(context,97.2)
    assert admitted['stage']=='paper_active' and admitted['paper']['entry']==97.22 and admitted['plan']==plan
    shadow=admitted['context_checks']['entry_policy_shadow']
    assert len(shadow['policies'])==3 and not shadow['execution_eligible']
    assert all(p['version'] for p in shadow['policies'])
    context[1].close()


def test_variant_report_checksum_path_and_engine_lineage(tmp_path):
    artifacts=tmp_path/'artifacts';artifacts.mkdir()
    core=tmp_path/'gold_observatory';core.mkdir();(core/'entry_variants.py').write_text('version one',encoding='utf-8')
    body={'cohorts':[{'instrument':MARKET,'entry_records':[{'not':'published'}]}],'promotion_allowed':False,
          'specification':{'code_hashes':{'entry_variants.py':digest('version one')}}}
    checksum=digest(body)
    (artifacts/'study.json').write_text(json.dumps(body|{'checksum':checksum}),encoding='utf-8')
    pointer=artifacts/'entry-variants-latest.json'
    pointer.write_text(json.dumps({'report':'artifacts/study.json','checksum':checksum}),encoding='utf-8')
    result=variants_summary(tmp_path)
    assert result['status']=='available' and result['current_core_matches'] and 'entry_records' not in result['cohorts'][0]
    (core/'entry_variants.py').write_text('version two',encoding='utf-8')
    assert variants_summary(tmp_path)['current_core_matches'] is False
    pointer.write_text(json.dumps({'report':'outside.json','checksum':checksum}),encoding='utf-8')
    assert variants_summary(tmp_path)['status']=='unavailable'
    pointer.write_text(json.dumps({'report':'artifacts/study.json','checksum':'bad'}),encoding='utf-8')
    assert variants_summary(tmp_path)['status']=='unavailable'
