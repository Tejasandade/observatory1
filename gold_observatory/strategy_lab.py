"""Offline, causal multi-expert research. Never imported by the live engine.

Final stored OHLC is development data, not historical order-book execution.
Each expert and selector owns one independent, non-overlapping paper portfolio.
No fit sees an outcome that crosses its training boundary. No broker adapter.
"""
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass
import math
from statistics import NormalDist

VERSION = 'multi-expert-walkforward-v1'
FAMILIES = ('trend', 'breakout', 'range_reversion', 'failed_break',
            'volatility_expansion', 'trend_pullback')
REGIMES = ('trend_normal', 'trend_high', 'range_normal', 'range_high')
PARAMETERS = {
    'lookbacks': [20, 60], 'holding_bars': [4, 12], 'atr_bars': 20,
    'stop_atr': 1.5, 'target_r': 2., 'maximum_cost_risk': .25,
    'regime_lookback': 60, 'trend_efficiency': .35,
    'high_volatility_ratio': 1.5, 'initial_fraction': .4, 'folds': 8,
    'training_bars': 12000, 'training_minimum_global': 40,
    'training_minimum_regime': 20, 'selection_se_penalty': 2.5,
    'minimum_review_trades': 100, 'minimum_review_weeks': 20,
    'minimum_positive_folds': 6, 'maximum_review_drawdown_r': 10.,
}
SCENARIOS = {
    'base': {'cost_multiplier': 1., 'latency_bars': 0, 'funding_bps_8h': 0.},
    'double_cost': {'cost_multiplier': 2., 'latency_bars': 0, 'funding_bps_8h': 0.},
    'delay_funding': {'cost_multiplier': 1., 'latency_bars': 1, 'funding_bps_8h': 5.},
}
WEEK_US = 7 * 86400_000_000


@dataclass(frozen=True)
class Expert:
    family: str
    lookback: int
    holding: int

    @property
    def id(self):
        return f'{self.family}-l{self.lookback}-h{self.holding}'


EXPERTS = tuple(Expert(f, l, h) for f in FAMILIES
                for l in PARAMETERS['lookbacks'] for h in PARAMETERS['holding_bars'])


def validate_bars(bars):
    previous = None
    for b in bars:
        values = [b[k] for k in ('open', 'high', 'low', 'close')]
        if (not all(math.isfinite(x) and x > 0 for x in values)
                or not b['low'] <= min(b['open'], b['close']) <= max(b['open'], b['close']) <= b['high']
                or b['end_us'] <= b['start_us']
                or (previous is not None and b['start_us'] < previous)):
            raise ValueError('Invalid, overlapping or unordered bars')
        previous = b['end_us']


def contexts(bars):
    """Bounded closed-only features; each window resets at a missing interval.

    ATR and comparison bands exclude the signal candle. OHLC volume is venue
    total, never labelled buy/sell flow. Higher-scale context here means 60
    completed native candles, not an assumed independent higher-frame vote.
    """
    validate_bars(bars)
    output = []
    history, ranges = deque(maxlen=61), deque(maxlen=80)
    previous = None
    for b in bars:
        if previous and b['start_us'] != previous['end_us']:
            history.clear(); ranges.clear(); previous = None
        row = None
        if len(history) >= 60 and len(ranges) >= 60:
            h = list(history)
            atr = sum(list(ranges)[-20:]) / 20
            old_atr = sum(list(ranges)[-60:]) / 60
            walk = sum(abs(y['close'] - x['close']) for x, y in zip(h[-60:], h[-59:]))
            eff = abs(b['close'] - h[-60]['close']) / (walk + abs(b['close'] - h[-1]['close']) or 1.)
            trend = eff >= PARAMETERS['trend_efficiency']
            high = atr > PARAMETERS['high_volatility_ratio'] * old_atr
            row = {'atr': atr, 'regime': ('trend' if trend else 'range') + ('_high' if high else '_normal'),
                   'body': abs(b['close'] - b['open']) / (b['high'] - b['low'] or 1.),
                   'range_atr': (b['high'] - b['low']) / atr if atr else 0.,
                   'location': (b['close'] - b['low']) / (b['high'] - b['low'] or 1.),
                   'return': b['close'] - h[-1]['close'], 'windows': {}}
            for length in PARAMETERS['lookbacks']:
                window = h[-length:]
                mean = sum(x['close'] for x in window) / length
                sd = math.sqrt(sum((x['close'] - mean) ** 2 for x in window) / length)
                distance = sum(abs(y['close'] - x['close']) for x, y in zip(window, window[1:]))
                change = b['close'] - window[0]['close']
                efficiency = abs(change) / (distance + abs(b['close'] - window[-1]['close']) or 1.)
                row['windows'][length] = {
                    'upper': max(x['high'] for x in window), 'lower': min(x['low'] for x in window),
                    'z': (b['close'] - mean) / sd if sd else 0., 'change_atr': change / atr if atr else 0.,
                    'efficiency': efficiency,
                }
        output.append(row)
        tr = max(b['high'] - b['low'], abs(b['high'] - previous['close']), abs(b['low'] - previous['close'])) if previous else b['high'] - b['low']
        history.append(b); ranges.append(tr); previous = b
    return output


