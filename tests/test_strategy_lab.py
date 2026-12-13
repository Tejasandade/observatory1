from copy import deepcopy
import math

import pytest

from gold_observatory import strategy_lab as lab


def bars(n=260, duration=900_000_000):
    result = []
    for i in range(n):
        a = 100 + .03 * i + math.sin(i / 8)
        b = 100 + .03 * (i + 1) + math.sin((i + 1) / 8)
        result.append({'start_us': (i + 1) * duration, 'end_us': (i + 2) * duration,
                       'open': a, 'high': max(a, b) + .5, 'low': min(a, b) - .5, 'close': b})
    return result


COST = {'costs': .01, 'spread': .02, 'slippage': .01, 'tick': .01, 'fee_per_side': .00001}


def test_feature_and_signal_prefix_is_unchanged_by_future_prices():
    original = bars()
    extended = deepcopy(original)
    for row in extended[150:]:
        for key in ('open', 'high', 'low', 'close'): row[key] *= 10
    a, b = lab.contexts(original), lab.contexts(extended)
    assert a[:150] == b[:150]
    for e in lab.EXPERTS:
        assert [lab.signal(e, x, c) for x, c in zip(original[:150], a)] == [lab.signal(e, x, c) for x, c in zip(extended[:150], b)]


def test_gap_resets_feature_warmup_and_rejects_malformed_bars():
    original = bars()
    del original[100]
    ctx = lab.contexts(original)
    assert ctx[99] is not None
    assert all(c is None for c in ctx[100:160])
    assert ctx[160] is not None
    with pytest.raises(ValueError): lab.contexts([original[2], original[1]])
    bad = deepcopy(original); bad[0]['low'] = bad[0]['high'] + 1
    with pytest.raises(ValueError): lab.contexts(bad)


def path_fixture():
    data = bars(100)
    # Controlled future OHLC around entry. Frozen risk = 1.5, target distance 3.
    for i in range(70, 100):
        data[i].update(open=100., close=100., high=100.2, low=99.8)
    ctx = lab.contexts(data)
    ctx[69]['atr'] = 1.
    return data, ctx, lab.Expert('trend', 20, 4)


def test_entry_uses_next_open_not_signal_close_and_delay_is_real():
    data, ctx, expert = path_fixture()
    data[69]['close'] = 150
    row, _ = lab.path(data, ctx, 69, expert, 1, COST, lab.SCENARIOS['base'], len(data))
    assert row['entry_index'] == 70 and row['entry'] == pytest.approx(100.02)
    assert row['signal_us'] <= row['entry_us']
    delayed, _ = lab.path(data, ctx, 69, expert, 1, COST, lab.SCENARIOS['delay_funding'], len(data))
    assert delayed['entry_index'] == 71


@pytest.mark.parametrize('side', [1, -1])
def test_both_barriers_are_unknown_and_not_a_win(side):
    data, ctx, expert = path_fixture()
    data[71].update(high=110, low=90)
    row, _ = lab.path(data, ctx, 69, expert, side, COST, lab.SCENARIOS['base'], len(data))
    assert row['outcome'] == 'unknown_order' and row['net_r'] is None and row['conservative_r'] == -1


def test_gaps_are_unknown_and_opening_stop_slips_adversely():
    data, ctx, expert = path_fixture()
    data[71]['start_us'] += 1
    row, _ = lab.path(data, ctx, 69, expert, 1, COST, lab.SCENARIOS['base'], len(data))
    assert row['outcome'] == 'unknown_gap'
    data, ctx, expert = path_fixture()
    data[71].update(open=95, high=96, low=94, close=95)
    row, _ = lab.path(data, ctx, 69, expert, 1, COST, lab.SCENARIOS['base'], len(data))
    assert row['outcome'] == 'stop_gap' and row['exit'] < 95 and row['net_r'] < -1


