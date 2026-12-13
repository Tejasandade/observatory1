"""Portable causal price features. No ML dependencies in the capture process."""
import math
import statistics

VERSION = 'paxg-study-v2'
FEATURE_NAMES = ['return_1', 'return_3', 'return_6', 'return_12', 'return_24',
                 'body', 'range', 'close_location', 'volatility_ratio', 'efficiency',
                 'relative_volume', 'volume_missing', 'time_sin', 'time_cos', 'week_sin', 'week_cos']
FRAMES = {'5m': {'seconds': 300, 'steps': [1, 2, 3, 6, 12], 'maximum_step': 12},
          '15m': {'seconds': 900, 'steps': [1, 2, 4], 'maximum_step': 4}}


def features(window, tick):
    if len(window) < 60 or not math.isfinite(tick) or tick <= 0:
        return None
    window = window[-60:]
    if any(int(a['end_us']) != int(b['start_us']) for a, b in zip(window, window[1:])):
        return None
    for b in window:
        o, h, l, c = (float(b[k]) for k in ('open', 'high', 'low', 'close'))
        if not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)) or not l <= min(o, c) <= max(o, c) <= h:
            return None
    latest = window[-1]
    close = float(latest['close'])
    ranges = [max(float(b['high']) - float(b['low']), abs(float(b['high']) - float(a['close'])),
                  abs(float(b['low']) - float(a['close']))) for a, b in zip(window[-21:-1], window[-20:])]
    scale = max(tick * 2, statistics.fmean(ranges))
    changes = [float(b['close']) - float(a['close']) for a, b in zip(window[-21:-1], window[-20:])]
    vol = math.sqrt(statistics.fmean(v*v for v in changes))
    recent = math.sqrt(statistics.fmean(v*v for v in changes[-5:]))
    distance = sum(abs(v) for v in changes)
    volume = [float(b['volume']) if b['volume'] is not None else float('nan') for b in window[-21:]]
    known = all(math.isfinite(v) and v >= 0 for v in volume)
    mean_volume = statistics.fmean(volume[:-1]) if known else 0
    second = int(latest['end_us']) / 1e6
    day = 2 * math.pi * (second % 86400) / 86400
    week = 2 * math.pi * (second % 604800) / 604800
    vector = [(close - float(window[-1 - lag]['close'])) / scale for lag in (1, 3, 6, 12, 24)]
    vector += [(close - float(latest['open'])) / scale,
               (float(latest['high']) - float(latest['low'])) / scale,
               (close - float(latest['low'])) / max(tick, float(latest['high']) - float(latest['low'])) - .5,
               min(5, recent / vol) if vol else 1,
               abs(close - float(window[-21]['close'])) / distance if distance else 0,
               min(10, volume[-1] / mean_volume) if known and mean_volume > 0 else 0,
               float(not known or mean_volume <= 0), math.sin(day), math.cos(day), math.sin(week), math.cos(week)]
    return {'values': vector, 'scale': scale, 'reference': close,
            'neutral_band': max(tick, scale * .1)}


def label(change, band):
    return 2 if change > band else 0 if change < -band else 1


def softmax(values):
    peak = max(values)
    values = [math.exp(max(-700, v - peak)) for v in values]
    total = sum(values)
    return [v / total for v in values]


def calibrated(probabilities, temperature):
    return softmax([math.log(max(1e-9, p)) / temperature for p in probabilities])


def portable_predict(model, values):
    """Inference on explicit numeric JSON; never unpickle research artifacts."""
    kind = model['kind']
    if kind == 'ensemble':
        members=[portable_predict(m,values) for m in model['members']]
        return [sum(w*p[k] for w,p in zip(model['weights'],members)) for k in range(3)]
    if kind == 'prior':
        return model['probabilities']
    x = [(v - a) / max(b, 1e-12) for v, a, b in zip(values, model.get('mean', [0]*len(values)), model.get('scale', [1]*len(values)))]
    if kind == 'ridge':
        return model['intercept'] + sum(v*w for v, w in zip(x, model['coefficients']))
    if kind == 'zero':
        return 0.0
    if kind == 'logistic':
        logits = [b + sum(v*w for v, w in zip(x, ws)) for b, ws in zip(model['intercepts'], model['coefficients'])]
    elif kind == 'trees':
        logits = list(model['baseline'])
        for stage in model['stages']:
            for class_index, nodes in enumerate(stage):
                index = 0
                for _ in range(32):
                    value, feature, threshold, left, right, leaf = nodes[index]
                    if leaf:
                        logits[class_index] += value
                        break
                    index = left if x[feature] <= threshold else right
                else:
                    raise ValueError('Invalid research tree depth')
    else:
        raise ValueError('Unsupported numeric research model')
    if len(logits) == 1:
        up = 1 / (1 + math.exp(-max(-700, min(700, logits[0]))))
        raw = [1 - up, up]
    else:
        raw = softmax(logits)
    result = [0., 0., 0.]
    for cls, p in zip(model['classes'], raw):
        result[cls] = p
    return result
