"""Bounded, per-market/per-interval context conditioning of intact OHLC paths.

All inputs and selection outcomes end before the issue origin. The rolling
selection window is reused development evidence, never a reliability certificate.
No training on other instruments and no multiplication of correlated frame odds.
"""
from __future__ import annotations

import math
import statistics

VERSION = 'multiscale-path-v1'
SCALES = (4, 16, 64)
HORIZON = 6
MIN_CHECKS = 12


def contexts(bars, base):
    result = {}
    for i in range(64, len(bars)):
        if i not in base:
            continue
        window = bars[i-64:i+1]
        if any(a['end_us'] != b['start_us'] for a, b in zip(window, window[1:])):
            continue
        scale = base[i][0]
        values = []
        descriptions = []
        for count in SCALES:
            chunk = bars[i-count+1:i+1]
            low, high = min(r['low'] for r in chunk), max(r['high'] for r in chunk)
            move = (bars[i]['close'] - bars[i-count]['close']) / (scale*math.sqrt(count))
            changes = [bars[j]['close']-bars[j-1]['close'] for j in range(i-count+1, i+1)]
            volatility = math.sqrt(statistics.fmean(x*x for x in changes))/scale
            location = (bars[i]['close']-low)/max(high-low, scale*.01)
            volumes = [r.get('volume') for r in chunk]
            has_volume = all(isinstance(v, (float, int)) and math.isfinite(v) and v >= 0 for v in volumes)
            relative = (float(volumes[-1])/max(statistics.fmean(volumes), 1e-9)) if has_volume else None
            values.extend((max(-4., min(4., move)), location-.5,
                           math.log1p(volatility), math.log1p(relative) if has_volume else 0., float(has_volume)))
            descriptions.append(dict(bars=count, start_us=chunk[0]['start_us'], end_us=chunk[-1]['end_us'],
                normalized_move=round(move, 3), range_position=round(location, 3),
                relative_volume=round(relative, 3) if has_volume else None,
                state='rising' if move > .25 else 'falling' if move < -.25 else 'balanced'))
        result[i] = (values, descriptions)
    return result


def separated(candidates, count=48):
    selected = []
    for _, i in sorted(candidates):
        if all(abs(i-j) >= HORIZON for j in selected):
            selected.append(i)
        if len(selected) == count:
            break
    return selected


def pools(bars, base, extended, origin):
    if origin not in base:
        return None
    legacy, contextual = [], []
    for i, (_, state) in base.items():
        if i+HORIZON > origin or any(bars[j]['end_us'] != bars[j+1]['start_us'] for j in range(i, i+HORIZON)):
            continue
        legacy.append((sum((a-b)**2 for a, b in zip(base[origin][1], state)), i))
        if origin in extended and i in extended:
            contextual.append((sum((a-b)**2 for a, b in zip(extended[origin][0], extended[i][0])), i))
    old, new = separated(legacy), separated(contextual)
    if len(old) < 24:
        return None
    return old, new, [i for _, i in legacy]


def mixture(old, new, weight):
    result = {i: (1-weight)/len(old) for i in old}
    if weight:
        for i in new:
            result[i] = result.get(i, 0.) + weight/len(new)
    return result


def probabilities(bars, base, origin, weights, step, tick, colour=False):
    from .forecast import direction
    result = dict(up=0., flat=0., down=0.)
    for i, weight in weights.items():
        b = bars[i+step]
        change = b['close'] - (b['open'] if colour else bars[i]['close'])
        # Literal candle colour is invariant to positive volatility scaling.
        result[direction(change*base[origin][0]/base[i][0], 0. if colour else tick)] += weight
    return result


def loss(bars, base, origin, weights, tick):
    from .forecast import direction
    colour_loss = move_loss = path_error = 0.
    for step in (2, 3, 6):
        p = probabilities(bars, base, origin, weights, step, tick, True)
        actual = direction(bars[origin+step]['close']-bars[origin+step]['open'], 0.)
        colour_loss += sum((p[k]-int(k == actual))**2 for k in p)/3
        p = probabilities(bars, base, origin, weights, step, tick)
        actual = direction(bars[origin+step]['close']-bars[origin]['close'], tick)
        move_loss += sum((p[k]-int(k == actual))**2 for k in p)/3
        values = [(bars[i+step]['close']-bars[i]['close'])*base[origin][0]/base[i][0] for i in weights]
        prediction = weighted_quantile(values, list(weights.values()), .5)
        path_error += abs(prediction-(bars[origin+step]['close']-bars[origin]['close']))/base[origin][0]/3
    return (colour_loss, move_loss, path_error)


