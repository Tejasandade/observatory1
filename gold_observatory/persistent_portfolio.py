"""Persistent, cost-aware multi-speed portfolio research. No broker access.

This studies a different economic contract from repeated stop/target entries:
hold exposure through a move, pay fees on turnover, and scale ex ante risk.
Funding debits below are explicit sensitivities, never verified cash payments.
"""
from bisect import bisect_right
from collections import defaultdict
import math
from statistics import NormalDist

HOUR = 3600_000_000
DAY = 24 * HOUR
MARKETS = ('delta:PAXGUSD', 'delta:BTCUSD')
VERSION = 'persistent-risk-portfolio-v1'
SETTINGS = {'initial_equity_usd': 10000., 'target_annual_volatility': .15,
            'annual_hours': 8760, 'minimum_annual_volatility': .05,
            'maximum_asset_weight': .5, 'maximum_gross_weight': 1.,
            'rebalance_weight_buffer': .05, 'minimum_forecast': .15,
            'circuit_drawdown': .10, 'cooldown_hours': 7 * 24,
            'risk_window_hours': 168, 'momentum_hours': [48, 168, 504]}
POLICIES = ('trend_daily', 'trend_6h', 'adaptive_daily', 'funding_guard_daily',
            'vol_long_control', 'vol_short_control', 'cash_control')
SCENARIOS = {
    'rate_debit': {'fee_multiplier': 1., 'delay_hours': 0, 'funding': 'debit_only', 'all_four_hours': False},
    'double_cost_delay': {'fee_multiplier': 2., 'delay_hours': 1, 'funding': 'debit_only', 'all_four_hours': True},
    'adverse_carry': {'fee_multiplier': 1., 'delay_hours': 0, 'funding': 'adverse_annual', 'annual_rate': .1095},
    'no_funding_diagnostic': {'fee_multiplier': 1., 'delay_hours': 0, 'funding': 'none'},
}


def std(values):
    if len(values) < 2: return 0.
    mean = sum(values) / len(values)
    return math.sqrt(sum((x - mean) ** 2 for x in values) / (len(values) - 1))


def clip(x, lo=-1., hi=1.):
    return min(hi, max(lo, x))


def context(bars):
    """Features at the completed hourly close, with exact contiguous context."""
    result = {}; returns = []; closes = []; previous = None
    for b in bars:
        if (b['end_us'] - b['start_us'] != HOUR or b['start_us'] % HOUR
                or not 0 < b['low'] <= min(b['open'], b['close']) <= max(b['open'], b['close']) <= b['high']):
            raise ValueError('Invalid native hourly price input')
        if previous and b['start_us'] < previous['end_us']: raise ValueError('Unordered hourly prices')
        if previous and b['start_us'] != previous['end_us']:
            returns.clear(); closes.clear(); previous = None
        if previous: returns.append(math.log(b['close'] / previous['close']))
        closes.append(b['close'])
        if len(closes) > 504 and len(returns) >= 168:
            sigma = max(std(returns[-168:]), SETTINGS['minimum_annual_volatility'] / math.sqrt(8760))
            signals = [clip(math.log(closes[-1] / closes[-1 - n]) / (sigma * math.sqrt(n))) for n in SETTINGS['momentum_hours']]
            result[b['end_us']] = {'sigma_hour': sigma, 'vol_annual': sigma * math.sqrt(8760),
                'trend': sum(signals) / 3, 'fast': signals[0], 'slow': signals[-1],
                'returns': tuple(returns[-168:]), 'price': b['close']}
        if len(closes) > 505: closes.pop(0)
        if len(returns) > 168: returns.pop(0)
        previous = b
    return result