def signal(expert, b, ctx):
    if not ctx or ctx['atr'] <= 0:
        return 0
    w = ctx['windows'][expert.lookback]
    direction = 1 if w['change_atr'] > 0 else -1
    if expert.family == 'trend':
        return direction if w['efficiency'] >= .35 and abs(w['change_atr']) >= 2 else 0
    if expert.family == 'breakout':
        return 1 if b['close'] > w['upper'] else -1 if b['close'] < w['lower'] else 0
    if expert.family == 'range_reversion':
        return (-1 if w['z'] > 0 else 1) if w['efficiency'] < .35 and abs(w['z']) >= 1.5 else 0
    if expert.family == 'failed_break':
        short = b['high'] > w['upper'] and b['close'] < w['upper'] and ctx['location'] < .5
        long = b['low'] < w['lower'] and b['close'] > w['lower'] and ctx['location'] > .5
        return 1 if long and not short else -1 if short and not long else 0
    if expert.family == 'volatility_expansion':
        return (1 if b['close'] > b['open'] else -1) if ctx['range_atr'] >= 1.5 and ctx['body'] >= .6 and ((b['close'] - b['open']) * direction > 0) else 0
    if expert.family == 'trend_pullback':
        return direction if w['efficiency'] >= .25 and abs(w['change_atr']) >= 2 and ctx['return'] * direction < 0 else 0
    raise ValueError('Unknown expert')


def adverse_grid(price, tick, side):
    return (math.ceil(price / tick - 1e-9) if side > 0 else math.floor(price / tick + 1e-9)) * tick


def costs_at(entry, raw_exit, elapsed_us, cost, scenario):
    """USD quoted per unit. Current fee scenario, NOT historical fee attestation.

    Existing fixed round-trip allowance is a floor. Percentage fees include
    declared GST and both notional legs. Spread/slippage are separate, adverse.
    Adverse funding stress charges each commenced 8h block (not observed rates).
    """
    m = scenario['cost_multiplier']
    fees = max(cost['costs'], (entry + raw_exit) * cost['fee_per_side']) * m
    funding = max(1, math.ceil(elapsed_us / (8 * 3600_000_000))) * scenario['funding_bps_8h'] / 10000 * entry
    return fees + funding


