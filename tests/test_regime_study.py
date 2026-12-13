import copy
import gzip
import hashlib
import json

import numpy as np
import pytest

from gold_observatory.historical_direction import DAY, folds
from gold_observatory.minute_features import MINUTE, PARENT
from gold_observatory.regime_features import HEADS, bracket_returns, dataset, evaluation_mask, regime_ids
from gold_observatory.regime_study import (
    CONFIG, NAMES, calibrated_predictions, family_predict, fit_family,
    later, partitions, portable_family, score, train_head,
)
from tests.test_advanced_minute import array
from tests.test_minute_forecast import minutes


def config():
    return {**CONFIG, 'minimum_fit': 50, 'minimum_selection': 20, 'minimum_calibration': 20,
        'test_start': '1970-01-06T00:00:00Z', 'test_end': '1970-01-10T00:00:00Z',
        'training_days': 4, 'selection_days': 1, 'calibration_days': 1, 'test_days': 2,
        'expert_minimum_rows': 50, 'bootstrap_repetitions': 200}


def fake_data(days=12):
    rng = np.random.default_rng(23); n = days*288
    x = rng.normal(size=(n, 67)); x[:, 65] = rng.uniform(0, 1, n); x[:, 66] = rng.uniform(.2, 4, n)
    return {'x': x, 'origins': np.arange(n, dtype='int64')*PARENT,
        'targets': {name: rng.integers(0, 3, n) for name in HEADS},
        'scenario_returns': {name: np.zeros((n, 4)) for name in HEADS}, 'rejected_origins': 0}


def prior_trainer(x, y, config):
    p = ((np.bincount(y, minlength=3)+1)/(len(y)+3)).tolist()
    return {'global_model': {'kind': 'prior', 'probabilities': p}, 'volatility_cut': float(np.median(x[:, 66])),
        'trend_cut': .35, 'experts': {}, 'expert_weights': {}, 'prior': p,
        'regime_frequency': [p]*4, 'fit_regime_counts': {}}


def test_all_target_labels_use_only_known_prefix_features():
    rows = array(minutes(900)); a = dataset(rows, .01)
    i = int(np.flatnonzero(rows['start_us']==a['origins'][0])[0]); changed = rows.copy()
    for at in (i+9, i+18, i+33):
        changed['close'][at] += 20; changed['high'][at] = max(changed['high'][at], changed['close'][at])
    b = dataset(changed, .01)
    assert np.array_equal(a['x'][0], b['x'][0])
    assert all(b['targets'][head][0]==2 for head in HEADS)
    assert a['x'].shape[1]==67 and np.isfinite(a['x']).all()
    gapped = dataset(np.delete(rows, 500), .01)
    assert len(gapped['x'])<len(a['x']) and gapped['rejected_origins']>0


def test_regime_cut_is_fitted_before_test_values_and_portable_parity():
    from threadpoolctl import threadpool_limits
    data = fake_data(3); x = data['x']; y = data['targets']['next_colour']
    with threadpool_limits(limits=1):
        family = fit_family(x, y, config()); numeric = portable_family(family)
        expected = family_predict(family, x[:50]); actual = family_predict(numeric, x[:50])
    assert family['volatility_cut']==np.median(x[:, 66])
    for name in NAMES:
        assert np.allclose(expected[name], actual[name], atol=1e-8)
        assert np.allclose(actual[name].sum(axis=1), 1)
    assert all(0<=w<=.75 for w in family['expert_weights'].values())


@pytest.mark.parametrize('head', list(HEADS))
def test_purged_head_boundaries_and_nonoverlapping_evaluation(head):
    data = fake_data(); previous = None
    for window in folds(config()):
        parts, ends = partitions(data, window, head)
        for a,b in (('inner_fit', 'selection'), ('fit', 'calibration'), ('calibration', 'test')):
            assert ends[parts[a]].max()<data['origins'][parts[b]].min()
        test = data['origins'][parts['test']]
        assert (np.diff(test)>=HEADS[head]['span_minutes']*MINUTE).all()
        if previous is not None: assert test[0]-previous>=HEADS[head]['span_minutes']*MINUTE
        previous = test[-1]


def test_future_outcomes_cannot_change_selection_or_calibration():
    data = fake_data(); window = folds(config())[0]
    family, meta, ids = train_head(data, window, 'move_30m', config(), prior_trainer)
    a = calibrated_predictions(family, meta['temperatures'], meta['selected'], data['x'][ids])
    changed = copy.deepcopy(data); changed['targets']['move_30m'][ids] = (changed['targets']['move_30m'][ids]+1)%3
    other, updated, _ = train_head(changed, window, 'move_30m', config(), prior_trainer)
    b = calibrated_predictions(other, updated['temperatures'], updated['selected'], changed['x'][ids])
    assert meta==updated
    assert all(np.array_equal(a[k], b[k]) for k in (*NAMES, 'selected_policy'))


