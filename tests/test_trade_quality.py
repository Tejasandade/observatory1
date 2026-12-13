from copy import deepcopy
import math

import pytest

from gold_observatory import trade_quality as tq
from gold_observatory.strategy_lab import SCENARIOS, contexts
from scripts.download_trade_quality_inputs import parse

H = tq.HOUR
COST = {'costs': .01, 'spread': .02, 'slippage': .01, 'tick': .01, 'fee_per_side': .00001}


def feeds(n=100):
    result = {}
    for market in tq.MARKETS:
        result[market] = {}
        for name in ('index', 'mark', 'oi', 'funding'):
            result[market][name] = [{'start_us': (i + 1) * H, 'end_us': (i + 2) * H,
                'close': -.01 + i * .00001 if name == 'funding' else (1000 if name == 'oi' else 100) + i * .1 + (name == 'mark') * .01} for i in range(n)]
    return result


def bars(n=200):
    out = []
    for i in range(n):
        p = 100 + math.sin(i / 10)
        out.append({'start_us': (i + 1) * 300_000_000, 'end_us': (i + 2) * 300_000_000,
                    'open': p, 'close': p + .1, 'high': p + .5, 'low': p - .5, 'volume': 100.})
    return out


def test_reference_inputs_have_exact_completion_lag_no_future_or_fill():
    original = feeds()
    market = tq.MARKETS[0]
    r = tq.References(original)
    cutoff = 80 * H
    # A bar ending at the decision time is NOT assumed available yet.
    assert r.window(market, 'mark', cutoff, 1)[-1]['end_us'] == 79 * H
    assert r.window(market, 'mark', cutoff + 60_000_000, 1)[-1]['end_us'] == 80 * H
    a = r.vector(market, cutoff)
    changed = deepcopy(original)
    for groups in changed.values():
        for rows in groups.values():
            for row in rows:
                if row['end_us'] >= cutoff: row['close'] *= 20
    assert tq.References(changed).vector(market, cutoff) == a
    missing = deepcopy(original); del missing[market]['oi'][60]
    assert tq.References(missing).vector(market, cutoff) is None


def test_price_vector_does_not_read_future_prices_even_at_first_valid_index():
    data = bars(); ctx = contexts(data)
    first = tq.price_vector(data, ctx, 60, tq.MARKETS[0], '5m', 1, COST)
    changed = deepcopy(data)
    for b in changed[61:]:
        for k in ('open', 'high', 'low', 'close'): b[k] *= 100
        b['volume'] *= 100
    assert tq.price_vector(changed, contexts(changed), 60, tq.MARKETS[0], '5m', 1, COST) == first
    assert len(first) == len(tq.PRICE_NAMES)


def test_public_rate_units_and_bad_rows_are_not_silently_coerced():
    row = {'time': 3600, 'open': -.01, 'high': .02, 'low': -.02, 'close': -.005, 'volume': None}
    rows, rejected = parse([row], 3600, 7200, 3600, 'funding')
    assert rows[0]['close'] == -.005 and rejected == []
    rows, rejected = parse([row], 3600, 7200, 3600, 'oi')
    assert not rows and rejected
    with pytest.raises(ValueError): parse([row, row], 3600, 7200, 3600, 'funding')
    with pytest.raises(ValueError): parse([{**row, 'time': 3600000000}], 3600, 7200, 3600, 'funding')


def trade(entry, exit_, net, side=1):
    return {'entry_us': entry, 'exit_us': exit_, 'entry_index': 1, 'exit_index': 2,
            'side': side, 'net_r': net, 'conservative_r': net, 'outcome': 'time_exit', 'regime': 'range_normal'}


def test_fit_mask_purges_unknown_and_crossing_outcomes():
    rows = [dict(index=4, event_us=100, trade=trade(100, 200, .2)),
            dict(index=8, event_us=200, trade=trade(200, 500, .5)),
            dict(index=12, event_us=250, trade=None),
            dict(index=16, event_us=250, trade={**trade(250, 280, -1), 'net_r': None})]
    assert tq.fit_mask(rows, 0, 300, 4) == [0]


def test_policy_chooses_predictions_not_best_future_outcome_and_respects_position():
    rows = [dict(index=1, event_us=100, side=1, trade=trade(100, 300, -1, 1)),
            dict(index=1, event_us=100, side=-1, trade=trade(100, 200, 2, -1)),
            dict(index=2, event_us=200, side=1, trade=trade(200, 250, 2)),
            dict(index=3, event_us=350, side=1, trade=trade(350, 600, 2))]
    result = tq.portfolio(rows, [.4, .2, .5, .4], [.6, .7, .8, .6], 0, 500)
    assert len(result) == 2 and result[0]['side'] == 1 and result[0]['net_r'] == -1
    assert result[1]['net_r'] is None and result[1]['outcome'] == 'unknown_boundary'
    assert tq.portfolio(rows, [.4] * 4, [.6] * 4, 0, 500, admitted=False) == []
    assert tq.portfolio([dict(index=4, event_us=490, side=1, trade=trade(510, 600, 2))], [.5], [.8], 0, 500) == []


def test_positive_net_return_probability_is_not_candle_colour_accuracy():
    rows = [{'trade': trade(1, 2, -.05)}, {'trade': trade(2, 3, 1)}, {'trade': None},
            {'trade': {**trade(3, 4, -1), 'net_r': None}}]
    score = tq.probability_metrics(rows, [.2, .8, .5, .7])
    assert score['count'] == 2 and score['brier'] == pytest.approx(.04)
    assert score['positive_fraction'] == .5


def test_direct_examples_keep_cost_rejected_actions_without_invented_outcomes():
    data = bars()
    class Available:
        def vector(self, market, cutoff): return [0.] * len(tq.ECONOMIC_NAMES)
    rows, reasons = tq.build_examples(data, tq.MARKETS[0], '5m', Available(), {**COST, 'costs': 1000}, SCENARIOS['base'])
    assert rows and all(r['trade'] is None for r in rows)
    assert reasons['cost_to_risk'] > 0 and len(rows[0]['features']) == len(tq.FEATURE_NAMES)
