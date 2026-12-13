import copy
import json

import numpy as np
import pytest

from gold_observatory.historical_direction import (
    CONFIG, DAY, NAMES, dataset, evidence, folds, load_fold, metrics,
    predict_fold, register, save_fold, split,
)
from gold_observatory.minute_features import MINUTE, PARENT
from tests.test_advanced_minute import array
from tests.test_minute_forecast import minutes


def test_next_unopened_target_and_prefix_do_not_read_future_prices():
    rows = array(minutes(800)); first = dataset(rows, .01)
    origin = int(first['origins'][0]); i = int(np.flatnonzero(rows['start_us']==origin)[0])
    changed = rows.copy()
    changed['close'][i+9] = changed['open'][i+5]+5
    changed['high'][i+9] = max(changed['high'][i+9], changed['close'][i+9])
    second = dataset(changed, .01)
    assert np.array_equal(first['x'][0], second['x'][0])
    assert second['targets'][0]==2
    assert first['label_ends'][0]==origin+2*PARENT
    assert (np.diff(first['origins'])>=PARENT).all()
    gapped = dataset(np.delete(rows, 400), .01)
    assert len(gapped['x'])<len(first['x']) and gapped['rejected_origins']>0
    invalid = rows.copy(); invalid['end_us'][400] += 1
    assert dataset(invalid, .01)['rejected_origins']>0


def fake_data(days=12):
    origins = np.arange(days*288, dtype='int64')*PARENT
    rng = np.random.default_rng(23)
    return {'origins': origins, 'label_ends': origins+2*PARENT,
        'x': rng.normal(size=(len(origins), 65)),
        'keys': (9+rng.integers(0, 3, len(origins))).astype('int8'),
        'targets': rng.integers(0, 3, len(origins)), 'rejected_origins': 0}


def small_config():
    return {**CONFIG, 'test_start': '1970-01-06T00:00:00Z', 'test_end': '1970-01-10T00:00:00Z',
        'training_days': 4, 'selection_days': 1, 'calibration_days': 1, 'test_days': 2,
        'minimum_fit': 50, 'minimum_selection': 50, 'minimum_calibration': 50, 'minimum_test': 50,
        'bootstrap_repetitions': 200}


def test_calendar_folds_purge_label_ends_and_never_overlap_test_targets():
    data = fake_data(); windows = folds(small_config()); seen = []
    for w in windows:
        parts = split(data, w)
        for before, after in (('inner_fit', 'selection'), ('fit', 'calibration'), ('calibration', 'test')):
            assert data['label_ends'][parts[before]].max()<data['origins'][parts[after]].min()
        seen.extend(data['origins'][parts['test']])
    assert len(seen)==len(set(seen))
    assert np.diff(seen).min()>=PARENT
    assert windows[1]['fit_start']>windows[0]['fit_start']


def test_test_labels_cannot_change_model_selection_or_forecasts():
    data = fake_data(); config = small_config(); window = folds(config)[0]
    def trainer(x, y, keys):
        p = ((np.bincount(y, minlength=3)+1)/(len(y)+3)).tolist()
        return {name: {'kind': 'prior', 'probabilities': p} for name in NAMES}
    first, report = predict_fold(data, window, config, trainer)
    changed = copy.deepcopy(data); ids = split(data, window)['test']
    changed['targets'][ids] = (changed['targets'][ids]+1)%3
    second, updated = predict_fold(changed, window, config, trainer)
    assert report==updated
    for name in (*NAMES, 'selected_policy'):
        assert np.array_equal(first[name], second[name])
    assert not np.array_equal(first['targets'], second['targets'])
    assert report['first_input_cutoff_us']<report['first_target_start_us']


def test_resume_checks_prediction_hashes_and_study_identity(tmp_path):
    config = small_config(); data = fake_data(); window = folds(config)[0]
    values = {'origins': data['origins'][:5], 'targets': data['targets'][:5]}
    meta = {'status': 'scored', 'window': window}
    save_fold(tmp_path, 1, values, meta, 'test-study')
    loaded, _ = load_fold(tmp_path, 1, window, 'test-study')
    assert np.array_equal(loaded['targets'], values['targets'])
    with pytest.raises(ValueError, match='identity'):
        load_fold(tmp_path, 1, window, 'another-study')
    (tmp_path/'fold-01.npz').write_bytes(b'changed')
    with pytest.raises(ValueError, match='predictions changed'):
        load_fold(tmp_path, 1, window, 'test-study')


def test_registration_cannot_rewrite_a_frozen_plan(tmp_path):
    identifier, directory = register(tmp_path, [{'source': 'fixture'}], .01)
    original = (directory/'plan.json').read_bytes()
    assert register(tmp_path, [{'source': 'fixture'}], .01)==(identifier, directory)
    assert (directory/'plan.json').read_bytes()==original
    plan = json.loads(original); plan['verified_tick'] = .1
    (directory/'plan.json').write_text(json.dumps(plan))
    with pytest.raises(ValueError, match='plan changed'):
        register(tmp_path, [{'source': 'fixture'}], .01)


def test_confidence_boundaries_are_not_lost_from_calibration_bins():
    p = np.asarray([[.6, .1, .3], [.8, .1, .1], [.9, .05, .05], [1., 0., 0.]])
    y = np.asarray([0, 0, 0, 0]); s = np.arange(4, dtype='int64')*PARENT
    score = metrics(p, y, s, .6)
    assert score['selected_calls']==4
    assert score['selected_ece']==pytest.approx(.175)


def test_clustered_early_wins_do_not_establish_historical_reliability():
    days = np.arange(60, dtype='int64'); origins = np.repeat(days*DAY, 20)+np.tile(np.arange(20)*PARENT, 60)
    y = np.full(len(origins), 2); p = np.tile([.4, .1, .5], (len(y), 1))
    p[:140] = [.05, 0., .95]  # One successful week is not 140 independent market days.
    baseline = np.tile([.4, .1, .5], (len(y), 1))
    result = evidence({'origins': origins, 'targets': y, 'selected_policy': p,
        'training_frequency': baseline, 'prefix_frequency': baseline})
    assert result['selected_accuracy']==1.
    assert result['selected_accuracy_lower']==0.
    assert not result['historical_criteria_passed'] and not result['live_reliability_established']
    assert not result['execution_eligible']


def test_native_small_fold_produces_valid_probabilities_without_publication():
    from threadpoolctl import threadpool_limits
    data = fake_data(); config = small_config()
    with threadpool_limits(limits=1):
        values, report = predict_fold(data, folds(config)[0], config)
    assert report['selected'] in NAMES
    for name in (*NAMES, 'selected_policy'):
        assert np.isfinite(values[name]).all()
        assert np.allclose(values[name].sum(axis=1), 1)
