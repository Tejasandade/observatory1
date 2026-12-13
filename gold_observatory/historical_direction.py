"""Resumable historical next-candle experiment, isolated from live inference.

Select on preceding validation, calibrate on a separate preceding week, then
score the following fortnight. Previously inspected history is exploratory;
this runner cannot issue a live certificate or publish a model.
"""
import argparse
import hashlib
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist

for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

from .advanced_minute_features import CONTEXT, FEATURE_NAMES, advanced_features
from .minute_features import MINUTE, PARENT
from .models import canonical, now_us

DAY = 86_400_000_000
NAMES = ('training_frequency', 'prefix_frequency', 'logistic', 'trees', 'ensemble')
CONFIG = {
    'version': 'historical-next-walkforward-v1', 'instrument': 'delta:PAXGUSD',
    'timeframe': '5m', 'phase': 4, 'context_minutes': CONTEXT,
    'target': 'Next unopened candle close versus its own open; one tick neutral band',
    'test_start': '2026-05-01T00:00:00Z', 'test_end': '2026-10-21T08:00:00Z',
    'training_days': 60, 'selection_days': 14, 'calibration_days': 7, 'test_days': 14,
    'candidates': list(NAMES), 'selection_metric': 'Uncalibrated Brier on preceding inner validation',
    'temperatures': [.7, 1., 1.5, 2., 3.], 'confidence_threshold': .6,
    'minimum_fit': 1000, 'minimum_selection': 300, 'minimum_calibration': 300,
    'minimum_test': 100, 'minimum_total_targets': 1000, 'minimum_test_days': 20,
    'minimum_selected_calls': 100, 'minimum_selected_days': 8,
    'minimum_accuracy_lower': .55, 'maximum_selected_ece': .08,
    'bootstrap_days': 7, 'bootstrap_repetitions': 2000, 'family_alpha': .05, 'seed': 23,
    'classifier': {'logistic_C': .1, 'tree_iterations': 100, 'tree_leaves': 7,
        'tree_min_leaf': 120, 'tree_l2': 20, 'tree_learning_rate': .05},
    'promotion': 'Never publish or certify from this historical experiment',
    'availability': 'Final provider revisions; causal feature reconstruction, not receipt-time replay',
    'prior_exposure': 'Related dates/outcomes already inspected in earlier project studies; not untouched history',
}


def utc(us):
    return datetime.fromtimestamp(int(us)/1e6, timezone.utc).isoformat()


def iso_us(value):
    return int(datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()*1e6)


def source_fingerprints():
    names = ('historical_direction.py', 'advanced_minute_features.py', 'advanced_minute_study.py',
        'minute_features.py', 'minute_study.py', 'forecast_study.py')
    return {n: hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names}


def read_sources(paths):
    import numpy as np
    from .minute_study import read_minutes
    arrays, audits = [], []
    for path in paths:
        rows, audit = read_minutes(path)
        arrays.append(rows); audits.append({'path': str(Path(path)), **audit})
    rows = np.concatenate(arrays)
    rows = rows[np.argsort(rows['start_us'], kind='stable')]
    if len(rows)<CONTEXT+10:
        raise ValueError('Insufficient cached minute history')
    if (np.diff(rows['start_us'])<=0).any():
        raise ValueError('Overlapping caches require explicit revision selection')
    return rows, audits


