"""Frozen slow-horizon, long/cash allocation experiment; never places orders.

Economic hypothesis: participate in positive long-horizon risk premia, reduce
turnover and size *before* the next return. This does not predict candle colour.
"""
from collections import deque
from datetime import datetime, timezone
import math
import random
from statistics import stdev

from .persistent_portfolio import Account, MARKETS, round_quantity

DAY = 86_400_000_000
VERSION = 'defensive-swing-v1'
SETTINGS = {
    'initial_equity': 10000., 'momentum_days': [63, 126, 252],
    'volatility_days': 60, 'annual_days': 365, 'volatility_floor': .05,
    'annual_risk_budget_per_asset': .15 / math.sqrt(2),
    'maximum_asset_weight': .60, 'maximum_gross_weight': .995,
    'rebalance_buffer': .05, 'rebalance_utc_weekday': 0,
    'bootstrap_seed': 20261102, 'bootstrap_draws': 4000,
    'bootstrap_month_block': 3,
}
POLICIES = ('defensive', 'vol_long_control', 'balanced_control', 'cash_control')
SCENARIOS = {
    'base': {'fee_multiplier': 1., 'delay_days': 1, 'annual_carry': .1095},
    'execution_stress': {'fee_multiplier': 2., 'delay_days': 2, 'annual_carry': .1095},
    'carry_stress': {'fee_multiplier': 2., 'delay_days': 2, 'annual_carry': .219},
}


def features(bars):
    """Prefix causal, bounded memory, exact daily intervals; gaps reset context."""
    out = {}; closes = deque(maxlen=253); returns = deque(maxlen=60)
    previous = None
    for b in bars:
        if (b['start_us'] % DAY or b['end_us'] - b['start_us'] != DAY
                or not all(math.isfinite(b[k]) for k in ('open', 'high', 'low', 'close'))
                or not 0 < b['low'] <= min(b['open'], b['close']) <= max(b['open'], b['close']) <= b['high']):
            raise ValueError('Invalid daily OHLC input')
        if previous and b['start_us'] < previous['end_us']:
            raise ValueError('Overlapping or unordered daily input')
        if previous and b['start_us'] != previous['end_us']:
            previous = None; closes.clear(); returns.clear()
        if previous: returns.append(math.log(b['close'] / previous['close']))
        closes.append(b['close'])
        if len(closes) == 253:
            vol = max(stdev(returns) * math.sqrt(365), SETTINGS['volatility_floor'])
            # Equal contributions from one quarter, half year and year; no fit.
            votes = [1 if closes[-1] > closes[-1-n] else -1 if closes[-1] < closes[-1-n] else 0
                     for n in SETTINGS['momentum_days']]
            out[b['end_us']] = {'volatility': vol, 'participation': max(0., sum(votes) / 3),
                                 'votes': votes, 'close': b['close']}
        previous = b
    return out


def targets(policy, contexts):
    if policy not in POLICIES: raise ValueError('Unknown defensive policy')
    weights = {}
    for m in MARKETS:
        c = contexts.get(m)
        if policy == 'cash_control' or c is None: w = 0.
        elif policy == 'balanced_control': w = .5
        else:
            w = min(.60, SETTINGS['annual_risk_budget_per_asset'] / c['volatility'])
            if policy == 'defensive': w *= c['participation']
        weights[m] = w
    gross = sum(weights.values())
    if gross > .995: weights = {m: w * .995 / gross for m, w in weights.items()}
    return weights