def desired_weights(policy, contexts, products, rates):
    if policy not in POLICIES: raise ValueError('Unknown persistent policy')
    forecasts = {}; weights = {}
    for market in MARKETS:
        c = contexts[market]
        if policy == 'cash_control': f = 0.
        elif policy == 'vol_long_control': f = 1.
        elif policy == 'vol_short_control': f = -1.
        elif policy == 'adaptive_daily':
            strength = abs(c['slow'])
            f = strength * c['trend'] + (1 - strength) * (-c['fast'])
        else: f = c['trend']
        if abs(f) < SETTINGS['minimum_forecast']: f = 0.
        if policy == 'funding_guard_daily' and f:
            interval = products[market]['interval_hours']
            rate = rates.get(market)
            if rate is None: f = 0.
            else:
                adverse = max(0., math.copysign(1., f) * rate / 100) * 24 / interval
                hypothetical_move = abs(f) * c['sigma_hour'] * math.sqrt(24)
                if adverse > .25 * hypothetical_move: f = 0.
        forecasts[market] = f
        weights[market] = clip(f * SETTINGS['target_annual_volatility'] / c['vol_annual'] / math.sqrt(2), -.5, .5)
    a, b = (contexts[m]['returns'] for m in MARKETS)
    am, bm = sum(a) / len(a), sum(b) / len(b)
    den = math.sqrt(sum((x - am) ** 2 for x in a) * sum((x - bm) ** 2 for x in b))
    rho = clip(sum((x - am) * (y - bm) for x, y in zip(a, b)) / den) if den else 0.
    va, vb = (contexts[m]['vol_annual'] for m in MARKETS)
    wa, wb = (weights[m] for m in MARKETS)
    portfolio_vol = math.sqrt(max(0., wa * wa * va * va + wb * wb * vb * vb + 2 * wa * wb * va * vb * rho))
    scale = min(1., SETTINGS['target_annual_volatility'] / portfolio_vol) if portfolio_vol else 1.
    gross = sum(abs(x) for x in weights.values())
    if gross > SETTINGS['maximum_gross_weight']: scale = min(scale, 1 / gross)
    return {m: w * scale for m, w in weights.items()}, forecasts, rho


class Account:
    """One derivative account; weighted-entry lots reconcile to cash equity.

    Fees on opening, partial reductions and reversals are allocated once.
    Execution friction enters fill price, not a second duplicate fee debit.
    """
    def __init__(self, products, scenario):
        self.equity = SETTINGS['initial_equity_usd']; self.products = products; self.scenario = scenario
        self.q = {m: 0. for m in MARKETS}; self.lots = {}; self.events = []; self.closed = []
        self.fees = 0.; self.friction = 0.; self.funding_debits = 0.; self.turnover = 0.

    def mark(self, prices, previous):
        self.equity += sum(self.q[m] * (prices[m] - previous[m]) for m in MARKETS)

    def order(self, market, target, mid, stamp, reason):
        old = self.q[market]; delta = target - old
        if abs(delta) < 1e-12: return
        product = self.products[market]; mul = self.scenario['fee_multiplier']
        direction = 1 if delta > 0 else -1
        friction = (product['spread'] / 2 + product['slippage']) * mul
        tick = product['tick']
        fill = (math.ceil((mid + friction) / tick - 1e-9) if direction > 0 else math.floor((mid - friction) / tick + 1e-9)) * tick
        fee = abs(delta) * fill * product['taker_rate'] * 1.18 * mul
        execution_cost = delta * (fill - mid)
        self.equity -= fee + execution_cost
        self.fees += fee; self.friction += execution_cost; self.turnover += abs(delta) * mid
        same = old == 0 or old * delta > 0
        if same:
            lot = self.lots.get(market)
            if lot:
                lot['average'] = (lot['average'] * abs(old) + fill * abs(delta)) / abs(target)
                lot['fees'] += fee
            else: self.lots[market] = {'entry_us': stamp, 'average': fill, 'fees': fee, 'funding': 0.}
        else:
            lot = self.lots[market]; closing = min(abs(old), abs(delta)); fraction = closing / abs(old)
            exit_fee = fee * closing / abs(delta)
            entry_fee = lot['fees'] * fraction; funding = lot['funding'] * fraction
            gross = closing * (fill - lot['average']) * (1 if old > 0 else -1)
            self.closed.append({'market': market, 'entry_us': lot['entry_us'], 'exit_us': stamp,
                'side': 1 if old > 0 else -1, 'quantity': closing, 'entry': lot['average'], 'exit': fill,
                'gross_pnl': gross, 'entry_fee': entry_fee, 'exit_fee': exit_fee, 'funding_debit': funding,
                'net_pnl': gross - entry_fee - exit_fee - funding, 'reason': reason})
            if old * target > 0:
                lot['fees'] -= entry_fee; lot['funding'] -= funding
            else:
                self.lots.pop(market)
                if abs(target) > 1e-12:
                    self.lots[market] = {'entry_us': stamp, 'average': fill, 'fees': fee - exit_fee, 'funding': 0.}
        self.q[market] = target
        self.events.append({'market': market, 'time_us': stamp, 'quantity_before': old, 'quantity_after': target,
                            'fill': fill, 'fee': fee, 'friction': execution_cost, 'reason': reason})

    def fund(self, market, price, rate, stamp):
        mode = self.scenario['funding']; q = self.q[market]
        if not q or mode == 'none': return 0.
        if mode == 'adverse_annual': debit = abs(q) * price * self.scenario['annual_rate'] / 8760
        else:
            interval = 4 if self.scenario.get('all_four_hours') else self.products[market]['interval_hours']
            if stamp % (interval * HOUR): return 0.
            if rate is None: raise ValueError('Missing rate at modeled funding debit')
            debit = abs(q) * price * max(0., (1 if q > 0 else -1) * rate / 100)
        self.equity -= debit; self.funding_debits += debit; self.lots[market]['funding'] += debit
        return debit