def dataset(rows, tick):
    """Every aligned parent; disjoint next-candle targets and 4m known prefixes."""
    import numpy as np
    from .advanced_minute_study import vectors
    ids = np.arange(CONTEXT, len(rows)-9)
    ids = ids[rows['start_us'][ids] % PARENT == 0]
    x = np.empty((len(ids), len(FEATURE_NAMES)), dtype='float64')
    origins = np.empty(len(ids), dtype='int64'); truth = np.empty(len(ids), dtype='int8')
    keys = np.empty(len(ids), dtype='int8'); count = rejected = 0
    for offset in range(0, len(ids), 256):
        positions = ids[offset:offset+256]
        block = rows[positions[:, None]+np.arange(-CONTEXT, 10)]
        valid = (np.diff(block['start_us'], axis=1)==MINUTE).all(axis=1)
        valid &= ((block['end_us']-block['start_us'])==MINUTE).all(axis=1)
        for k in ('open', 'high', 'low', 'close'):
            valid &= (np.isfinite(block[k]) & (block[k]>0)).all(axis=1)
        valid &= ((block['low']<=np.minimum(block['open'], block['close']))
            & (np.maximum(block['open'], block['close'])<=block['high'])).all(axis=1)
        rejected += int((~valid).sum()); block = block[valid]; positions = positions[valid]
        if not len(block): continue
        context, future = block[:, :CONTEXT], block[:, CONTEXT:]
        features = vectors(context, future, 4, tick)
        if not np.isfinite(features).all(): raise ValueError('Nonfinite historical feature')
        dest = slice(count, count+len(block)); x[dest] = features
        origins[dest] = rows['start_us'][positions]
        change = future['close'][:, 9]-future['open'][:, 5]
        truth[dest] = np.where(change>tick, 2, np.where(change < -tick, 0, 1))
        diff = future['close'][:, 3]-future['open'][:, 0]
        keys[dest] = 9+np.where(diff>tick, 2, np.where(diff < -tick, 0, 1))
        # Confirm the offline vector is identical to the live causal feature code.
        for j in (0, len(block)-1):
            f = advanced_features(context[j], future[j, :4], tick)
            if not f or not np.allclose(f['values'], features[j], atol=1e-9, rtol=1e-9):
                raise ValueError('Historical feature parity failed')
        count += len(block)
    return {'x': x[:count], 'origins': origins[:count], 'label_ends': origins[:count]+2*PARENT,
        'targets': truth[:count], 'keys': keys[:count], 'rejected_origins': rejected}


def folds(config=CONFIG):
    start, end = iso_us(config['test_start']), iso_us(config['test_end'])
    result = []
    while start<end:
        cal = start-config['calibration_days']*DAY
        fit = cal-config['training_days']*DAY
        selection = cal-config['selection_days']*DAY
        result.append({'fit_start': fit, 'selection_start': selection, 'calibration_start': cal,
            'test_start': start, 'test_end': min(end, start+config['test_days']*DAY)})
        start += config['test_days']*DAY
    return result


def split(data, window):
    """Purge target ends at each split; no row-count split or shuffled CV."""
    import numpy as np
    s, e = data['origins'], data['label_ends']
    ids = lambda lo, hi: np.flatnonzero((s>=lo) & (s<hi) & (e<hi))
    return {'inner_fit': ids(window['fit_start'], window['selection_start']),
        'selection': ids(window['selection_start'], window['calibration_start']),
        'fit': ids(window['fit_start'], window['calibration_start']),
        'calibration': ids(window['calibration_start'], window['test_start']),
        'test': ids(window['test_start'], window['test_end'])}


def fit_models(x, y, keys):
    import numpy as np
    from .advanced_minute_study import fit_candidates
    from .minute_study import conditional
    models = fit_candidates(x, y)
    models['training_frequency'] = {'kind': 'prior',
        'probabilities': ((np.bincount(y, minlength=3)+1)/(len(y)+3)).tolist()}
    models['prefix_frequency'] = {'kind': 'prefix_frequency', 'table': conditional(keys, y)}
    return models


def predict(model, x, keys):
    import numpy as np
    from .forecast_study import probabilities
    if isinstance(model, dict) and model.get('kind')=='prefix_frequency':
        return np.asarray(model['table'])[keys]
    return probabilities(model, x)