def path(bars, ctxs, index, expert, side, cost, scenario, end):
    """Signal at close; next-open fill, optional extra bar of latency.

    Admission checks use only that opening price and frozen signal features.
    Both-barrier candles remain unknown and also carry a conservative -1R
    sensitivity. A gap is unknown; an opening stop gap gets its worse open fill.
    """
    latency = scenario['latency_bars']
    j = index + 1 + latency
    if j >= end or any(bars[k]['end_us'] != bars[k + 1]['start_us'] for k in range(index, j)):
        return None, 'entry_gap_or_boundary'
    atr = ctxs[index]['atr']; tick = cost['tick']; m = scenario['cost_multiplier']
    friction = (cost['spread'] / 2 + cost['slippage']) * m
    raw_entry = bars[j]['open']
    entry = adverse_grid(raw_entry + side * friction, tick, side)
    risk = math.ceil(PARAMETERS['stop_atr'] * atr / tick) * tick
    fees_estimate = costs_at(entry, entry, expert.holding * (bars[j]['end_us'] - bars[j]['start_us']), cost, scenario)
    if risk < 3 * tick or (fees_estimate + 2 * friction) / risk > PARAMETERS['maximum_cost_risk']:
        return None, 'cost_to_risk'
    stop, target = entry - side * risk, entry + side * PARAMETERS['target_r'] * risk
    denominator = risk + fees_estimate + friction + tick
    last = j + expert.holding - 1
    common = {'expert': expert.id, 'family': expert.family, 'side': side, 'signal_index': index,
              'entry_index': j, 'signal_us': bars[index]['end_us'], 'entry_us': bars[j]['start_us'],
              'entry': entry, 'stop': stop, 'target': target, 'risk': risk,
              'regime': ctxs[index]['regime'], 'denominator': denominator}
    for k in range(j, min(last + 1, end)):
        b = bars[k]
        # State becomes unknown when the next observation exposes a missing bar.
        if k > j and bars[k - 1]['end_us'] != b['start_us']:
            return {**common, 'exit_index': k, 'exit_us': b['end_us'], 'outcome': 'unknown_gap',
                    'net_r': None, 'conservative_r': -1., 'gross_r': None}, None
        op, hi, lo = b['open'], b['high'], b['low']
        stop_open = op <= stop if side > 0 else op >= stop
        target_open = op >= target if side > 0 else op <= target
        stop_hit = lo <= stop if side > 0 else hi >= stop
        target_hit = hi >= target if side > 0 else lo <= target
        raw_exit = outcome = None
        if stop_open:
            raw_exit, outcome = op, 'stop_gap' if k > j else 'stopped'
        elif target_open:
            raw_exit, outcome = target, 'target'
        elif stop_hit and target_hit:
            return {**common, 'exit_index': k, 'exit_us': b['end_us'], 'outcome': 'unknown_order',
                    'net_r': None, 'conservative_r': -1., 'gross_r': None}, None
        elif stop_hit:
            raw_exit, outcome = stop, 'stopped'
        elif target_hit:
            raw_exit, outcome = target, 'target'
        elif k == last:
            raw_exit, outcome = b['close'], 'time_exit'
        if raw_exit is not None:
            exit_ = adverse_grid(raw_exit - side * friction, tick, -side)
            fees = costs_at(entry, raw_exit, b['end_us'] - bars[j]['start_us'], cost, scenario)
            net = ((exit_ - entry) * side - fees) / denominator
            return {**common, 'exit_index': k, 'exit_us': b['end_us'], 'outcome': outcome,
                    'exit': exit_, 'fees_and_funding': fees, 'net_r': net, 'conservative_r': net,
                    'gross_r': ((raw_exit - raw_entry) * side) / denominator}, None
    # Fold/sample ends cannot turn an unfinished trade into a known win/loss.
    k = end - 1
    return {**common, 'exit_index': k, 'exit_us': bars[k]['end_us'], 'outcome': 'unknown_boundary',
            'net_r': None, 'conservative_r': -1., 'gross_r': None}, None


def simulate(bars, ctxs, cost, scenario, choose, start=60, end=None):
    end = len(bars) if end is None else end
    rows, skipped = [], Counter()
    i = max(60, start)
    while i < end - 1:
        ctx = ctxs[i]
        expert = choose(i, ctx) if ctx else None
        side = signal(expert, bars[i], ctx) if expert else 0
        if not side:
            i += 1; continue
        row, reason = path(bars, ctxs, i, expert, side, cost, scenario, end)
        if row is None:
            skipped[reason] += 1; i += 1
        else:
            rows.append(row)
            # Closing the trade is only known at this bar's close. A new
            # decision may then be made at that close, never earlier.
            i = max(i + 1, row['exit_index'])
    return rows, dict(skipped)