def round_quantity(q, step):
    return math.copysign(math.floor(abs(q) / step + 1e-9) * step, q) if q else 0.


def simulate(datasets, funding, products, policy, scenario, start, end):
    indexed = {m: {r['start_us']: r for r in datasets[m]} for m in MARKETS}
    features = {m: context(datasets[m]) for m in MARKETS}
    rates = {m: {r['end_us']: r['close'] for r in funding[m]} for m in MARKETS}
    account = Account(products, scenario); history = []; decisions = []; gaps = []
    peak = account.equity; cooldown = 0; pending = []; previous = None
    latest_rates = {m: None for m in MARKETS}; last_close = None
    rebalance = 6 if policy == 'trend_6h' else 24
    first = min(min(v) for v in indexed.values())
    for stamp in range(first, end, HOUR):
        rows = {m: indexed[m].get(stamp) for m in MARKETS}
        if any(v is None for v in rows.values()):
            if stamp >= start: gaps.append(stamp)
            pending.clear(); previous = None; continue
        close_time = stamp + HOUR
        opens = {m: rows[m]['open'] for m in MARKETS}; closes = {m: rows[m]['close'] for m in MARKETS}
        active = stamp >= start
        if active:
            if previous is None and any(account.q.values()):
                # Unknown gap path invalidates the experiment; observed next
                # open can close the paper quantity, never invent an old stop.
                if last_close is not None: account.mark(opens, last_close)
                for m in MARKETS: account.order(m, 0., opens[m], stamp, 'unknown_gap_close')
            elif previous is not None: account.mark(opens, previous)
            ready = [x for x in pending if x['execute_us'] <= stamp]
            pending = [x for x in pending if x['execute_us'] > stamp]
            if ready:
                decision = ready[-1]
                for m in MARKETS:
                    cap = .5 * account.equity / opens[m]
                    quantity = round_quantity(clip(decision['quantity'][m], -cap, cap), products[m]['contract_value'])
                    account.order(m, quantity, opens[m], stamp, decision['reason'])
            opening_equity = account.equity
            worst_equity = opening_equity + sum(account.q[m] * ((rows[m]['low'] if account.q[m] >= 0 else rows[m]['high']) - opens[m]) for m in MARKETS)
            account.mark(closes, opens)
            for m in MARKETS:
                # Rate candle ending now is only a modeled outcome debit. It
                # never enters the earlier decision that created this exposure.
                latest_rates[m] = rates[m].get(close_time)
                account.fund(m, closes[m], latest_rates[m], close_time)
            if account.equity <= 0: raise ValueError('Modeled account insolvent')
            peak = max(peak, account.equity)
            if account.equity <= peak * (1 - SETTINGS['circuit_drawdown']):
                cooldown = close_time + SETTINGS['cooldown_hours'] * HOUR
                pending = [{'execute_us': close_time, 'quantity': {m: 0. for m in MARKETS}, 'reason': 'risk_circuit'}]
                decisions.append({'decision_us': close_time, 'reason': 'risk_circuit', 'weights': {m: 0. for m in MARKETS}})
                # Reset the reference after a cooldown, rather than pinning the
                # account forever to an old all-time high.
                peak = account.equity
            gross = sum(abs(account.q[m] * closes[m]) for m in MARKETS) / account.equity
            history.append({'end_us': close_time, 'equity': account.equity,
                'conservative_intrahour_equity_bound': min(worst_equity, account.equity),
                'gross_weight': gross, 'quantity': dict(account.q)})
            last_close = closes
        else:
            for m in MARKETS: latest_rates[m] = rates[m].get(close_time)
        previous = closes
        if close_time < start or close_time >= end or close_time % (rebalance * HOUR): continue
        c = {m: features[m].get(close_time) for m in MARKETS}
        if any(v is None for v in c.values()): continue
        if close_time < cooldown: continue
        # Conservative one-hour reference lag for the decision. Same-hour
        # rate candles are only used as explicitly modeled outcome debits.
        decision_rates = {m: rates[m].get(close_time - HOUR) for m in MARKETS}
        weights, forecast, rho = desired_weights(policy, c, products, decision_rates)
        quantities = {}
        for m in MARKETS:
            old_weight = account.q[m] * closes[m] / account.equity
            if abs(weights[m] - old_weight) < SETTINGS['rebalance_weight_buffer']:
                quantities[m] = account.q[m]
            else:
                quantities[m] = round_quantity(weights[m] * account.equity / closes[m], products[m]['contract_value'])
        decision = {'decision_us': close_time, 'execute_us': close_time + scenario['delay_hours'] * HOUR,
                    'quantity': quantities, 'weights': weights, 'forecast': forecast, 'correlation': rho,
                    'reason': 'scheduled_rebalance'}
        if decision['execute_us'] < end:
            pending.append(decision); decisions.append(decision)
    if last_close is None: raise ValueError('No eligible portfolio observations')
    # Predeclared terminal paper liquidation, with the same adverse fill/fees.
    for m in MARKETS: account.order(m, 0., last_close[m], end, 'predeclared_terminal_close')
    history[-1]['equity'] = account.equity
    history[-1]['conservative_intrahour_equity_bound'] = min(history[-1]['conservative_intrahour_equity_bound'], account.equity)
    reconciliation = account.equity - SETTINGS['initial_equity_usd'] - sum(r['net_pnl'] for r in account.closed)
    if not gaps and abs(reconciliation) > 1e-6:
        raise ValueError('Portfolio cash/lot reconciliation failed')
    return {'history': history, 'orders': account.events, 'closed_lots': account.closed, 'decisions': decisions,
        'equity': account.equity, 'fees': account.fees, 'friction': account.friction,
        'funding_debits': account.funding_debits, 'turnover': account.turnover,
        'gaps': gaps, 'cash_reconciliation_error': reconciliation}


