"""Versioned, causal multi-scale minute features; stdlib-only live inference.

The first 24 inputs retain the v1 contract. Longer context and developing-bar
geometry add information without inventing aggressor sides from total volume.
"""
import math

from .minute_features import FEATURE_NAMES as V1_NAMES, MINUTE, prefix_features

CONTEXT = 240
HORIZONS = (5, 15, 30, 60, 120, 240)
FEATURE_NAMES = V1_NAMES + [f'context_{n}_{key}' for n in HORIZONS
    for key in ('return', 'range', 'location', 'realised_volatility')] + [
    'remaining_sigma_distance', 'prefix_efficiency', 'prefix_wick_bias',
    'prefix_first_body', 'prefix_reversal', 'prefix_volume_acceleration',
    'context_wick_bias', 'serial_correlation', 'volatility_60_to_240',
    'range_5_to_60', 'volume_5_to_60', 'volume_60_to_240',
    'sign_fraction_20', 'prefix_green_fraction', 'prefix_body_signed_square',
    'remaining_fraction', 'long_volume_missing']


def advanced_features(context, prefix, tick):
    if len(context) < CONTEXT:
        return None
    context = context[-CONTEXT:]
    for i, r in enumerate(context):
        o, h, l, c = (float(r[k]) for k in ('open', 'high', 'low', 'close'))
        if (int(r['end_us'])-int(r['start_us']) != MINUTE
                or (i and int(context[i-1]['end_us']) != int(r['start_us']))
                or not all(math.isfinite(v) and v > 0 for v in (o, h, l, c))
                or not l <= min(o, c) <= max(o, c) <= h):
            return None
    f = prefix_features(context, prefix, tick)
    if not f:
        return None
    scale = f['scale']; mark = f['mark']; opening = f['opening']; phase = len(prefix)
    close = float(context[-1]['close']); values = list(f['values'])
    changes = [float(b['close'])-float(a['close']) for a, b in zip(context, context[1:])]
    rms = lambda v: math.sqrt(sum(x*x for x in v)/len(v))
    ratio = lambda a, b: min(10., a/b) if b > 0 else 0.
    volumes = [float(r['volume']) if r['volume'] is not None else float('nan') for r in context]
    known = lambda v: all(math.isfinite(x) and x >= 0 for x in v)
    for n in HORIZONS:
        window = context[-n:]; lo = min(float(r['low']) for r in window); hi = max(float(r['high']) for r in window)
        values.extend([(close-float(window[0]['open']))/(scale*math.sqrt(n)),
            (hi-lo)/(scale*math.sqrt(n)), (close-lo)/max(tick, hi-lo)-.5,
            rms(changes[-min(n, len(changes)):])/scale])
    path = [opening] + [float(r['close']) for r in prefix]
    distance = sum(abs(b-a) for a, b in zip(path, path[1:]))
    lo = min(float(r['low']) for r in prefix); hi = max(float(r['high']) for r in prefix)
    pv = [float(r['volume']) if r['volume'] is not None else float('nan') for r in prefix]
    upper = hi-max(opening, mark); lower = min(opening, mark)-lo
    a, b = changes[-21:-1], changes[-20:]
    denominator = math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
    v60 = rms(changes[-60:]); v240 = rms(changes)
    r5 = max(float(r['high']) for r in context[-5:])-min(float(r['low']) for r in context[-5:])
    r60 = max(float(r['high']) for r in context[-60:])-min(float(r['low']) for r in context[-60:])
    wick = sum((min(float(r['open']), float(r['close']))-float(r['low']))
        -(float(r['high'])-max(float(r['open']), float(r['close']))) for r in context[-20:])/20/scale
    body = (mark-opening)/scale
    values.extend([max(-20., min(20., (mark-opening)/max(tick, rms(changes[-20:])*math.sqrt(5-phase)))),
        abs(mark-opening)/distance if distance else 0., (lower-upper)/scale,
        (float(prefix[0]['close'])-opening)/scale, (mark-float(prefix[0]['close']))/scale,
        ratio(pv[-1]*phase, sum(pv)) if known(pv) else 0., wick,
        sum(x*y for x, y in zip(a, b))/denominator if denominator else 0., ratio(v60, v240),
        ratio(r5, r60), ratio(sum(volumes[-5:])/5, sum(volumes[-60:])/60) if known(volumes[-60:]) else 0.,
        ratio(sum(volumes[-60:])/60, sum(volumes)/240) if known(volumes) else 0.,
        sum(v > tick for v in changes[-20:])/20,
        sum(float(r['close'])-float(r['open']) > tick for r in prefix)/phase,
        math.copysign(min(100., body*body), body), (5-phase)/5, float(not known(volumes))])
    return {**f, 'values': values}
