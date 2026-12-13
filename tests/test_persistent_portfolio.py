from copy import deepcopy
import math

import pytest

from gold_observatory import persistent_portfolio as pp


def products():
    return {m: {'spread': .1, 'slippage': .02, 'tick': .01, 'taker_rate': .0001,
                'interval_hours': 4 if m == pp.MARKETS[0] else 8, 'contract_value': .001} for m in pp.MARKETS}


def inputs(n=700):
    data = {}; fund = {}
    for m in pp.MARKETS:
        data[m] = [{'start_us': i * pp.HOUR, 'end_us': (i + 1) * pp.HOUR,
                    'open': 100., 'high': 100.2, 'low': 99.8, 'close': 100.} for i in range(n)]
        fund[m] = [{'start_us': i * pp.HOUR, 'end_us': (i + 1) * pp.HOUR, 'close': .01} for i in range(n)]
    return data, fund


def test_cash_ledger_reconciles_increases_partial_exits_reversals_and_funding():
    m = pp.MARKETS[0]; account = pp.Account(products(), pp.SCENARIOS['rate_debit'])
    account.order(m, 10., 100., pp.HOUR, 'open')
    account.mark({m: 105., pp.MARKETS[1]: 100.}, {m: 100., pp.MARKETS[1]: 100.})
    account.fund(m, 105., .01, 4 * pp.HOUR)
    account.order(m, 7., 105., 4 * pp.HOUR, 'partial')
    account.order(m, 12., 105., 5 * pp.HOUR, 'add')
    account.mark({m: 103., pp.MARKETS[1]: 100.}, {m: 105., pp.MARKETS[1]: 100.})
    account.order(m, -4., 103., 6 * pp.HOUR, 'reverse')
    account.fund(m, 103., -.01, 8 * pp.HOUR)
    account.mark({m: 104., pp.MARKETS[1]: 100.}, {m: 103., pp.MARKETS[1]: 100.})
    account.order(m, 0., 104., 9 * pp.HOUR, 'close')
    assert account.equity - pp.SETTINGS['initial_equity_usd'] == pytest.approx(sum(r['net_pnl'] for r in account.closed), abs=1e-8)
    assert not account.lots and account.q[m] == 0
    assert sum(r['entry_fee'] + r['exit_fee'] for r in account.closed) == pytest.approx(account.fees)
    assert sum(r['funding_debit'] for r in account.closed) == pytest.approx(account.funding_debits)


def test_funding_uses_percent_and_contract_interval_without_invented_credits():
    m = pp.MARKETS[0]; a = pp.Account(products(), pp.SCENARIOS['rate_debit'])
    a.order(m, 10, 100, 0, 'open')
    assert a.fund(m, 100, .005, 3 * pp.HOUR) == 0
    assert a.fund(m, 100, .005, 4 * pp.HOUR) == pytest.approx(.05)
    assert a.fund(m, 100, -.1, 8 * pp.HOUR) == 0
    b = pp.MARKETS[1]; a.order(b, -10, 100, 0, 'open_short')
    assert a.fund(b, 100, .01, 8 * pp.HOUR) == 0
    assert a.fund(b, 100, -.01, 12 * pp.HOUR) == 0
    assert a.fund(b, 100, -.01, 16 * pp.HOUR) == pytest.approx(.1)


def test_fees_and_friction_apply_to_turnover_not_every_held_hour():
    a = pp.Account(products(), pp.SCENARIOS['no_funding_diagnostic']); m = pp.MARKETS[0]
    a.order(m, 10, 100, 0, 'open')
    fees = a.fees; friction = a.friction
    for i in range(20): a.order(m, 10, 100, i * pp.HOUR, 'same_target')
    assert a.fees == fees and a.friction == friction and len(a.events) == 1
    a.order(m, -10, 100, 24 * pp.HOUR, 'reverse')
    assert a.events[-1]['fee'] > fees


def test_completed_features_are_prefix_causal_and_reset_at_gaps():
    data, _ = inputs(); m = pp.MARKETS[0]
    original = pp.context(data[m]); changed = deepcopy(data[m])
    for b in changed[620:]:
        for k in ('open', 'high', 'low', 'close'): b[k] *= 10
    modified = pp.context(changed)
    assert {k: v for k, v in original.items() if k <= 620 * pp.HOUR} == {k: v for k, v in modified.items() if k <= 620 * pp.HOUR}
    missing = deepcopy(data[m]); del missing[610]
    assert 620 * pp.HOUR not in pp.context(missing)


def test_cash_control_and_flat_price_account_have_no_fictitious_profit():
    data, funding = inputs()
    result = pp.simulate(data, funding, products(), 'cash_control', pp.SCENARIOS['rate_debit'], 600 * pp.HOUR, 648 * pp.HOUR)
    assert result['equity'] == 10000 and not result['orders'] and result['funding_debits'] == 0
    result = pp.simulate(data, funding, products(), 'vol_long_control', pp.SCENARIOS['rate_debit'], 600 * pp.HOUR, 624 * pp.HOUR)
    assert result['equity'] < 10000 and result['funding_debits'] > 0 and len(result['orders']) == 4
    assert result['cash_reconciliation_error'] == pytest.approx(0, abs=1e-7)


def test_delayed_execution_uses_later_open_and_gap_path_is_marked_unknown():
    data, funding = inputs()
    r = pp.simulate(data, funding, products(), 'vol_long_control', pp.SCENARIOS['double_cost_delay'], 600 * pp.HOUR, 624 * pp.HOUR)
    assert min(x['time_us'] for x in r['orders']) >= 601 * pp.HOUR
    changed = deepcopy(data); del changed[pp.MARKETS[0]][610]
    r = pp.simulate(changed, funding, products(), 'vol_long_control', pp.SCENARIOS['no_funding_diagnostic'], 600 * pp.HOUR, 624 * pp.HOUR)
    assert r['gaps'] == [610 * pp.HOUR]
    assert any(x['reason'] == 'unknown_gap_close' for x in r['orders'])


def test_target_weights_are_capped_and_quantity_rounds_toward_zero():
    data, _ = inputs()
    c = {m: pp.context(data[m])[600 * pp.HOUR] for m in pp.MARKETS}
    w, _, _ = pp.desired_weights('vol_long_control', c, products(), {})
    assert all(abs(v) <= .5 for v in w.values()) and sum(abs(v) for v in w.values()) <= 1
    assert pp.round_quantity(.0019, .001) == .001
    assert pp.round_quantity(-.0019, .001) == -.001


def test_book_walk_does_not_invent_liquidity_beyond_verified_levels():
    from scripts.study_persistent_portfolio import market_walk, percentile
    assert market_walk([(100, 1), (101, 1)], 300, 100, 1) is None
    assert market_walk([(100, 1), (101, 2)], 300, 100, 1) == pytest.approx(302 / 3)
    assert percentile([3, 1, 2], .95) == 3