def simulate(data, products, policy, scenario, start, end):
    """Daily marks, full-day decision lag, frozen quantities, actual turnover.

    Funding is an explicit adverse notional carry sensitivity, not settlement
    history. Daily high valuation debits more than close valuation for longs.
    Missing held paths invalidate coverage; unknown PnL is never silently zero.
    """
    idx = {m: {b['start_us']: b for b in data[m]} for m in MARKETS}
    feat = {m: features(data[m]) for m in MARKETS}
    a = Account(products, {'fee_multiplier': scenario['fee_multiplier'], 'funding': 'none'})
    history = []; decisions = []; pending = []; unknown = []; previous = {}
    all_stamps = sorted({t for v in idx.values() for t in v if start <= t < end})
    last_stamp = None
    for stamp in all_stamps:
        bars = {m: idx[m].get(stamp) for m in MARKETS}
        prices = {m: b['open'] if b else previous.get(m, 1.) for m, b in bars.items()}
        if last_stamp is not None and stamp != last_stamp + DAY and any(a.q.values()):
            unknown.append({'time_us': stamp, 'reason': 'Missing joint daily interval while exposed'})
        for m in MARKETS:
            if bars[m] is None and a.q[m]:
                unknown.append({'time_us': stamp, 'market': m, 'reason': 'Missing held daily candle'})
            if m in previous and bars[m]: a.equity += a.q[m] * (prices[m] - previous[m])
        due = [p for p in pending if p['execute_us'] <= stamp]
        pending = [p for p in pending if p['execute_us'] > stamp]
        if due:
            d = due[-1]; q = dict(d['quantities'])
            if any(bars[m] is None and (q[m] or a.q[m]) for m in MARKETS):
                unknown.append({'time_us': stamp, 'reason': 'Scheduled execution unavailable'}); q = dict(a.q)
            notional = sum(q[m] * prices[m] for m in MARKETS)
            scale = min(1., .995 * max(0., a.equity) / notional) if notional else 1.
            q = {m: round_quantity(q[m] * scale, products[m]['contract_value']) for m in MARKETS}
            # Reduce before increasing so cash/turnover semantics are unambiguous.
            for m in sorted(MARKETS, key=lambda m: q[m] - a.q[m]):
                if bars[m]: a.order(m, q[m], prices[m], stamp, 'weekly_' + policy)
        opening = a.equity
        low_equity = opening + sum(a.q[m] * (b['low'] - b['open']) for m, b in bars.items() if b)
        carry = 0.
        for m, b in bars.items():
            if b:
                a.equity += a.q[m] * (b['close'] - b['open']); previous[m] = b['close']
                debit = abs(a.q[m]) * b['high'] * scenario['annual_carry'] / 365
                a.equity -= debit; carry += debit; a.funding_debits += debit
                if a.q[m]: a.lots[m]['funding'] += debit
        if a.equity <= 0: raise ValueError('Insolvent defensive account')
        low_equity -= carry
        close = stamp + DAY
        held = {m: a.q[m] * previous.get(m, 1.) / a.equity for m in MARKETS}
        ready = {m: feat[m].get(close) for m in MARKETS}
        if datetime.fromtimestamp(close / 1e6, timezone.utc).weekday() == 0:
            weights = targets(policy, ready)
            # A missing feature after a gap exits that asset, not an invented signal.
            if max(abs(weights[m] - held[m]) for m in MARKETS) >= .05:
                quantities = {m: round_quantity(weights[m] * a.equity / previous[m], products[m]['contract_value'])
                              if weights[m] and m in previous else 0. for m in MARKETS}
                decision = {'decision_us': close, 'execute_us': close + scenario['delay_days'] * DAY,
                            'weights': weights, 'quantities': quantities,
                            'context': ready}
                decisions.append(decision); pending.append(decision)
        history.append({'time_us': close, 'equity': a.equity, 'low_equity_bound': low_equity,
                        'gross_weight': sum(held.values()), 'weights': held,
                        'funding_debit': carry})
        last_stamp = stamp
    # Terminal liquidation at the last observed close; declared modeled fill.
    if history:
        for m in MARKETS:
            if a.q[m]: a.order(m, 0., previous[m], history[-1]['time_us'], 'terminal_liquidation')
        history[-1]['equity'] = a.equity
        history[-1]['low_equity_bound'] = min(history[-1]['low_equity_bound'], a.equity)
    return {'version': VERSION, 'policy': policy, 'scenario': scenario, 'history': history,
            'decisions': decisions, 'orders': a.events, 'closed_lots': a.closed, 'unknown': unknown,
            'final_equity': a.equity, 'fees': a.fees, 'friction': a.friction,
            'carry_debits': a.funding_debits, 'turnover': a.turnover,
            'reconciliation_error': a.equity - 10000 - sum(t['net_pnl'] for t in a.closed)}


def month_logs(result):
    out = {}; previous = 10000.
    for row in result['history']:
        # A day ending at midnight belongs to the preceding civil day/month.
        month = datetime.fromtimestamp((row['time_us'] - 1) / 1e6, timezone.utc).strftime('%Y-%m')
        out[month] = out.get(month, 0.) + math.log(row['equity'] / previous)
        previous = row['equity']
    return out