def predict_fold(data, window, config=CONFIG, trainer=fit_models):
    """The test labels are not read until all forecasts have been frozen."""
    import numpy as np
    from .forecast_study import brier, temperature
    parts = split(data, window)
    minimums = {'inner_fit': config['minimum_fit'], 'selection': config['minimum_selection'],
        'fit': config['minimum_fit'], 'calibration': config['minimum_calibration'], 'test': config['minimum_test']}
    counts = {k: len(v) for k, v in parts.items()}
    if any(counts[k]<v for k, v in minimums.items()):
        return None, {'status': 'insufficient_data', 'counts': counts, 'window': window}
    x, y, keys = data['x'], data['targets'], data['keys']
    inner, valid, fit, cal, test = (parts[k] for k in ('inner_fit', 'selection', 'fit', 'calibration', 'test'))
    candidates = trainer(x[inner], y[inner], keys[inner])
    scores = {name: float(brier(predict(candidates[name], x[valid], keys[valid]), y[valid]).mean()) for name in NAMES}
    chosen = min(NAMES, key=scores.__getitem__)
    del candidates
    models = trainer(x[fit], y[fit], keys[fit]); predictions = {}; temperatures = {}
    for name in NAMES:
        p = predict(models[name], x[cal], keys[cal])
        def loss(t):
            q = temperature(p, t)
            return float(-np.log(np.maximum(1e-9, q[np.arange(len(cal)), y[cal]])).mean())
        t = min(config['temperatures'], key=loss); temperatures[name] = t
        predictions[name] = temperature(predict(models[name], x[test], keys[test]), t)
    predictions['selected_policy'] = predictions[chosen].copy()
    # Only now read and attach the test outcomes, for subsequent scoring.
    result = {'origins': data['origins'][test], 'targets': y[test].copy(), **predictions}
    metadata = {'status': 'scored', 'window': window, 'counts': counts,
        'selection_brier': scores, 'selected': chosen, 'temperatures': temperatures,
        'boundaries': {k: {'first_origin_us': int(data['origins'][v].min()),
            'last_label_end_us': int(data['label_ends'][v].max())} for k, v in parts.items()},
        'first_input_cutoff_us': int(data['origins'][test[0]])+4*MINUTE,
        'first_target_start_us': int(data['origins'][test[0]])+PARENT}
    return result, metadata


def metrics(p, y, origins, threshold):
    import numpy as np
    from .forecast_study import brier
    predicted = p.argmax(axis=1); confidence = p.max(axis=1)
    selected = (confidence>=threshold) & (predicted!=1)
    n = int(selected.sum()); hits = predicted==y
    def ece(mask):
        total = 0.
        bins = np.minimum(9, (confidence*10).astype(int))
        for index in range(10):
            bucket = mask & (bins==index)
            total += abs(float(confidence[bucket].sum())-int(hits[bucket].sum()))
        return total/max(1, int(mask.sum()))
    days = origins//DAY
    return {'targets': len(y), 'test_days': len(np.unique(days)), 'accuracy': float(hits.mean()),
        'brier': float(brier(p, y).mean()), 'log_loss': float(-np.log(np.maximum(1e-9, p[np.arange(len(y)), y])).mean()),
        'selected_calls': n, 'selected_coverage': n/len(y),
        'selected_accuracy': float(hits[selected].mean()) if n else None,
        'selected_days': len(np.unique(days[selected])), 'confidence_ece': ece(np.ones(len(y), dtype=bool)),
        'selected_ece': ece(selected) if n else None,
        'class_counts': {label: int((y==k).sum()) for k, label in enumerate(('red', 'flat', 'green'))},
        'prediction_counts': {label: int((predicted==k).sum()) for k, label in enumerate(('red', 'flat', 'green'))}}