def summary(rows, trials=1):
    known = [r for r in rows if r['net_r'] is not None]
    cons = [r['conservative_r'] for r in rows]
    equity = peak = dd = 0.
    for r in sorted(rows, key=lambda r: (r['exit_us'], r['entry_us'])):
        equity += r['conservative_r']; peak = max(peak, equity); dd = max(dd, peak - equity)
    total = sum(cons); n = len(rows)
    weekly = defaultdict(lambda: [0., 0])
    for r in rows:
        # Cluster correlated paths within a UTC-aligned seven-day block.
        group = weekly[r['entry_us'] // WEEK_US]
        group[0] += r['conservative_r']; group[1] += 1
    mean = total / n if n else None
    se = None
    if len(weekly) > 1 and n:
        se = math.sqrt(len(weekly) / (len(weekly) - 1) * sum((s - mean * count) ** 2 for s, count in weekly.values())) / n
    critical = NormalDist().inv_cdf(1 - .05 / max(1, trials))
    gains = sum(max(0, x) for x in cons); loss = -sum(min(0, x) for x in cons)
    return {'admitted': n, 'resolved': len(known), 'unknown': n - len(known),
            'resolution_coverage': len(known) / n if n else None,
            'resolved_win_rate': sum(r['net_r'] > 0 for r in known) / len(known) if known else None,
            'resolved_mean_net_r': sum(r['net_r'] for r in known) / len(known) if known else None,
            'conservative_mean_net_r': mean, 'conservative_sum_net_r': total,
            'conservative_max_drawdown_r': dd, 'conservative_profit_factor': gains / loss if loss else None,
            'utc_week_blocks': len(weekly), 'clustered_se': se,
            'approximate_adjusted_lower_mean_r': mean - critical * se if se is not None else None,
            'multiplicity_trials': trials, 'critical_value': critical,
            'bound_basis': 'Approximate normal week-cluster bound; unknowns charged -1R. Not a validation certificate.',
            'outcomes': dict(Counter(r['outcome'] for r in rows))}


def eligible_training(rows, bars, start, boundary):
    """Purge crossing outcomes and embargo the last closed training candle."""
    return [r for r in rows if r['entry_index'] >= start and r['exit_index'] < boundary - 1
            and r['exit_us'] < bars[boundary - 1]['start_us']]


def select(expert_rows, regime=None):
    scores = []
    minimum = PARAMETERS['training_minimum_regime' if regime else 'training_minimum_global']
    for expert in EXPERTS:
        rows = [r for r in expert_rows[expert.id] if regime is None or r['regime'] == regime]
        if len(rows) < minimum:
            continue
        m = summary(rows)
        # Week clustering handles serial dependence more conservatively than
        # counting every correlated candle/trade as an independent observation.
        if m['utc_week_blocks'] < 4 or m['clustered_se'] is None:
            continue
        score = m['conservative_mean_net_r'] - PARAMETERS['selection_se_penalty'] * m['clustered_se']
        if score > 0:
            scores.append((score, expert.id, expert))
    return max(scores, default=(None, None, None), key=lambda x: (x[0], x[1]))


def boundaries(n):
    first = int(n * PARAMETERS['initial_fraction'])
    return [first + (n - first) * i // PARAMETERS['folds'] for i in range(PARAMETERS['folds'] + 1)]


def study_cohort(bars, cost, scenario, trials=324):
    ctxs = contexts(bars)
    cuts = boundaries(len(bars)); first = cuts[0]
    expert_paths, skips = {}, {}
    for expert in EXPERTS:
        rows, skips[expert.id] = simulate(bars, ctxs, cost, scenario, lambda i, c, e=expert: e)
        # Training needs only causal timestamps, regime and realized score.
        # Retaining a second full audit copy for every expert wastes laptop RAM.
        fields = ('entry_index', 'exit_index', 'entry_us', 'exit_us', 'regime',
                  'net_r', 'conservative_r', 'outcome')
        expert_paths[expert.id] = [{k: r[k] for k in fields} for r in rows]
        del rows
    outputs = {e.id: [] for e in EXPERTS}
    outputs.update({'static_selected': [], 'rolling_selected': [], 'regime_selected': []})
    records = []
    initial_rows = {k: eligible_training(v, bars, 0, first) for k, v in expert_paths.items()}
    static_score, static_id, static_expert = select(initial_rows)
    for fold, (left, right) in enumerate(zip(cuts, cuts[1:])):
        start = max(0, left - PARAMETERS['training_bars'])
        train = {k: eligible_training(v, bars, start, left) for k, v in expert_paths.items()}
        global_score, global_id, global_expert = select(train)
        by_regime = {r: select(train, r) for r in REGIMES}
        mapping = {r: triple[2] for r, triple in by_regime.items()}
        choices = {e.id: (lambda i, c, e=e: e) for e in EXPERTS}
        choices['static_selected'] = lambda i, c, e=static_expert: e
        choices['rolling_selected'] = lambda i, c, e=global_expert: e
        choices['regime_selected'] = lambda i, c, m=mapping: m[c['regime']]
        result = {}
        for name, choose in choices.items():
            rows, denied = simulate(bars, ctxs, cost, scenario, choose, left + 1, right)
            # Complete, independent portfolios, not selected subsets of other
            # portfolios. Unknown boundary paths are counted conservatively.
            outputs[name].extend([{**r, 'fold': fold} for r in rows])
            result[name] = {'summary': summary(rows, trials), 'skips': denied}
        records.append({'fold': fold, 'train_start_us': bars[start]['start_us'],
                        'training_outcomes_before_us': bars[left - 1]['start_us'],
                        'test_start_us': bars[left + 1]['start_us'], 'test_end_us': bars[right - 1]['end_us'],
                        'global_choice': global_id, 'global_training_score': global_score,
                        'regime_choices': {r: {'expert': v[1], 'training_score': v[0]} for r, v in by_regime.items()},
                        'models': result})
    models = {}
    for name, rows in outputs.items():
        models[name] = {'summary': summary(rows, trials),
                        'positive_folds': sum((f['models'][name]['summary']['conservative_sum_net_r'] > 0) for f in records),
                        'by_regime': {r: summary([x for x in rows if x['regime'] == r], trials) for r in REGIMES},
                        'by_side': {str(side): summary([x for x in rows if x['side'] == side], trials) for side in (1, -1)}}
    return {'bars': len(bars), 'gaps': sum(x['end_us'] != y['start_us'] for x, y in zip(bars, bars[1:])),
            'static_choice': static_id, 'static_training_score': static_score,
            'folds': records, 'models': models}, outputs


def review(base, stress, delayed):
    """An exploratory lead screen, explicitly never permission to trade."""
    m = base['summary']; reasons = []
    if m['resolved'] < PARAMETERS['minimum_review_trades']: reasons.append('Fewer than 100 resolved evaluation trades')
    if m['utc_week_blocks'] < PARAMETERS['minimum_review_weeks']: reasons.append('Fewer than 20 evaluation week blocks')
    if (m['resolution_coverage'] or 0) < .95: reasons.append('Resolution coverage below 95%')
    if (m['approximate_adjusted_lower_mean_r'] or 0) <= 0: reasons.append('Adjusted week-cluster lower bound is not positive')
    if base['positive_folds'] < PARAMETERS['minimum_positive_folds']: reasons.append('Fewer than six positive evaluation folds')
    if m['conservative_max_drawdown_r'] > PARAMETERS['maximum_review_drawdown_r']: reasons.append('Conservative drawdown exceeds 10R')
    if (stress['summary']['conservative_mean_net_r'] or 0) <= 0: reasons.append('Double-cost rerun is not positive')
    if (delayed['summary']['conservative_mean_net_r'] or 0) <= 0: reasons.append('Delay and adverse-funding rerun is not positive')
    return {'exploratory_screen_passed': not reasons, 'reasons': reasons,
            'promotion_allowed': False, 'reliability_established': False}


def specification():
    return {'version': VERSION, 'parameters': PARAMETERS, 'scenarios': SCENARIOS,
            'experts': [asdict(e) | {'id': e.id} for e in EXPERTS],
            'selectors': ['static_selected', 'rolling_selected', 'regime_selected'],
            'scope': 'Exploratory frozen final-revision history already exposed to prior research; eight causal chronological evaluation folds',
            'execution_enabled': False, 'promotion_allowed': False}
