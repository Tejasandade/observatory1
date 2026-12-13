import copy
import math

import pytest

from gold_observatory.forecast_paths import level_outcomes, representatives
from gold_observatory.research_features import features, portable_predict, calibrated
from test_forecast import bars


def test_portable_features_use_closed_contiguous_context_and_preserve_missing_volume():
    rows = bars(100)
    a = features(rows[:60], .1)
    changed = copy.deepcopy(rows)
    for r in changed[60:]:
        r['close'] += 500
    assert features(changed[:60], .1) == a
    assert len(a['values']) == 16
    assert features(rows[:20], .1) is None
    assert features(rows[:30]+rows[31:61], .1) is None
    rows[50]['volume'] = None
    assert features(rows[:60], .1)['values'][11] == 1


def test_level_path_order_keeps_ambiguity_and_excludes_elapsed_forming_bar():
    path = [{'open':100,'high':120,'low':80,'close':100},
            {'open':100,'high':106,'low':94,'close':102},
            {'open':102,'high':110,'low':101,'close':108}]
    out = level_outcomes([path], [1], 100, 105, 95, 2, 3)
    assert out['reach_share'] == 1 and out['outcomes']['ambiguous'] == 1
    assert level_outcomes([path], [1], 100, 119, None, 2, 3)['reach_share'] == 0
    assert level_outcomes([path], [1], 100, 105, 101)['status'] == 'unavailable'
    assert not out['calibrated'] and not out['execution_eligible']
    reps = representatives([path], [1], 100, .1, 1000, 60)
    assert reps[0]['points'][1]['open'] == path[1]['open']
    assert reps[0]['points'][-1]['close'] == path[-1]['close']
    assert sum(p['share'] for p in reps) == 1


def test_study_tree_and_logistic_export_matches_native_predictions():
    import numpy as np
    from gold_observatory.forecast_study import classifier, export_model, probabilities, partition
    from threadpoolctl import threadpool_limits
    rng = np.random.default_rng(17);x = rng.normal(size=(500,16));y = np.where(x[:,0]>.3,2,np.where(x[:,0]<-.3,0,1))
    with threadpool_limits(limits=1):
        for kind in ('logistic','trees','ensemble'):
            model = classifier(kind,x,y);exported = export_model(model)
            actual = np.asarray([portable_predict(exported,row) for row in x[:20]])
            assert np.allclose(actual,probabilities(model,x[:20]),atol=1e-8)
    data = {'x':x,'origins':np.arange(500)*10,'label_ends':np.arange(500)*10+15}
    train, cal = partition(data,.65,.8)
    _, test = partition(data,.8,1)
    assert data['label_ends'][train].max() < data['origins'][cal].min()
    assert data['label_ends'][cal].max() < data['origins'][test].min()
    assert sum(calibrated([.2,.3,.5],2)) == pytest.approx(1)


def test_small_full_study_never_promotes_and_path_library_stays_before_calibration():
    import numpy as np
    from gold_observatory.forecast_study import evaluate
    from threadpoolctl import threadpool_limits
    source = bars(1000)
    # Rescale timestamps to native 15m; only synthetic QA data is used here.
    start = source[0]['start_us']
    for i,r in enumerate(source):
        r.update(start_us=start+i*900_000_000,end_us=start+(i+1)*900_000_000,received_us=start+(i+1)*900_000_000,timeframe='15m')
    dtype = [(k,'i8' if k.endswith('_us') else 'f8') for k in ('start_us','end_us','open','high','low','close','volume','received_us')]
    rows = np.asarray([tuple(r[k] for k,_ in dtype) for r in source],dtype=dtype)
    with threadpool_limits(limits=1):
        result = evaluate(rows,'15m',.1,progress=lambda *a,**kw:None,minimum_origins=200)
    assert result['promotion_status'] == 'shadow_only' and not result['execution_eligible']
    assert all(not h['research_gate_passed'] for h in result['heads'].values())
    assert max(p['origin_end_us'] for p in result['path_library']) < result['partitions']['trained_through_us']
    assert result['partitions']['trained_through_us'] < result['partitions']['calibrated_through_us'] < result['partitions']['test_start_us']
def test_study_identity_includes_verified_tick():
    from gold_observatory.forecast_study import study_config
    assert study_config(.01) != study_config(.1)
    assert study_config(.01)['verified_tick_size'] == .01


def test_later_comparison_never_trains_and_rejects_development_overlap():
    import numpy as np
    from test_research_models import bundle_for, rows15
    from gold_observatory.forecast_comparison import compare
    rows=rows15();model=bundle_for(rows)
    model['partitions']['test_end_us']=rows[0]['start_us']-1
    dtype=[(k,'i8' if k.endswith('_us') else 'f8') for k in ('start_us','end_us','open','high','low','close','volume','received_us')]
    data=np.asarray([tuple(r[k] for k,_ in dtype) for r in rows],dtype=dtype)
    result=compare(model,model,data,'15m',[2,4])
    assert all(not h['candidate_improves_both_baselines'] for h in result['heads'].values())
    assert result['heads']['candle_2']['challenger_minus_champion_brier_improvement95']==[0.,0.]
    model['partitions']['test_end_us']=rows[0]['end_us']
    with pytest.raises(ValueError,match='overlaps'):
        compare(model,model,data,'15m',[2,4])