def test_cost_filter_and_funding_are_charged_not_free_fills():
    data, ctx, expert = path_fixture()
    a, _ = lab.path(data, ctx, 69, expert, 1, COST, lab.SCENARIOS['base'], len(data))
    b, _ = lab.path(data, ctx, 69, expert, 1, COST, lab.SCENARIOS['double_cost'], len(data))
    assert b['net_r'] < a['net_r'] < 0
    assert lab.costs_at(100, 100, 1, COST, lab.SCENARIOS['delay_funding']) == pytest.approx(.06)
    assert lab.costs_at(100, 100, 9 * 3600_000_000, COST, lab.SCENARIOS['delay_funding']) == pytest.approx(.11)
    denied, reason = lab.path(data, ctx, 69, expert, 1, {**COST, 'costs': 100}, lab.SCENARIOS['base'], len(data))
    assert denied is None and reason == 'cost_to_risk'


def test_sample_end_is_censored_not_a_synthetic_exit():
    data, ctx, expert = path_fixture()
    row, _ = lab.path(data, ctx, 69, expert, 1, COST, lab.SCENARIOS['base'], 72)
    assert row['outcome'] == 'unknown_boundary' and row['net_r'] is None


def test_selector_cannot_consume_future_or_crossing_outcomes():
    data = bars(100)
    rows = [dict(entry_index=1, exit_index=20, exit_us=data[20]['end_us']),
            dict(entry_index=1, exit_index=70, exit_us=data[70]['end_us']),
            dict(entry_index=1, exit_index=48, exit_us=data[48]['end_us'])]
    selected = lab.eligible_training(rows, data, 0, 50)
    assert selected == rows[:1]


def test_selector_can_abstain_and_does_not_use_win_rate_only():
    empty = {e.id: [] for e in lab.EXPERTS}
    assert lab.select(empty)[2] is None
    winner = lab.EXPERTS[0]
    rows = [{'entry_us': i * lab.WEEK_US, 'exit_us': i * lab.WEEK_US + 1,
             'net_r': .2, 'conservative_r': .2, 'outcome': 'target', 'regime': 'range_normal'} for i in range(40)]
    empty[winner.id] = rows
    assert lab.select(empty)[2] == winner
    assert lab.select(empty, 'trend_normal')[2] is None
    empty[winner.id] = [{**r, 'net_r': -.1, 'conservative_r': -.1} for r in rows]
    assert lab.select(empty)[2] is None


def test_more_searches_tighten_bound_and_unknowns_are_retained():
    rows = [{'entry_us': i * lab.WEEK_US, 'exit_us': i * lab.WEEK_US + 1,
             'net_r': .2 + i / 100, 'conservative_r': .2 + i / 100, 'outcome': 'time_exit'} for i in range(12)]
    rows.append({**rows[-1], 'net_r': None, 'conservative_r': -1, 'outcome': 'unknown_order'})
    a, b = lab.summary(rows, 1), lab.summary(rows, 324)
    assert a['resolved'] == 12 and a['unknown'] == 1
    assert b['approximate_adjusted_lower_mean_r'] < a['approximate_adjusted_lower_mean_r']


def test_full_cohort_is_deterministic_purged_and_nonoverlapping():
    data = bars(500)
    original = deepcopy(data)
    result, paths = lab.study_cohort(data, COST, lab.SCENARIOS['base'])
    again, again_paths = lab.study_cohort(data, COST, lab.SCENARIOS['base'])
    assert result == again and paths == again_paths and original == data
    assert len(result['models']) == 27 and len(result['folds']) == 8
    for rows in paths.values():
        for a, b in zip(rows, rows[1:]): assert a['exit_us'] <= b['entry_us']
        for row in rows:
            f = result['folds'][row['fold']]
            assert f['training_outcomes_before_us'] < f['test_start_us'] <= row['entry_us'] < f['test_end_us']
    assert not lab.review(result['models']['regime_selected'], result['models']['regime_selected'], result['models']['regime_selected'])['reliability_established']