def weighted_quantile(values, weights, q):
    cumulative = 0.
    for value, weight in sorted(zip(values, weights)):
        cumulative += weight
        if cumulative >= q-1e-12:
            return value
    return max(values)


def project(bars, base, origin, tick):
    extended = contexts(bars[:origin+1], base)
    current = pools(bars, base, extended, origin)
    if not current:
        return None
    old, new, all_origins = current
    checks = []
    # Twelve-bar separation; labels stop six bars before the current origin.
    # The selection window is not presented as an untouched evaluation.
    for test in list(range(210, origin-11, 12))[-24:]:
        candidates = pools(bars, base, extended, test)
        if not candidates or len(candidates[1]) < 24:
            continue
        a, b, _ = candidates
        checks.append((test, loss(bars, base, test, mixture(a, b, 0.), tick),
                       loss(bars, base, test, mixture(a, b, .5), tick)))
    baseline = [statistics.fmean(r[1][j] for r in checks) for j in range(3)] if checks else None
    candidate = [statistics.fmean(r[2][j] for r in checks) for j in range(3)] if checks else None
    # A shared path distribution must improve both probability targets without
    # worsening its central close error in the earlier selection window.
    use = (len(new) >= 24 and len(checks) >= MIN_CHECKS
           and candidate[0] < baseline[0]-.002 and candidate[1] < baseline[1]-.002
           and candidate[2] <= baseline[2])
    weights = mixture(old, new, .5 if use else 0.)
    reference, scale = bars[origin]['close'], base[origin][0]
    paths = []
    accepted = {}
    for i, weight in weights.items():
        path = [{k: reference+scale*(bars[i+h][k]-bars[i]['close'])/base[i][0]
                 for k in ('open', 'high', 'low', 'close')} for h in range(1, 7)]
        if all(math.isfinite(v) and v > 0 for p in path for v in p.values()):
            paths.append(path); accepted[i] = weight
    if len(accepted) < 24:
        return None
    total = sum(accepted.values())
    weights = {i: v/total for i, v in accepted.items()}
    w = list(weights.values())
    baseline_weights = {i: 1/len(all_origins) for i in all_origins}
    points = []
    for step in range(1, 7):
        samples = {k: [p[step-1][k] for p in paths] for k in ('open', 'high', 'low', 'close')}
        med = {k: weighted_quantile(v, w, .5) for k, v in samples.items()}
        med['high'], med['low'] = max(med.values()), min(med.values())
        points.append(dict(step=step, **med, lower=weighted_quantile(samples['close'], w, .1),
            upper=weighted_quantile(samples['close'], w, .9),
            inner_lower=weighted_quantile(samples['close'], w, .25), inner_upper=weighted_quantile(samples['close'], w, .75),
            candle_deadband=0., probabilities=probabilities(bars, base, origin, weights, step, tick),
            candle_probabilities=probabilities(bars, base, origin, weights, step, tick, True),
            baseline_probabilities=probabilities(bars, base, origin, baseline_weights, step, tick),
            baseline_candle_probabilities=probabilities(bars, base, origin, baseline_weights, step, tick, True)))
    from .forecast_paths import representatives
    return dict(points=points, scenarios=representatives(paths, w, reference, max(tick, scale*.25),
        bars[origin]['end_us'], bars[origin]['end_us']-bars[origin]['start_us']),
        selected_origins_us=[bars[i]['end_us'] for i in weights], scenario_weights=w,
        sample_count=len(weights), effective_sample_count=1/sum(v*v for v in w),
        candidate_count=len(all_origins), scale=scale, candle_deadband=0.,
        market_context=dict(scales=extended.get(origin, ([], []))[1],
            as_of_us=bars[origin]['end_us'], scope='Same asset; completed target-interval bars at 4, 16 and 64-bar scales',
            combined_probability=False),
        context_selection=dict(weight=.5 if use else 0., checks=len(checks),
            baseline=dict(zip(('colour_brier', 'direction_brier', 'scaled_close_mae'), baseline)) if baseline else None,
            candidate=dict(zip(('colour_brier', 'direction_brier', 'scaled_close_mae'), candidate)) if candidate else None,
            last_outcome_us=bars[checks[-1][0]+6]['end_us'] if checks else None,
            status='context_active' if use else 'base_paths_retained',
            reliable=False, basis='Rolling earlier-data model selection, not independent validation. '
            'A 50% context blend requires lower colour and direction probability error and no worse close error.'))
