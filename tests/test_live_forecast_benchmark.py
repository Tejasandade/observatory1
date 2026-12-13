import copy

from gold_observatory.forecast_live_benchmark import aggregate_minutes, compare_partial
from test_forecast import bars


def test_partial_benchmark_uses_real_prefix_and_future_values_cannot_change_earlier_predictions():
    rows = bars(2400)
    a = compare_partial(rows, maximum_origins=3)
    assert a['origins'] == 3 and a['live']['scored_targets'] == 9
    assert not a['promoted'] and not a['execution_eligible']
    first = a['records'][0]
    assert first['partial_end_us'] == first['issued_us'] == first['origin_end_us'] + 180_000_000
    changed = copy.deepcopy(rows)
    # Alter the remainder of this forming bar and all subsequent outcomes.
    for b in changed:
        if b['start_us'] >= first['issued_us']:
            for key in ('open', 'high', 'low', 'close'):
                b[key] += 50
    b = compare_partial(changed, maximum_origins=3)['records'][0]
    assert b['mark'] == first['mark'] and b['input_hash'] == first['input_hash']
    # Scores can change when outcomes change; issued probabilities cannot.
    assert [r['green_probability'] for r in b['live_scores']] == [r['green_probability'] for r in first['live_scores']]


def test_aggregation_never_bridges_missing_minutes():
    rows = bars(30)
    full = aggregate_minutes(rows)
    reduced = aggregate_minutes(rows[:13] + rows[14:])
    assert len(reduced) == len(full) - 1
    assert compare_partial(rows)['origins'] == 0