def lower_mean(values):
    """Fixed moving-month-block resampling, not a guarantee of stationarity."""
    if len(values) < 12: return None
    rng = random.Random(SETTINGS['bootstrap_seed']); draws = []; n = len(values)
    for _ in range(SETTINGS['bootstrap_draws']):
        sample = []
        while len(sample) < n:
            i = rng.randrange(n)
            sample.extend(values[(i+j) % n] for j in range(SETTINGS['bootstrap_month_block']))
        draws.append(sum(sample[:n]) / n)
    draws.sort()
    return draws[int(.05 * len(draws))]


def score(result, control=None):
    h = result['history']; peak = 10000.; dd = 0.; lowdd = 0.
    previous = 10000.; years = {}; days = []
    for r in h:
        lowdd = max(lowdd, 1 - r['low_equity_bound'] / peak)
        peak = max(peak, r['equity']); dd = max(dd, 1-r['equity']/peak)
        ret = math.log(r['equity'] / previous); days.append(ret)
        year = datetime.fromtimestamp((r['time_us']-1)/1e6, timezone.utc).strftime('%Y')
        years[year] = years.get(year, 0.) + ret; previous = r['equity']
    months = month_logs(result); vals = list(months.values())
    mean = sum(days)/len(days) if days else 0.
    annual = math.exp(mean*365)-1 if days else 0.
    sigma = stdev(days)*math.sqrt(365) if len(days)>1 else 0.
    closed = result['closed_lots']; wins = sum(t['net_pnl'] > 0 for t in closed)
    profits = sum(max(0., t['net_pnl']) for t in closed)
    losses = -sum(min(0., t['net_pnl']) for t in closed)
    output = {'net_return': result['final_equity']/10000-1, 'annualized_log_return': annual,
              'annualized_volatility': sigma, 'sharpe_zero_cash': mean*365/sigma if sigma else None,
              'max_close_drawdown': dd, 'max_daily_low_drawdown_bound': lowdd,
              'year_returns': {y: math.exp(v)-1 for y,v in years.items()},
              'months': len(vals), 'days': len(days), 'unknown_intervals': len(result['unknown']),
              'monthly_log_mean_lower_95': lower_mean(vals),
              'orders': len(result['orders']), 'closed_lot_fragments': len(closed),
              'winning_fragments': wins, 'profit_factor_fragments': profits/losses if losses else None,
              'fees': result['fees'], 'friction': result['friction'], 'carry': result['carry_debits'],
              'turnover_equity_multiple': result['turnover']/10000,
              'average_gross_weight': sum(r['gross_weight'] for r in h)/len(h) if h else 0.,
              'reconciliation_error': result['reconciliation_error']}
    if control:
        cm = month_logs(control); paired = [v-cm[m] for m,v in months.items() if m in cm]
        output['paired_excess_monthly_log_lower_95'] = lower_mean(paired)
        output['net_return_minus_vol_control'] = output['net_return']-(control['final_equity']/10000-1)
    return output


def qualification(base, stress, carry, coverage):
    """Separate historical absolute profit from benchmark-relative evidence."""
    checks = {
        'at_least_36_evaluation_months': base['months'] >= 36,
        'both_assets_have_24_months_context_ready': all(n >= 730 for n in coverage.values()),
        'no_unknown_held_path': all(x['unknown_intervals'] == 0 for x in (base,stress,carry)),
        'base_net_positive': base['net_return'] > 0,
        'execution_stress_positive': stress['net_return'] > 0,
        'double_carry_stress_positive': carry['net_return'] > 0,
        'base_month_block_lower_positive': (base['monthly_log_mean_lower_95'] or -1) > 0,
        'stress_month_block_lower_positive': (stress['monthly_log_mean_lower_95'] or -1) > 0,
        'stress_close_drawdown_under_25_percent': stress['max_close_drawdown'] < .25,
        'base_daily_low_drawdown_bound_under_30_percent': base['max_daily_low_drawdown_bound'] < .30,
        'at_least_60_percent_calendar_years_positive': sum(v>0 for v in base['year_returns'].values()) >= .6*len(base['year_returns']),
        'cash_lot_reconciliation': all(abs(x['reconciliation_error']) < 1e-6 for x in (base,stress,carry)),
    }
    excess = base.get('paired_excess_monthly_log_lower_95')
    return {'checks': checks, 'historical_profit_qualified': all(checks.values()),
            'benchmark_relative_evidence': excess is not None and excess > 0,
            'forward_execution_validated': False, 'live_execution_enabled': False,
            'scope': 'Fixed rule historical simulation, reused-price research; not an actual-account profitability guarantee.'}
