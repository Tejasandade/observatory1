import numpy as np
import pytest

from gold_observatory.forecast_error_analysis import (
    DAY, MINUTE, causal_context, exact_colour, masks_for_context, metrics,
    paired_day_interval, reconstruct,
)


def prices(count=250):
    dtype = [(k, 'i8' if k.endswith('_us') else 'f8') for k in
             ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume', 'received_us')]
    rows = np.zeros(count, dtype=dtype)
    rows['start_us'] = np.arange(count, dtype=np.int64) * MINUTE
    rows['end_us'] = rows['start_us'] + MINUTE
    rows['open'] = rows['close'] = 4000.
    rows['high'], rows['low'], rows['volume'] = 4001., 3999., 10.
    rows['received_us'] = rows['end_us']
    return rows


def test_exact_decimal_tick_boundary_uses_original_prices():
    assert (4000.01 - 4000.) > .01  # Reproduce the floating point defect.
    assert exact_colour(4000., 4000.01) == 1
    assert exact_colour(4000., 3999.99) == 1
    assert exact_colour(4000., 4000.02) == 2
    assert exact_colour(4000., 3999.98) == 0
    with pytest.raises(ValueError): exact_colour(4000., float('nan'))


def test_target_mutation_does_not_change_known_regimes():
    rows = prices()
    origins = np.array([240 * MINUTE])
    context, _, _ = reconstruct(rows, origins, np.array([1]))
    before = masks_for_context(context, origins)
    rows['close'][-1] = rows['high'][-1] = 4050.
    after_context, _, exact = reconstruct(rows, origins, np.array([2]))
    assert exact[0] == 2
    assert context == after_context
    assert all(np.array_equal(mask, masks_for_context(after_context, origins)[key]) for key, mask in before.items())


def test_next_own_open_not_previous_close():
    rows = prices()
    rows['open'][245:] = 4100.
    rows['close'][245:] = 4099.
    rows['high'][245:], rows['low'][245:] = 4101., 4098.
    _, audits, y = reconstruct(rows, np.array([240 * MINUTE]), np.array([0]))
    assert y[0] == 0  # Above previous close, but below next candle's own open.
    assert audits[0]['target_open_us'] - audits[0]['checkpoint_us'] == MINUTE
    assert audits[0]['target_close_us'] - audits[0]['checkpoint_us'] == 6 * MINUTE


def test_flat_is_retained_even_with_volume_and_intraminute_moves():
    _, audit, y = reconstruct(prices(), np.array([240 * MINUTE]), np.array([1]))
    assert y[0] == 1 and audit[0]['exact_equal']
    assert not audit[0]['constant_minutes'] and not audit[0]['zero_volume']
    assert audit[0]['total_volume'] == 50.


def test_reconstruction_rejects_mismatch_and_gaps():
    rows = prices()
    with pytest.raises(ValueError, match='does not reconstruct'):
        reconstruct(rows, np.array([240 * MINUTE]), np.array([2]))
    rows['start_us'][249] += MINUTE
    with pytest.raises(ValueError, match='gap'):
        reconstruct(rows, np.array([240 * MINUTE]), np.array([1]))
    with pytest.raises(ValueError): causal_context(rows)


def test_selected_baseline_uses_same_cases_and_includes_wrong_calls():
    p = np.array([[.7, .1, .2], [.1, .1, .8], [.4, .3, .3]])
    b = np.tile([.6, .1, .3], (3, 1))
    y = np.array([0, 0, 2])
    result = metrics(p, y, b, p.max(axis=1) >= .6)
    assert result['accuracy'] == .5
    assert result['baseline_accuracy'] == 1.
    assert result['coverage'] == 2 / 3
    assert result['confusion_truth_rows_prediction_columns'] == [[1, 0, 1], [0, 0, 0], [0, 0, 0]]
    assert metrics(p, y, b, np.zeros(3, dtype=bool))['accuracy'] is None


def test_intervals_do_not_invent_evidence_on_one_day():
    assert paired_day_interval(np.ones(10), np.arange(10) * MINUTE) is None
    assert paired_day_interval(np.zeros(20), np.arange(20) * DAY) == [0., 0.]


def test_utc_weekend_and_unknown_volume():
    rows = prices(244)
    rows['volume'][220] = np.nan
    context = causal_context(rows)
    assert context['relative_volume_5_60'] is None
    masks = masks_for_context([context, context], np.array([0, 2 * DAY]))
    assert masks['calendar/weekend'].tolist() == [False, True]
    assert masks['recent_volume/unavailable'].tolist() == [True, True]
