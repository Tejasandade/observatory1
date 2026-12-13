"""Whole-path representatives and level outcomes; never invent barrier order."""
import math


def representatives(samples, weights, reference, deadband, start_us, duration):
    """Choose an intact medoid from each terminal-direction group."""
    result = []
    for key, text in (('up', 'Upward scenario'), ('flat', 'Sideways scenario'), ('down', 'Downward scenario')):
        indices = []
        for i, path in enumerate(samples):
            change = path[-1]['close'] - reference
            category = 'up' if change > deadband else 'down' if change < -deadband else 'flat'
            if category == key:
                indices.append(i)
        share = sum(weights[i] for i in indices)
        if not indices or share <= 0:
            continue
        centroid = [sum(weights[i]*samples[i][h]['close'] for i in indices)/share for h in range(len(samples[0]))]
        best = min(indices, key=lambda i: sum((p['close']-v)**2 for p,v in zip(samples[i],centroid)))
        result.append({'id': key, 'label': text, 'share': share,
                       'basis': 'Share of sampled scenarios, not a calibrated path probability',
                       'points': [{**p, 'step': h+1, 'start_us': start_us+h*duration,
                                   'end_us': start_us+(h+1)*duration} for h,p in enumerate(samples[best])]})
    return result


def level_outcomes(samples, weights, mark, level, invalidation=None, first_step=2, last_step=6):
    """Reach/exceed a level in unopened bars. Both barriers in one OHLC = unknown."""
    if not samples or not math.isfinite(level) or level <= 0 or abs(level-mark) < 1e-12:
        return {'status': 'unavailable', 'message': 'Choose a level away from the reference price.'}
    upward = level > mark
    if invalidation is not None and (not math.isfinite(invalidation) or invalidation <= 0 or (invalidation >= mark if upward else invalidation <= mark)):
        return {'status': 'unavailable', 'message': 'Invalidation must be on the opposite side of the reference price.'}
    total = sum(weights)
    if total <= 0:
        return {'status': 'unavailable', 'message': 'No scenario weights.'}
    counts = {'target_first': 0., 'invalidation_first': 0., 'ambiguous': 0., 'no_hit': 0.}
    reached = 0.
    for path, weight in zip(samples, weights):
        future = path[first_step-1:last_step]
        hit = lambda p: p['high'] >= level if upward else p['low'] <= level
        if any(hit(p) for p in future):
            reached += weight
        state = 'no_hit'
        for p in future:
            target = hit(p)
            stop = invalidation is not None and (p['low'] <= invalidation if upward else p['high'] >= invalidation)
            if target or stop:
                state = 'ambiguous' if target and stop else 'target_first' if target else 'invalidation_first'
                break
        counts[state] += weight/total
    return {'status': 'experimental', 'level': level, 'reference': mark, 'invalidation': invalidation,
            'reach_share': reached/total, 'outcomes': counts, 'first_step': first_step, 'last_step': last_step,
            'sample_count': len(samples), 'calibrated': False, 'execution_eligible': False,
            'basis': 'Historical scenario share, not a verified hit probability. Only unopened intervals count. Both barriers inside one OHLC bar remain ambiguous. No fills or stop locations are inferred.'}
