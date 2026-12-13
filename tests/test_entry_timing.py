import copy
import pytest

from gold_observatory.replay import simulate_replay
from test_replay_workspace import bars,config
from test_autonomous import bar


def test_earlier_reclaim_uses_completed_close_next_open_and_original_exits():
    rows=bars();standard=simulate_replay(rows,config());early=simulate_replay(rows,config(),confirmation_mode='structure_close')
    assert len(early['trades'])==1
    trade=early['trades'][0];baseline=standard['trades'][0]
    assert trade['signal_us']==rows[20]['end_us'] and trade['entry_us']==rows[21]['start_us']
    assert trade['entry']==rows[21]['open']
    assert trade['plan']['stop']==baseline['plan']['stop'] and trade['plan']['target']==baseline['plan']['target']
    assert trade['plan']['entry_high']-trade['plan']['entry_low']==pytest.approx(baseline['plan']['entry_high']-baseline['plan']['entry_low'])
    prefix=simulate_replay(rows[:21],config(),confirmation_mode='structure_close')
    assert prefix['timeline']==early['timeline'][:21] and not prefix['trades']


def test_reclaim_research_keeps_cost_and_geometry_checks_and_no_future_input():
    rows=bars();costly=simulate_replay(rows,config(costs=100),confirmation_mode='structure_close')
    assert not costly['trades'] and costly['skipped']
    seen=[]
    def policy(t):seen.append((t['entry'],copy.deepcopy(t['plan'])));return {'allowed':True}
    simulate_replay(rows[:22],config(),confirmation_mode='structure_close',admission_policy=policy);before=seen[:]
    altered=copy.deepcopy(rows[:22]);altered[-1].update(high=1000,low=1,close=500)
    seen.clear();simulate_replay(altered,config(),confirmation_mode='structure_close',admission_policy=policy)
    assert seen==before
    with pytest.raises(ValueError):simulate_replay(rows,config(),confirmation_mode='unknown')


def test_held_retest_can_qualify_at_its_own_close_in_isolated_research():
    rows=[bar(i).payload.model_dump() for i in range(20)]
    rows += [bar(20,o=104,h=107,l=103,c=106).payload.model_dump(),bar(21,o=105,h=107,l=104.8,c=106.5).payload.model_dump(),bar(22,o=106.5,h=109,l=106,c=107.2).payload.model_dump(),bar(23,o=107.2,h=109,l=107,c=108).payload.model_dump()]
    early=simulate_replay(rows,config(),confirmation_mode='structure_close')
    baseline=simulate_replay(rows,config())
    assert early['trades'][0]['signal_us']==rows[21]['end_us']
    assert early['trades'][0]['entry_us']==rows[22]['start_us']
    assert baseline['trades'][0]['entry_us']==rows[23]['start_us']
    assert early['trades'][0]['plan']['target']==baseline['trades'][0]['plan']['target']


def test_timing_report_requires_valid_checksum_and_stays_research_only(tmp_path):
    import json
    from gold_observatory.entry_results_api import timing_summary
    from gold_observatory.models import digest
    artifacts=tmp_path/'artifacts';artifacts.mkdir()
    report={'cohorts':[],'promotion_allowed':False};checksum=digest(report)
    (artifacts/'study.json').write_text(json.dumps(report|{'checksum':checksum}),encoding='utf-8')
    pointer=artifacts/'entry-timing-latest.json';pointer.write_text(json.dumps({'report':'artifacts/study.json','checksum':checksum}),encoding='utf-8')
    assert timing_summary(tmp_path)['status']=='available' and not timing_summary(tmp_path)['promotion_allowed']
    pointer.write_text(json.dumps({'report':'artifacts/study.json','checksum':'wrong'}),encoding='utf-8')
    assert timing_summary(tmp_path)['status']=='unavailable'
