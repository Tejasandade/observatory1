"""Activity-aware candle-colour distribution. Portable inference, no orders.

Flat versus moving and red versus green are separate conditional models. The
product is one normalized distribution over native traded candle colours.
"""
import math
from .trajectory_forecast import features as base_features, FEATURE_NAMES as BASE_NAMES
from .research_features import portable_predict

MINUTE = 60_000_000
PERIOD = 5 * MINUTE
CONTEXT = 240
VERSION = 'activity-candle-v1'
FEATURE_NAMES = BASE_NAMES + [f'empty_fraction_{n}' for n in (5, 15, 60, 240)] + [
    'trailing_empty_fraction', 'trailing_unchanged_fraction', 'prefix_no_execution',
    *[f'body_{side}_fraction_{n}' for n in (20, 60) for side in ('red', 'flat', 'green')],
    'week_sin', 'week_cos']


def features(context, prefix, parent):
    f = base_features(context, prefix, parent)
    if not f:
        return None
    rows = context[-CONTEXT:] + prefix
    values = list(f['values'])
    for n in (5, 15, 60, 240):
        values.append(sum(float(r['volume']) == 0 for r in rows[-n:]) / n)
    empty = same = 0
    for r in reversed(rows):
        if float(r['volume']) > 0:
            break
        empty += 1
    for r in reversed(rows):
        if float(r['close']) != float(rows[-1]['close']):
            break
        same += 1
    values.extend([min(240, empty) / 240, min(240, same) / 240,
                   float(not any(float(r['volume']) > 0 for r in prefix))])
    for n in (20, 60):
        bodies = [float(r['close']) - float(r['open']) for r in rows[-n:]]
        values.extend([sum(v < 0 for v in bodies) / n, sum(v == 0 for v in bodies) / n,
                       sum(v > 0 for v in bodies) / n])
    # UTC epoch Thursday offset gives Monday-based weekly phase.
    angle = ((parent // MINUTE + 3 * 1440) % 10080) / 10080 * 2 * math.pi
    values.extend([math.sin(angle), math.cos(angle)])
    return {**f, 'values': values}


def binary_temperature(probability, temperature):
    p = max(1e-9, min(1 - 1e-9, probability))
    logit = max(-700, min(700, math.log(p / (1 - p)) / temperature))
    return 1 / (1 + math.exp(-logit))


def predict(head, values):
    flat = portable_predict(head['flat_model'], values)
    direction = portable_predict(head['direction_model'], values)
    q = binary_temperature(flat[1] / max(1e-12, flat[0] + flat[1]), head['flat_temperature'])
    up = binary_temperature(direction[2] / max(1e-12, direction[0] + direction[2]), head['direction_temperature'])
    return {'down': (1-q) * (1-up), 'flat': q, 'up': (1-q) * up}


def target(minutes, tick):
    """Literal native body; first and last executed minute define its prices."""
    from .delta_research_targets import colour
    if len(minutes) != 5:
        raise ValueError('Require a complete five-minute target')
    start = int(minutes[0]['start_us'])
    from .trajectory_forecast import valid
    if start % PERIOD or any(not valid(r) or int(r['start_us']) != start+i*MINUTE
                            or int(r['end_us']) != start+(i+1)*MINUTE for i,r in enumerate(minutes)):
        raise ValueError('Invalid traded candle target')
    traded = [r for r in minutes if float(r['volume']) > 0]
    if not traded:
        if len({float(r['close']) for r in minutes}) != 1:
            raise ValueError('Inconsistent empty candle')
        traded = minutes
    opening, close = float(traded[0]['open']), float(traded[-1]['close'])
    return dict(label=colour(opening, close), open=opening, close=close,
                traded_minutes=sum(float(r['volume']) > 0 for r in minutes),
                changed_open=opening != float(minutes[0]['open']),
                legacy_label=colour(float(minutes[0]['open']), float(minutes[-1]['close']), str(tick)))
