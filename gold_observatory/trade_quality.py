"""Closed-data trade-quality research contract. No runtime or broker integration.

The target is net return of a defined trade, not candle colour. Reference-rate
OHLC is predictive context, never a claim about realized funding payments.
"""
from bisect import bisect_right
from collections import Counter
import math

from .strategy_lab import Expert, contexts, path

VERSION = 'conditional-net-trade-v1'
FRAMES = {'5m': 300, '15m': 900, '1h': 3600}
MARKETS = ('delta:PAXGUSD', 'delta:BTCUSD')
START = '2026-03-01T00:00:00Z'
END = '2026-11-01T00:00:00Z'
CONTEXT_START = '2026-02-25T00:00:00Z'
FOLDS = ('2026-07-01T00:00:00Z', '2026-08-01T00:00:00Z',
         '2026-09-01T00:00:00Z', '2026-10-01T00:00:00Z', END)
PRICE_NAMES = ['side', 'asset_btc', 'frame_log_minutes', 'body_atr', 'range_atr',
    'upper_wick_atr', 'lower_wick_atr', 'close_location', 'volatility_ratio',
    'efficiency20', 'efficiency60', 'z20', 'z60', 'return1_atr', 'return3_atr',
    'return6_atr', 'return12_atr', 'return20_atr', 'return60_atr',
    'volume_log_ratio', 'cost_risk', 'hour_sin', 'hour_cos', 'week_sin', 'week_cos']
ECONOMIC_NAMES = ['basis_bps', 'basis_change1h_bps', 'basis_change6h_bps',
    'basis_mean24h_bps', 'basis_sd24h_bps', 'funding_rate_native',
    'funding_change6h_native', 'funding_mean24h_native', 'oi_log_change1h',
    'oi_log_change6h', 'oi_log_change24h', 'own_index_return1h_bps',
    'own_index_return6h_bps', 'own_index_return24h_bps', 'peer_index_return1h_bps',
    'peer_index_return6h_bps', 'peer_index_return24h_bps',
    'measured_peer_correlation72h', 'measured_peer_last_return_projection']
FEATURE_NAMES = PRICE_NAMES + ECONOMIC_NAMES
SETTINGS = {'holding_bars': 12, 'training_stride': 4, 'reference_lag_seconds': 60,
    'minimum_expected_net_r': .10, 'minimum_positive_return_probability': .40,
    'training_months': 3, 'calibration_days': 30, 'minimum_fit_rows': 500,
    'minimum_calibration_rows': 100, 'minimum_calibration_trades': 15,
    'minimum_calibration_week_blocks': 3, 'calibration_lower_mean_penalty': 1.64,
    'minimum_review_trades': 100, 'minimum_review_days': 60,
    'maximum_drawdown_r': 10, 'minimum_resolution_coverage': .95,
    'probability_bins': 10, 'maximum_ece': .08}
XGB_PARAMETERS = dict(n_estimators=120, max_depth=3, learning_rate=.035,
    min_child_weight=60, reg_lambda=30., reg_alpha=1., subsample=.8,
    colsample_bytree=1., max_bin=63, n_jobs=1, tree_method='hist', random_state=97)
MODEL_NAMES = ('price_xgb', 'economic_xgb', 'economic_blend')
EXPERT = Expert('net_trade', 20, SETTINGS['holding_bars'])
HOUR = 3600_000_000


