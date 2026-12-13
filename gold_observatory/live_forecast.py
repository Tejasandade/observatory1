"""Price-conditioned scenario estimates; explicitly uncalibrated research.

Historical six-bar paths have a known complete first endpoint. A Gaussian
bridge likelihood compares their partial return with the current traded mark.
That is a modelling assumption, NOT observed historical intrabar paths. It is
tested prospectively via frozen half-bar checkpoints, separately from v1.
"""
import math

from .forecast import clean_bars, direction, states
from .models import digest

VERSION = 'live-bridge-multiscale-v2'


def prepare(rows, run, now):
    bars = clean_bars(rows, now)
    features = states(bars)
    by_end = {b['end_us']: i for i, b in enumerate(bars)}
    samples = []
    priors = []
    saved_weights = run.get('scenario_weights')
    for index, end in enumerate(run['selected_origins_us']):
        i = by_end.get(end)
        if i not in features or i + 6 >= len(bars):
            continue
        scale = run['scale'] / features[i][0]
        samples.append([{k: run['reference_close'] + scale * (b[k] - bars[i]['close'])
                         for k in ('open', 'high', 'low', 'close')}
                        for b in bars[i + 1:i + 7]])
        priors.append(saved_weights[index] if saved_weights else 1.)
    if len(samples) < 24:
        return None
    returns = [p[0]['close'] - run['reference_close'] for p in samples]
    # A zero-drift bridge conditional likelihood. RMS, not mean, retains risk
    # when the sample has a persistent directional displacement.
    sigma = max(run['tick_size'] * 2, math.sqrt(sum(x*x for x in returns) / len(returns)))
    return {'instrument': run['instrument'], 'timeframe': run['timeframe'],
            'origin_end_us': run['origin_end_us'], 'duration_us': bars[-1]['end_us'] - bars[-1]['start_us'],
            'reference_close': run['reference_close'], 'tick_size': run['tick_size'],
            'sigma': sigma, 'samples': samples, 'priors':priors,
            'contextual':bool(saved_weights), 'parent_id': run['id'],
            'input_hash': run['input_hash'], 'baseline_points': run['points'],
            'source_journal_max_seq': run.get('source_journal_max_seq'),
            'input_last_received_us': max(b.get('received_us', 0) for b in bars)}


def weighted_quantile(values, weights, q):
    cumulative = 0
    for value, weight in sorted(zip(values, weights)):
        cumulative += weight
        if cumulative >= q:
            return value
    return max(values)


def weighted_frequencies(changes, weights, tick, effective):
    # Three weak prior observations avoid unwarranted 0/100% readings from a
    # tiny conditional sample; this smoothing is not probability calibration.
    counts = {k: 1.0 for k in ('up', 'flat', 'down')}
    for change, weight in zip(changes, weights):
        counts[direction(change, tick)] += weight * effective
    return {k: value / (effective + 3) for k, value in counts.items()}


