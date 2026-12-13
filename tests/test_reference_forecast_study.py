import numpy as np
import pytest
from gold_observatory import reference_forecast_study as ref
from gold_observatory import sequence_forecast_study as base


def minutes(n=600):
    names = ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume')
    rows = np.zeros(n, dtype=[(n, 'i8' if n.endswith('_us') else 'f8') for n in names])
    rows['start_us'] = base.iso_us('2026-08-01T00:00:00Z')+np.arange(n, dtype='int64')*base.MINUTE
    rows['end_us'] = rows['start_us']+base.MINUTE
    rows['open'] = 4000+np.arange(n)*.01
    rows['close'] = rows['open']+.05*np.cos(np.arange(n)/4)
    rows['high'] = np.maximum(rows['open'], rows['close'])+.1
    rows['low'] = np.minimum(rows['open'], rows['close'])-.1
    rows['volume'] = 100
    return rows


def feeds(rows):
    result = {n: rows.copy() for n in ('index', 'mark', 'oi', 'funding')}
    for k in ('open', 'high', 'low', 'close'):
        result['index'][k] -= .5
        result['mark'][k] -= .25
        result['oi'][k] *= .5
        result['funding'][k] = -.005
    return result


def test_reference_exact_lag_and_future_isolation():
    rows = minutes(); refs = feeds(rows)
    origins = rows['start_us'][[300]]
    x, good = ref.reference_features(rows, refs, origins, np.array([.2]), np.array([4003.]))
    assert good.all() and x.shape == (1, len(ref.REF_NAMES))
    # Checkpoint is start+4m; reference cutoff is start+3m inclusive.
    for arr in refs.values():
        for k in ('open', 'high', 'low', 'close'):
            arr[k][arr['end_us'] > origins[0]+3*base.MINUTE] += 10000
    mutated, valid = ref.reference_features(rows, refs, origins, np.array([.2]), np.array([4003.]))
    np.testing.assert_array_equal(x, mutated)
    assert valid.all()
    refs['index']['close'][302] += .01
    changed, _ = ref.reference_features(rows, refs, origins, np.array([.2]), np.array([4003.]))
    assert not np.array_equal(changed, x)


def test_gap_rejected_and_no_forward_fill():
    rows = minutes(); refs = feeds(rows)
    refs['oi'] = np.delete(refs['oi'], 280)
    _, valid = ref.reference_features(rows, refs, rows['start_us'][[300, 400]], np.ones(2), np.full(2, 4000.))
    assert valid.tolist() == [False, True]


def test_negative_funding_valid_and_oi_zero_invalid():
    rows = minutes(); refs = feeds(rows); origin = rows['start_us'][[300]]
    x, valid = ref.reference_features(rows, refs, origin, np.ones(1), np.full(1, 4000.))
    assert valid.all() and x[0, ref.REF_NAMES.index('funding_last')] == pytest.approx(-.005)
    refs['oi']['low'][300] = 0
    _, valid = ref.reference_features(rows, refs, origin, np.ones(1), np.full(1, 4000.))
    assert not valid.any()


def test_basis_uses_synchronized_trade_and_reference():
    rows = minutes(); refs = feeds(rows)
    x, valid = ref.reference_features(rows, refs, rows['start_us'][[300]], np.array([.5]), np.array([4010.]))
    assert valid.all()
    assert x[0, ref.REF_NAMES.index('trade_index_last')] == pytest.approx(1.)
    assert x[0, ref.REF_NAMES.index('trade_mark_last')] == pytest.approx(.5)
    assert x[0, ref.REF_NAMES.index('mark_index_last')] == pytest.approx(.5)
    assert x[0, -1] == pytest.approx((4010.-refs['index']['close'][302])/.5)


def test_missing_early_history_invalid():
    rows = minutes(50)
    _, valid = ref.aligned_window(rows, rows['end_us'][[0, 29, 30, 49]])
    assert valid.tolist() == [False, False, True, True]


def test_dataset_preserves_target_and_no_future_feature_leak(monkeypatch):
    monkeypatch.setattr(base, 'resources', lambda *a: 1024)
    rows = minutes(); refs = feeds(rows); first = ref.dataset(rows, refs)
    origin = first['origins'][0]; index = int(np.searchsorted(rows['start_us'], origin))
    changed = rows.copy()
    for k in ('open', 'high', 'low', 'close'):
        changed[k][index+4:index+10] += 20
    second = ref.dataset(changed, refs)
    np.testing.assert_array_equal(first['x'][0], second['x'][0])
    np.testing.assert_array_equal(first['actual_path'][0], rows['close'][index+4:index+10])
    assert first['x'].shape[1] == 242
    assert (np.diff(first['origins']) >= 2*base.PARENT).all()


def test_acceptance_cannot_claim_reliability_for_perfect_exploratory_scores():
    n = 2000
    y = np.where(np.arange(n)%2, 2, 0)
    perfect = np.full((n, 3), .01); perfect[np.arange(n), y] = .98
    weak = np.tile([.45, .1, .45], (n, 1))
    data = dict(targets=y, origins=base.iso_us('2026-10-01T00:00:00Z')+
        np.arange(n,dtype='int64')*15*base.MINUTE, reference=perfect,
        control=weak, frozen=weak, frequency=weak, actual_path=np.zeros((n,6)),
        reference_grid=np.tile([-.5,0,.5],(n,6,1)),
        control_grid=np.tile([-2,1,2],(n,6,1)),
        baseline_grid=np.tile([-3,2,3],(n,6,1)))
    result = ref.assess_arrays(data)
    assert result['exploratory_direction_criteria_passed']
    assert result['path']['exploratory_criteria_passed']
    assert result['reliable_direction_established'] is False
    assert result['reliable_path_established'] is False
    assert result['published'] is False and result['execution_eligible'] is False