def evidence(predictions, config=CONFIG):
    """Seven-calendar-day moving blocks retain dependence and missing days."""
    import numpy as np
    from .forecast_study import brier
    y, origins, p = (predictions[k] for k in ('targets', 'origins', 'selected_policy'))
    result = metrics(p, y, origins, config['confidence_threshold'])
    call = (p.max(axis=1)>=config['confidence_threshold']) & (p.argmax(axis=1)!=1)
    hits = (p.argmax(axis=1)==y).astype(int)
    day = origins//DAY; days = np.arange(day.min(), day.max()+1)
    daily = {'n': np.bincount(day-days[0], minlength=len(days)).astype(float),
        'calls': np.bincount(day-days[0], weights=call, minlength=len(days)),
        'hits': np.bincount(day-days[0], weights=call*hits, minlength=len(days))}
    for name in ('training_frequency', 'prefix_frequency'):
        baseline = predictions[name]
        gain = brier(baseline, y)-brier(p, y)
        hit_gain = call*(hits-(baseline.argmax(axis=1)==y).astype(int))
        daily['loss_gain_'+name] = np.bincount(day-days[0], weights=gain, minlength=len(days))
        daily['hit_gain_'+name] = np.bincount(day-days[0], weights=hit_gain, minlength=len(days))
    width = min(config['bootstrap_days'], len(days)); rng = np.random.default_rng(config['seed'])
    starts = rng.integers(0, len(days)-width+1, size=(config['bootstrap_repetitions'], math.ceil(len(days)/width)))
    draw = (starts[:, :, None]+np.arange(width)).reshape(len(starts), -1)[:, :len(days)]
    n = daily['n'][draw].sum(axis=1); calls = daily['calls'][draw].sum(axis=1)
    alpha = config['family_alpha']/6
    intervals = {}
    for key, values in daily.items():
        if not key.startswith(('hit_gain_', 'loss_gain_')): continue
        divisor = calls if key.startswith('hit_') else n
        rates = np.divide(values[draw].sum(axis=1), divisor, out=np.zeros(len(draw)), where=divisor>0)
        intervals[key] = np.quantile(rates, [alpha/2, 1-alpha/2]).tolist()
    block_rate = np.divide(daily['hits'][draw].sum(axis=1), calls, out=np.zeros(len(draw)), where=calls>0)
    block_lower = float(np.quantile(block_rate, alpha/2))
    total, wins = int(call.sum()), int((call*hits).sum()); z = NormalDist().inv_cdf(1-alpha/2)
    rate = wins/total if total else 0.
    wilson = (rate+z*z/(2*total)-z*math.sqrt(rate*(1-rate)/total+z*z/(4*total*total)))/(1+z*z/total) if total else 0.
    reasons = []
    if len(y)<config['minimum_total_targets']: reasons.append('too_few_targets')
    if len(np.unique(day))<config['minimum_test_days']: reasons.append('too_few_test_days')
    if total<config['minimum_selected_calls']: reasons.append('too_few_selected_calls')
    if result['selected_days']<config['minimum_selected_days']: reasons.append('too_few_selected_days')
    if min(block_lower, wilson)<=config['minimum_accuracy_lower']: reasons.append('selected_accuracy_lower_bound_not_established')
    if result['selected_ece'] is None or result['selected_ece']>config['maximum_selected_ece']:
        reasons.append('selected_confidence_not_calibrated')
    reasons += [k+'_not_established' for k, interval in intervals.items() if interval[0]<=0]
    return {**result, 'paired_family_adjusted_7day_intervals': intervals,
        'selected_accuracy_lower': min(block_lower, wilson), 'historical_criteria_passed': not reasons,
        'reasons': reasons, 'live_reliability_established': False, 'execution_eligible': False,
        'status': 'exploratory_historical_support' if not reasons else 'historical_direction_not_established'}


def register(root, audits, tick):
    plan = {'schema': 'candlex-historical-direction-v1', 'config': CONFIG, 'verified_tick': tick,
        'sources': audits, 'code_fingerprints': source_fingerprints()}
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = Path(root)/('historical-next-'+identifier); directory.mkdir(parents=True, exist_ok=True)
    path = directory/'plan.json'
    plan.update(study_id=identifier)
    if path.exists():
        saved = json.loads(path.read_text(encoding='utf-8'))
        if {k:v for k,v in saved.items() if k!='registered_us'}!=plan: raise ValueError('Historical plan changed')
    else:
        path.write_text(canonical({**plan, 'registered_us': now_us()}), encoding='utf-8')
    return identifier, directory


def save_fold(directory, number, values, metadata, study_id):
    import numpy as np
    stem = Path(directory)/f'fold-{number:02d}'
    if values is not None:
        # Write the manifest last; a partial NPZ alone is never a completed fold.
        np.savez_compressed(stem.with_suffix('.npz'), **values)
        metadata['predictions_sha256'] = hashlib.sha256(stem.with_suffix('.npz').read_bytes()).hexdigest()
    stem.with_suffix('.json').write_text(canonical({**metadata, 'study_id': study_id}), encoding='utf-8')