def test_intraminute_double_touch_stays_ambiguous_and_stop_gap_is_worse():
    o = np.asarray([[100., 100.], [100., 97.]])
    hi = np.asarray([[102., 101.], [100.2, 98.]])
    lo = np.asarray([[98., 99.], [99.8, 96.]])
    c = np.asarray([[100., 100.], [100., 97.]])
    result = bracket_returns(o, hi, lo, c, np.ones(2))
    assert result[0, 0]==-100 and result[0, 1]==150
    assert result[1, 0]==result[1, 1]==-300  # Stop 99 cannot fill at 99 after an open at 97.


def test_scenario_costs_are_explicit_and_never_a_profit_certificate():
    n = 60*20; origins = np.repeat(np.arange(60, dtype='int64')*DAY, 20)+np.tile(np.arange(20)*PARENT, 60)
    p = np.tile([.05, .05, .9], (n, 1)); y = np.full(n, 2); returns = np.tile([-2., 3., -3., 2.], (n, 1))
    values = {'origins': origins, 'targets': y, 'selected_policy': p, 'regimes': np.zeros(n, dtype=int),
        'returns': returns, **{k:p for k in NAMES}}
    result = score(values, 'next_colour', config())
    scenario = result['cost_scenarios']
    assert scenario['ambiguous_minutes']==n
    assert scenario['costs_bps']['5.0']['mean_lower_bps']==-7.
    assert scenario['costs_bps']['5.0']['mean_upper_bps']==-2.
    assert not scenario['profitability_established']
    assert not result['live_reliability_established']
    assert not result['primary']['historical_criteria_passed']  # Identical baseline is not outperformed.


def test_later_replay_refuses_changed_candidate_before_loading_any_data(tmp_path):
    (tmp_path/'candidate.json.gz').write_bytes(b'changed')
    (tmp_path/'candidate-manifest.json').write_text(json.dumps({'file':'candidate.json.gz','sha256':'wrong'}))
    with pytest.raises(ValueError, match='candidate changed'):
        later(tmp_path, [], tmp_path/'output.json')


def test_regime_sampling_rotates_without_overlaps_at_midnight():
    origins = np.arange(4*288, dtype='int64')*PARENT
    for span in (5, 15, 30):
        mask = evaluation_mask(origins, span); chosen = origins[mask]
        assert (np.diff(chosen)>=span*MINUTE).all()
        if span>5: assert len(set((chosen//PARENT % (span//5)).tolist()))>1


def test_frozen_later_replay_uses_no_refit_and_can_assess_the_reserved_window(tmp_path, monkeypatch):
    import gold_observatory.regime_study as module
    data = fake_data(20)
    data['x'][:, 65] = .6; data['x'][:, 66] = 2.
    for head in HEADS: data['targets'][head][:] = 2
    family = {'portable': True, 'global_model': {'kind':'prior','probabilities':[.48,.05,.47]},
        'prior':[.5,.1,.4], 'regime_frequency':[[.5,.1,.4]]*4, 'volatility_cut':1.,'trend_cut':.35,
        'experts':{'3':{'kind':'prior','probabilities':[0.,0.,1.]}},'expert_weights':{'3':.75}}
    cfg = {**CONFIG, 'bootstrap_repetitions':200}
    window = {'start_us':5*DAY,'end_us':19*DAY,'basis':'Synthetic later-candle replay'}
    plan = {'study_id':'fixture','config':cfg,'verified_tick':.01,'later_window':window,'code_fingerprints':module.fingerprints()}
    (tmp_path/'plan.json').write_text(json.dumps(plan))
    candidate = {'study_id':'fixture','frozen_us':4*DAY,'heads':{head:{'family':family,'metadata':{
        'selected':'regime_shrinkage','temperatures':{k:.7 for k in NAMES}}} for head in HEADS}}
    raw = gzip.compress(json.dumps(candidate).encode()); (tmp_path/'candidate.json.gz').write_bytes(raw)
    manifest = {'file':'candidate.json.gz','sha256':hashlib.sha256(raw).hexdigest(),
        'plan_sha256':hashlib.sha256((tmp_path/'plan.json').read_bytes()).hexdigest()}
    (tmp_path/'candidate-manifest.json').write_text(json.dumps(manifest))
    fake_rows = np.asarray([(19*DAY,)], dtype=[('end_us','i8')])
    monkeypatch.setattr(module,'read_sources',lambda paths:(fake_rows,[]))
    monkeypatch.setattr(module,'dataset',lambda rows,tick:data)
    def forbid_training(*args,**kwargs): raise AssertionError('Later replay must never refit')
    monkeypatch.setattr(module,'fit_family',forbid_training)
    report = later(tmp_path,[],tmp_path/'complete.json',progress=lambda *a,**k:None)
    for head in HEADS:
        p = report['heads'][head]['primary']
        assert p['historical_criteria_passed'] and p['status']=='exploratory_historical_support'
        assert not p['live_reliability_established']
    assert report['refitted'] is False and report['published'] is False
    with pytest.raises(ValueError,match='cannot be overwritten'):
        later(tmp_path,[],tmp_path/'complete.json')
    # A partial download cannot turn a favourable early streak into a final result.
    fake_rows['end_us'][0] = 10*DAY
    report = later(tmp_path,[],tmp_path/'partial.json',progress=lambda *a,**k:None)
    assert all(v['primary']['status']=='collecting_later_candles' for v in report['heads'].values())