def score(result, trials=28):
    daily = {}; previous = SETTINGS['initial_equity_usd']; peak = previous; dd = bound_dd = 0.
    exposure = 0.; months = defaultdict(list)
    from datetime import datetime, timezone
    for r in result['history']:
        peak = max(peak, r['equity']); dd = max(dd, 1 - r['equity'] / peak)
        bound_dd = max(bound_dd, 1 - r['conservative_intrahour_equity_bound'] / peak)
        exposure += r['gross_weight']
        if r['end_us'] % DAY == 0:
            ret = r['equity'] / previous - 1; previous = r['equity']
            day = r['end_us'] // DAY - 1; daily[day] = ret
            month = datetime.fromtimestamp(day * 86400, timezone.utc).strftime('%Y-%m')
            months[month].append(ret)
    values = list(daily.values()); mean = sum(values) / len(values) if values else None
    weeks = defaultdict(list)
    for day, ret in daily.items(): weeks[day // 7].append(ret)
    se = math.sqrt(len(weeks) / (len(weeks) - 1) * sum((sum(v) - mean * len(v)) ** 2 for v in weeks.values())) / len(values) if len(weeks) > 1 else None
    critical = NormalDist().inv_cdf(1 - .05 / trials)
    return {'days': len(values), 'final_equity': result['equity'],
        'net_return': result['equity'] / SETTINGS['initial_equity_usd'] - 1,
        'mean_daily_return': mean, 'approximate_adjusted_lower_daily_mean': mean - critical * se if se is not None else None,
        'realized_annualized_volatility': std(values) * math.sqrt(365),
        'sharpe_descriptive': mean / std(values) * math.sqrt(365) if values and std(values) else None,
        'max_close_drawdown': dd, 'max_intrahour_bound_drawdown': bound_dd,
        'fees_usd': result['fees'], 'friction_usd': result['friction'],
        'modeled_funding_debits_usd': result['funding_debits'], 'turnover_usd': result['turnover'],
        'order_events': len(result['orders']), 'closed_lot_events': len(result['closed_lots']),
        'average_gross_weight': exposure / len(result['history']), 'gaps': len(result['gaps']),
        'cash_reconciliation_error': result['cash_reconciliation_error'],
        'monthly_returns': {k: math.prod(1 + x for x in v) - 1 for k, v in months.items()},
        'utc_week_blocks': len(weeks), 'multiplicity_trials': trials,
        'basis': 'Modeled persistent derivative portfolio; current taker/GST fees, adverse execution, explicit unverified funding sensitivities; no funding credits.'}