def load_fold(directory, number, window, study_id):
    import numpy as np
    stem = Path(directory)/f'fold-{number:02d}'; path = stem.with_suffix('.json')
    if not path.exists(): return None
    meta = json.loads(path.read_text(encoding='utf-8'))
    if meta['study_id']!=study_id or meta['window']!=window: raise ValueError('Saved fold identity mismatch')
    if meta['status']!='scored': return None, meta
    raw = stem.with_suffix('.npz').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta['predictions_sha256']: raise ValueError('Saved predictions changed')
    with np.load(stem.with_suffix('.npz'), allow_pickle=False) as source:
        return {k: source[k] for k in source.files}, meta


def run(data, directory, study_id, config=CONFIG, progress=print):
    import numpy as np
    all_values, reports = [], []; started = time.monotonic()
    for number, window in enumerate(folds(config), 1):
        cached = load_fold(directory, number, window, study_id)
        if cached is None:
            values, report = predict_fold(data, window, config)
            if values is not None:
                report['metrics'] = {name: metrics(values[name], values['targets'], values['origins'], config['confidence_threshold'])
                    for name in (*NAMES, 'selected_policy')}
            save_fold(directory, number, values, report, study_id)
        else:
            values, report = cached
        reports.append(report)
        if values is not None: all_values.append(values)
        progress(canonical({'stage': 'walkforward', 'fold': number, 'total_folds': len(folds(config)),
            'status': report['status'], 'selected': report.get('selected'), 'test_start': utc(window['test_start']),
            'test_targets': len(values['targets']) if values else 0, 'elapsed_seconds': round(time.monotonic()-started, 1)}), flush=True)
    if not all_values: raise ValueError('No historical fold had sufficient usable data')
    combined = {k: np.concatenate([v[k] for v in all_values]) for k in all_values[0]}
    if not (np.diff(combined['origins'])>=PARENT).all(): raise ValueError('Overlapping historical target windows')
    return {'schema': 'candlex-historical-direction-report-v1', 'study_id': study_id,
        'first_origin': utc(combined['origins'][0]), 'last_target_end': utc(combined['origins'][-1]+2*PARENT),
        'fold_count': len(reports), 'scored_folds': len(all_values),
        'primary_policy': 'Select only on each fold’s preceding inner validation; no winner chosen from the test results',
        'primary': evidence(combined, config),
        'comparators': {name: metrics(combined[name], combined['targets'], combined['origins'], config['confidence_threshold']) for name in NAMES},
        'folds': reports, 'rejected_origins': int(data['rejected_origins']), 'elapsed_seconds': time.monotonic()-started,
        'limitations': [CONFIG['availability'], CONFIG['prior_exposure'],
            'Total volume only; no invented historical aggressor splits or depth',
            'Phase-four next-colour only; forming-colour accuracy, price paths and profit are separate targets',
            'Historical support cannot activate a live reliability certificate'],
        'published': False, 'execution_eligible': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', action='append'); p.add_argument('--root', default='data/forecast-research')
    p.add_argument('--tick', required=True, type=float); p.add_argument('--register-only', action='store_true')
    args = p.parse_args()
    if args.tick!=.01: raise ValueError('This registered PAXG experiment requires its verified 0.01 tick')
    if os.name=='nt':
        import ctypes
        k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(), 0x4000): raise OSError('Could not lower research priority')
    import numpy as np
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        rows, audit = read_sources(args.cache or ['data/candle-downloads/history-cache.sqlite3',
            'data/forecast-minute-evaluation-20261021/history-cache.sqlite3'])
        identifier, directory = register(args.root, audit, args.tick)
        print(canonical({'stage': 'registered', 'study_id': identifier, 'directory': str(directory),
            'minute_rows': len(rows), 'first_minute': utc(rows['start_us'][0]), 'last_minute_end': utc(rows['end_us'][-1])}), flush=True)
        if args.register_only: return
        if (directory/'report.json').exists(): raise ValueError('Completed historical experiment cannot be overwritten')
        data = dataset(rows, args.tick); del rows
        print(canonical({'stage': 'dataset', 'origins': len(data['x']), 'rejected_origins': data['rejected_origins']}), flush=True)
        result = run(data, directory, identifier)
        (directory/'report.json').write_text(canonical(result), encoding='utf-8')
    print(canonical({'stage': 'complete', 'directory': str(directory), 'primary': result['primary'], 'published': False}), flush=True)


if __name__=='__main__': main()