def estimate(context, live, now, level=None, invalidation=None, last_step=6):
    blocked = lambda message: {'status': 'unavailable', 'message': message, 'server_us': now,
                               'model_version': VERSION, 'execution_eligible': False}
    if not context:
        return blocked('Waiting for a complete forecast context.')
    c = live.get('forming') if live else None
    if (not c or live.get('status') != 'forming' or c['start_us'] != context['origin_end_us']
            or not c['start_us'] <= now < c['end_us']):
        return blocked('Waiting for the matching provider forming candle; saved forecasts remain separate.')
    mark, mark_us, receipt_us = c['close'], c.get('last_trade_us') or c.get('rest_received_us') or c.get('received_us', 0), c.get('received_us', 0)
    trade = live.get('last_trade')
    if (trade and c['start_us'] <= trade['event_us'] < c['end_us'] and trade['event_us'] >= mark_us
            and 0 <= now - trade['received_us'] <= 15_000_000):
        mark, mark_us, receipt_us = trade['price'], trade['event_us'], trade['received_us']
    if (not math.isfinite(mark) or mark <= 0 or not 0 <= now - receipt_us <= 15_000_000
            or not -5_000_000 <= now - mark_us <= 15_000_000):
        return blocked('Live trade/OHLC mark is older than 15 seconds; estimate paused.')
    fraction = min(.9999, max(.0001, (min(mark_us, now) - c['start_us']) / context['duration_us']))
    samples, reference, tick = context['samples'], context['reference_close'], context['tick_size']
    width = max(tick, context['sigma'] * math.sqrt(fraction * (1 - fraction)))
    displacement = mark - reference
    likelihoods = [-.5 * ((displacement - fraction * (p[0]['close'] - reference)) / width) ** 2 for p in samples]
    peak = max(likelihoods)
    raw = [math.exp(x - peak)*p for x,p in zip(likelihoods,context.get('priors',[1.]*len(samples)))]
    weights = [x / sum(raw) for x in raw]
    effective = 1 / sum(x*x for x in weights)
    if effective < 8 or abs(displacement) > context['sigma'] * (4 * math.sqrt(fraction) + .5):
        return blocked('Current move has too few comparable scenarios. No directional estimate issued.')
    points = []
    for step in range(1, 7):
        values = {k: [p[step - 1][k] for p in samples] for k in ('open', 'high', 'low', 'close')}
        median = {k: weighted_quantile(v, weights, .5) for k, v in values.items()}
        if step == 1:
            median['open'] = c['open']
        median['high'] = max(median.values())
        median['low'] = min(median.values())
        opening = [c['open']] * len(samples) if step == 1 else values['open']
        points.append({'step': step, **median,
                       'start_us': c['start_us'] + (step - 1) * context['duration_us'],
                       'end_us': c['start_us'] + step * context['duration_us'],
                       'unopened_at_issue': step >= 2,
                       'lower': weighted_quantile(values['close'], weights, .1),
                       'upper': weighted_quantile(values['close'], weights, .9),
                       'inner_lower': weighted_quantile(values['close'], weights, .25),
                       'inner_upper': weighted_quantile(values['close'], weights, .75),
                       'probabilities': weighted_frequencies([x - reference for x in values['close']], weights, tick, effective),
                       'candle_probabilities': weighted_frequencies([x - o for x, o in zip(values['close'], opening)], weights, tick, effective),
                       'baseline_probabilities': context['baseline_points'][step - 1]['baseline_probabilities'],
                       'baseline_candle_probabilities': context['baseline_points'][step - 1]['baseline_candle_probabilities']})
    from .forecast_paths import representatives, level_outcomes
    scenarios = representatives(samples, weights, reference, max(tick, context['sigma']*.25), c['start_us'], context['duration_us'])
    probe = level_outcomes(samples, weights, mark, level, invalidation, 2, last_step) if level is not None else None
    version = VERSION if context.get('contextual') else 'live-bridge-v1'
    return {'id': digest([version, context['instrument'], context['timeframe'], c['start_us']]),
            'model_version': version, 'instrument': context['instrument'], 'timeframe': context['timeframe'],
            'status': 'experimental', 'issued_us': now, 'server_us': now, 'origin_end_us': c['start_us'],
            'valid_until_us': c['start_us'] + 6 * context['duration_us'], 'first_unopened_step': 2,
            'reference_close': reference, 'tick_size': tick, 'points': points, 'scenarios': scenarios, 'level_estimate': probe,
            'mark': mark, 'mark_us': mark_us, 'mark_received_us': receipt_us,
            'phase': fraction, 'sample_count': len(samples), 'effective_sample_count': round(effective, 1),
            'parent_id': context['parent_id'], 'input_hash': context['input_hash'],
            'source_journal_max_seq': context['source_journal_max_seq'],
            'input_last_received_us': max(context['input_last_received_us'], receipt_us),
            'validation_status': 'prospective_testing_only', 'execution_eligible': False,
            'basis': 'Gaussian bridge conditioning of historical endpoints on the live traded mark. Historical intrabar paths are not observed. Smoothed scenario weights are uncalibrated; no validated edge.'}
