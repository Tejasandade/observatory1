"""Causal closed-structure extension of the native candle model, research only.

Pivot levels enter state two CLOSED bars after the extreme. Prefix prices may
measure distance to those levels but cannot confirm a swing, break or gap.
Signed OHLC displacement is a price feature, never an execution-side estimate.
"""
import math

from .activity_candle_model import features as activity_features, FEATURE_NAMES as ACTIVITY_NAMES
from .activity_candle_model import MINUTE, CONTEXT

VERSION = 'native-closed-structure-v1'
NAMES = ('high_distance', 'low_distance', 'high_known', 'low_known',
         'break_direction', 'break_age', 'change_direction', 'change_age',
         'sweep_direction', 'sweep_age', 'bull_gap_distance', 'bull_gap_width',
         'bull_gap_present', 'bear_gap_distance', 'bear_gap_width', 'bear_gap_present',
         'range_location', 'range_valid', 'last_body', 'last_displacement')
FEATURE_NAMES = ACTIVITY_NAMES + [f'structure_{frame}m_{name}' for frame in (5, 15) for name in NAMES]


def aggregate(context, frame):
    period = frame * MINUTE
    groups = {}
    for row in context:
        start = int(row['start_us']) // period * period
        groups.setdefault(start, []).append(row)
    bars = []
    for start, rows in sorted(groups.items()):
        if len(rows) != frame or any(int(r['start_us']) != start+i*MINUTE or
                int(r['end_us']) != start+(i+1)*MINUTE for i, r in enumerate(rows)):
            continue
        traded = [r for r in rows if float(r['volume']) > 0] or rows
        bars.append(dict(start_us=start, end_us=start+period,
            open=float(traded[0]['open']), close=float(traded[-1]['close']),
            high=max(float(r['high']) for r in traded), low=min(float(r['low']) for r in traded)))
    return bars


def closed_state(bars):
    """State includes only information confirmed by the last input close."""
    high = low = None
    broken_high = broken_low = swept_high = swept_low = None
    direction = change = sweep = 0
    break_at = change_at = sweep_at = None
    bull = []; bear = []; ranges = []; displacement = 0.
    previous_end = None
    for j, bar in enumerate(bars):
        if previous_end is not None and previous_end != bar['start_us']:
            raise ValueError('Structure bars must be contiguous')
        previous_end = bar['end_us']
        if j >= 4:
            pivot = bars[j-2]
            # An equal plateau selects the last extreme; confirmation is j.
            if pivot['high'] >= max(b['high'] for b in bars[j-4:j-2]) and pivot['high'] > max(b['high'] for b in bars[j-1:j+1]):
                high = (j-2, pivot['high'])
            if pivot['low'] <= min(b['low'] for b in bars[j-4:j-2]) and pivot['low'] < min(b['low'] for b in bars[j-1:j+1]):
                low = (j-2, pivot['low'])
        if high and high[0] != broken_high and bar['close'] > high[1]:
            if direction == -1: change, change_at = 1, j
            direction, break_at, broken_high = 1, j, high[0]
        if low and low[0] != broken_low and bar['close'] < low[1]:
            if direction == 1: change, change_at = -1, j
            direction, break_at, broken_low = -1, j, low[0]
        if high and high[0] != swept_high and bar['high'] > high[1] and bar['close'] <= high[1]:
            sweep, sweep_at, swept_high = -1, j, high[0]
        if low and low[0] != swept_low and bar['low'] < low[1] and bar['close'] >= low[1]:
            # If both extremes sweep in one candle, no unobserved path is chosen.
            sweep = 0 if sweep_at == j else 1
            sweep_at, swept_low = j, low[0]
        bull = [(lo, hi) for lo, hi in bull if bar['low'] > lo]
        bear = [(lo, hi) for lo, hi in bear if bar['high'] < hi]
        if j >= 2:
            if bar['low'] > bars[j-2]['high']: bull.append((bars[j-2]['high'], bar['low']))
            if bar['high'] < bars[j-2]['low']: bear.append((bar['high'], bars[j-2]['low']))
        tr = max(bar['high']-bar['low'], abs(bar['high']-bars[j-1]['close']), abs(bar['low']-bars[j-1]['close'])) if j else bar['high']-bar['low']
        prior = ranges[-14:]
        body = bar['close']-bar['open']
        displacement = (1 if body > 0 else -1 if body < 0 else 0) if len(prior) >= 10 and tr >= 1.5*sum(prior)/len(prior) and abs(body) >= .6*(bar['high']-bar['low']) and tr > 0 else 0
        ranges.append(tr)
    return dict(high=high, low=low, direction=direction, break_at=break_at,
        change=change, change_at=change_at, sweep=sweep, sweep_at=sweep_at,
        bull=bull, bear=bear, displacement=displacement, bars=len(bars))


def vector(bars, mark, scale):
    state = closed_state(bars)
    def age(at): return min(1., (len(bars)-1-at)/48) if at is not None else 1.
    high, low = state['high'], state['low']
    def gap(values):
        if not values: return [0., 0., 0.]
        lo, hi = values[-1]
        return [(mark-(lo+hi)/2)/scale, (hi-lo)/scale, 1.]
    valid_range = high is not None and low is not None and high[1] > low[1]
    values = [(mark-high[1])/scale if high else 0., (mark-low[1])/scale if low else 0.,
        float(high is not None), float(low is not None), state['direction'], age(state['break_at']),
        state['change'], age(state['change_at']), state['sweep'], age(state['sweep_at']),
        *gap(state['bull']), *gap(state['bear']),
        (mark-low[1])/(high[1]-low[1])-.5 if valid_range else 0., float(valid_range),
        (bars[-1]['close']-bars[-1]['open'])/scale if bars else 0., state['displacement']]
    return [max(-100., min(100., v)) for v in values]


def features(context, prefix, parent):
    value = activity_features(context, prefix, parent)
    if value is None: return None
    values = list(value['values'])
    for frame in (5, 15):
        values.extend(vector(aggregate(context[-CONTEXT:], frame), value['mark'], value['scale']))
    if len(values) != len(FEATURE_NAMES) or not all(math.isfinite(v) for v in values):
        raise ValueError('Invalid structure feature vector')
    return {**value, 'values': values}