class References:
    """Exact, lagged hourly observations; never forward-fill a missing period."""
    def __init__(self, feeds):
        self.feeds = feeds
        self.ends = {}
        self.cache = {}
        for market, groups in feeds.items():
            for name, rows in groups.items():
                stamps = []
                for b in rows:
                    if (b['end_us'] - b['start_us'] != HOUR or b['start_us'] % HOUR
                            or (stamps and b['end_us'] <= stamps[-1])
                            or not math.isfinite(b['close']) or (name != 'funding' and b['close'] <= 0)):
                        raise ValueError('Invalid reference input')
                    stamps.append(b['end_us'])
                self.ends[market, name] = stamps

    def window(self, market, name, cutoff, length):
        ends = self.ends[market, name]
        i = bisect_right(ends, cutoff - SETTINGS['reference_lag_seconds'] * 1_000_000)
        rows = self.feeds[market][name][max(0, i - length):i]
        expected = (cutoff - SETTINGS['reference_lag_seconds'] * 1_000_000) // HOUR * HOUR
        if (len(rows) != length or rows[-1]['end_us'] != expected
                or any(a['end_us'] != b['start_us'] for a, b in zip(rows, rows[1:]))):
            return None
        return rows

    def vector(self, market, cutoff):
        key = (market, (cutoff - SETTINGS['reference_lag_seconds'] * 1_000_000) // HOUR)
        if key in self.cache:
            return self.cache[key]
        own = {name: self.window(market, name, cutoff, 73) for name in ('index', 'mark', 'oi', 'funding')}
        peer = MARKETS[1] if market == MARKETS[0] else MARKETS[0]
        peer_rows = self.window(peer, 'index', cutoff, 73)
        if any(v is None for v in own.values()) or peer_rows is None:
            self.cache[key] = None
            return None
        index = [r['close'] for r in own['index']]
        mark = [r['close'] for r in own['mark']]
        oi = [r['close'] for r in own['oi']]
        funding = [r['close'] for r in own['funding']]
        other = [r['close'] for r in peer_rows]
        basis = [(m / v - 1) * 10000 for m, v in zip(mark, index)]
        mean = sum(basis[-24:]) / 24
        ret = lambda data, k: math.log(data[-1] / data[-1 - k]) * 10000
        a = [math.log(y / x) for x, y in zip(index, index[1:])]
        b = [math.log(y / x) for x, y in zip(other, other[1:])]
        am, bm = sum(a) / len(a), sum(b) / len(b)
        den = math.sqrt(sum((v - am) ** 2 for v in a) * sum((v - bm) ** 2 for v in b))
        rho = sum((x - am) * (y - bm) for x, y in zip(a, b)) / den if den else 0.
        values = [basis[-1], basis[-1] - basis[-2], basis[-1] - basis[-7], mean,
            math.sqrt(sum((v - mean) ** 2 for v in basis[-24:]) / 24),
            funding[-1], funding[-1] - funding[-7], sum(funding[-24:]) / 24,
            *[math.log(oi[-1] / oi[-1 - k]) for k in (1, 6, 24)],
            *[ret(index, k) for k in (1, 6, 24)], *[ret(other, k) for k in (1, 6, 24)],
            rho, rho * ret(other, 1)]
        if len(values) != len(ECONOMIC_NAMES) or not all(math.isfinite(v) for v in values):
            raise ValueError('Invalid economic vector')
        self.cache[key] = values
        return values


def price_vector(bars, ctxs, index, market, frame, side, cost):
    ctx = ctxs[index]
    if not ctx or index < 60 or ctx['atr'] <= 0:
        return None
    b = bars[index]; atr = ctx['atr']; close = b['close']
    previous = bars[index - 20:index]
    volumes = [r.get('volume') for r in previous]
    if any(v is None or not math.isfinite(v) or v < 0 for v in volumes) or b.get('volume') is None:
        return None
    mean_volume = sum(volumes) / 20
    angle = b['end_us'] / (86400_000_000) * 2 * math.pi
    # Signal risk and fee checks will be re-assessed at the modeled fill. This
    # predictor only uses decision-time prices, never that future opening price.
    fees = max(cost['costs'], 2 * close * cost['fee_per_side'])
    ranges = [max(bars[j]['high'] - bars[j]['low'],
                  abs(bars[j]['high'] - bars[j - 1]['close']) if j else 0.,
                  abs(bars[j]['low'] - bars[j - 1]['close']) if j else 0.)
              for j in range(index - 60, index)]
    old_atr = sum(ranges) / 60
    values = [float(side), float(market == 'delta:BTCUSD'), math.log(FRAMES[frame] / 60),
        (b['close'] - b['open']) / atr, (b['high'] - b['low']) / atr,
        (b['high'] - max(b['close'], b['open'])) / atr,
        (min(b['close'], b['open']) - b['low']) / atr,
        ctx['location'], atr / (old_atr or atr), ctx['windows'][20]['efficiency'],
        ctx['windows'][60]['efficiency'], ctx['windows'][20]['z'], ctx['windows'][60]['z'],
        *[(close - bars[index - k]['close']) / atr for k in (1, 3, 6, 12, 20, 60)],
        math.log1p(b['volume'] / (mean_volume or 1.)), fees / (1.5 * atr),
        math.sin(angle), math.cos(angle), math.sin(angle / 7), math.cos(angle / 7)]
    if len(values) != len(PRICE_NAMES) or not all(math.isfinite(v) for v in values):
        raise ValueError('Invalid price vector')
    # Robust clipping is fixed before the study, not fitted on test extremes.
    return [max(-100., min(100., v)) for v in values]


def build_examples(bars, market, frame, references, cost, scenario):
    """Actions at every completed bar; no indicator-rule gate chooses training labels.

    Only cost/availability guards apply. Both sides are counterfactual modeled
    alternatives, never counted as independent simultaneous portfolio trades.
    """
    ctxs = contexts(bars); rows = []; excluded = Counter()
    for i in range(60, len(bars) - 1):
        if ctxs[i] is None:
            excluded['price_gap_or_warmup'] += 1; continue
        economic = references.vector(market, bars[i]['end_us'])
        if economic is None:
            excluded['unavailable_reference_context'] += 1; continue
        for side in (1, -1):
            values = price_vector(bars, ctxs, i, market, frame, side, cost)
            if values is None:
                excluded['missing_price_volume_context'] += 1; continue
            trade, why = path(bars, ctxs, i, EXPERT, side, cost, scenario, len(bars))
            if trade is None:
                excluded[why] += 1
            rows.append({'index': i, 'side': side, 'event_us': bars[i]['end_us'],
                'features': values + economic, 'trade': trade})
    return rows, dict(excluded)


def fit_mask(records, lower, upper, stride=1):
    # Outcome-known boundary, not merely the entry date. Both alternatives at a
    # decision use the same stride; they do not become twice the sample weight.
    return [i for i, r in enumerate(records) if lower <= r['event_us'] < upper
            and r['trade'] is not None and r['trade']['exit_us'] < upper and r['trade']['net_r'] is not None
            and r['index'] % stride == 0]


def portfolio(records, expected, probability, lower, upper, *, admitted=True):
    """One position per cohort, chosen by net return before outcome inspection."""
    if len(records) != len(expected) or len(records) != len(probability):
        raise ValueError('Prediction alignment mismatch')
    options = {}
    for i, row in enumerate(records):
        if not lower <= row['event_us'] < upper:
            continue
        if row['trade'] is None:
            continue
        if row['trade']['entry_us'] >= upper:
            continue
        if not math.isfinite(float(expected[i])) or not 0 <= float(probability[i]) <= 1:
            continue
        if expected[i] < SETTINGS['minimum_expected_net_r'] or probability[i] < SETTINGS['minimum_positive_return_probability']:
            continue
        stamp = row['event_us']
        prior = options.get(stamp)
        if prior is None or (expected[i], probability[i], row['side']) > (expected[prior], probability[prior], records[prior]['side']):
            options[stamp] = i
    result = []; occupied_until = 0
    if not admitted: return result
    for stamp, index in sorted(options.items()):
        if stamp < occupied_until:
            continue
        row = records[index]; trade = dict(row['trade'])
        # Censor evaluation/calibration boundary; do not leak the following
        # month's observations into this month's outcome or admission state.
        if trade['exit_us'] >= upper:
            trade.update(outcome='unknown_boundary', net_r=None, conservative_r=-1., exit_us=upper)
        trade.update(predicted_net_r=float(expected[index]),
                     probability_positive_return=float(probability[index]))
        result.append(trade); occupied_until = trade['exit_us']
    return result


def probability_metrics(records, probabilities):
    pairs = [(r['trade']['net_r'] > 0, float(p)) for r, p in zip(records, probabilities)
             if r['trade'] is not None and r['trade']['net_r'] is not None]
    if not pairs: return {'count': 0, 'brier': None, 'ece': None}
    n = len(pairs)
    ece = 0.
    for bucket in range(SETTINGS['probability_bins']):
        selected = [(y, p) for y, p in pairs if min(SETTINGS['probability_bins'] - 1, int(p * SETTINGS['probability_bins'])) == bucket]
        if selected:
            ece += abs(sum(float(y) - p for y, p in selected)) / n
    return {'count': n, 'brier': sum((float(y) - p) ** 2 for y, p in pairs) / n,
            'ece': ece, 'positive_fraction': sum(float(y) for y, p in pairs) / n}
