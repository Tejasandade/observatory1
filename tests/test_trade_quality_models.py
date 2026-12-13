import numpy as np

from gold_observatory import trade_quality_study as study


def test_numeric_calibration_preserves_probability_order_and_is_reproducible():
    targets = np.array([1., -1.] * 100)
    raw = (np.zeros(200), np.array([.2, .8] * 100))
    calibration = study.calibrate(raw, targets)
    # An inverse classifier is shrunk rather than flipped using calibration.
    assert calibration['probability_slope'] == 0
    net, p = study.apply_calibration(raw, calibration)
    assert (p > 0).all() and (p < 1).all() and np.allclose(p, .5)
    assert study.calibrate(raw, targets) == calibration


def test_array_fit_mask_uses_outcome_knowledge_not_just_signal_date():
    data = {'event_us': np.array([10, 20, 30, 40]), 'exit_us': np.array([15, 100, 35, 45]),
            'net_r': np.array([1., 2., np.nan, -.5]), 'index': np.array([4, 8, 12, 16])}
    assert study.mask(data, 0, 50, 4).tolist() == [True, False, False, True]


def test_tiny_positive_qualification_does_not_become_model_approval():
    rows = [{'entry_us': i * 86400_000_000, 'exit_us': i * 86400_000_000 + 1,
             'net_r': 1., 'conservative_r': 1., 'outcome': 'target'} for i in range(4)]
    result = study.qualification(rows)
    assert result['qualified'] is False and result['reasons']


def test_actual_fitted_heads_and_numeric_blend_survive_native_json_restore(tmp_path):
    rng = np.random.default_rng(97)
    x = rng.normal(size=(700, len(study.tq.FEATURE_NAMES))).astype('float32')
    y = .3 * x[:, 3] + .2 * x[:, -1] + rng.normal(scale=.3, size=len(x))
    weights = np.ones(len(x))
    models, linear = study.fit_models(x, y, weights, tmp_path)
    expected = study.raw_predictions(models, linear, x[:15])
    restored, numbers = study.load_models(tmp_path)
    actual = study.raw_predictions(restored, numbers, x[:15])
    assert set(actual) == set(study.tq.MODEL_NAMES)
    for name in actual:
        np.testing.assert_allclose(actual[name][0], expected[name][0], rtol=1e-7, atol=1e-7)
        np.testing.assert_allclose(actual[name][1], expected[name][1], rtol=1e-7, atol=1e-7)
        assert np.isfinite(actual[name][0]).all()
        assert ((actual[name][1] >= 0) & (actual[name][1] <= 1)).all()


def test_matched_portfolio_gain_counts_flat_calendar_days_and_exit_timing():
    day = 86400_000_000
    candidate = [{'exit_us': day + 1, 'conservative_r': 2.},
                 {'exit_us': 8 * day + 1, 'conservative_r': -1.}]
    control = [{'exit_us': 8 * day + 2, 'conservative_r': -2.}]
    result = study.paired_daily_gain(candidate, control, 0, 14 * day)
    assert result['days'] == 14 and result['mean_daily_net_r_gain'] == 3 / 14
    assert result['week_blocks'] == 2
    assert result['approximate_adjusted_lower_daily_gain'] < result['mean_daily_net_r_gain']
