"""Bounded sequence-feature experiment; never imported by the live application.

Tests whether ordered minute observations add information beyond the existing
aggregates. Historical support is not independent confirmation or a live licence.
"""
import argparse
import gc
import gzip
import hashlib
import json
import math
import os
from pathlib import Path

for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

from .models import canonical, now_us
from .minute_features import MINUTE, PARENT
from .advanced_minute_features import FEATURE_NAMES as AGGREGATES
from .historical_direction import iso_us, read_sources, evidence, metrics, CONFIG as RULES

CHANNELS = ('return', 'body', 'range', 'location', 'relative_volume_log', 'volume_missing')
FEATURE_NAMES = list(AGGREGATES) + [f'minute_lag_{lag}_{c}' for lag in range(23, -1, -1) for c in CHANNELS]
ROOT = Path('data/forecast-research')
PROTECTED = ('minute-current.json', 'flow-current.json', 'current.json', 'price-range-current.json')
PATHS = ('data/candle-downloads/history-cache.sqlite3',
         'data/forecast-minute-evaluation-20261021/history-cache.sqlite3')
CONFIG = dict(version='sequence-colour-close-grid-v1', instrument='delta:PAXGUSD', timeframe='5m',
    phase=4, context_minutes=240, sequence_minutes=24, feature_names=FEATURE_NAMES,
    fit_end='2026-09-01T00:00:00Z', probability_calibration_end='2026-09-15T00:00:00Z',
    band_calibration_end='2026-10-01T00:00:00Z', test_end='2026-10-21T08:00:00Z',
    origin_sampling='Every third parent, rotating UTC-day phase; no overlapping six-minute close grids',
    direction=dict(n_estimators=240, max_depth=4, learning_rate=.035, min_child_weight=30,
        reg_lambda=20, reg_alpha=1, subsample=.8, colsample_bytree=.8, max_bin=63,
        tree_method='hist', n_jobs=1, random_state=23, objective='multi:softprob', num_class=3),
    path=dict(n_estimators=120, max_depth=3, learning_rate=.04, min_child_weight=60,
        reg_lambda=20, reg_alpha=1, subsample=.8, colsample_bytree=.8, max_bin=63,
        tree_method='hist', n_jobs=1, random_state=23, objective='reg:quantileerror',
        quantile_alpha=[.1, .5, .9]),
    maximum_pooled_path_fit_rows=60000, temperatures=[.7, 1., 1.5, 2., 3.],
    colour_target='Next unopened candle own-close minus own-open; red/flat/green, 0.01 neutral band',
    path_target='Six future minute closes from the four-minute checkpoint; not ticks or intraminute extremes',
    path_correction='Sort marginal quantiles; expand all six using prior maximum standardized exceedance',
    minimum_selected_calls=500, minimum_selected_days=20, minimum_selected_coverage=.05,
    confidence_threshold=.6, minimum_accuracy_lower=.55, maximum_selected_ece=.08,
    minimum_path_targets=1000, minimum_path_days=20, minimum_joint_coverage=.75,
    comparisons='Primary sequence vs identical aggregate-only classifier, frozen live model, training frequency; path vs mark plus earlier residual quantiles',
    path_gate='Positive paired seven-day adjusted MAE and band-score gains; joint coverage >=0.75, mean width <= baseline',
    prior_exposure='Previously inspected historical outcomes; exploratory only; no tuning or certification on final period',
    runtime='One CPU thread, below-normal priority, memory guard; no restart or app import',
    promotion='Never automatically publish; no changes to frozen studies, held-out later dates or live orders')


def resources(minimum_mb=256):
    import psutil
    available = psutil.virtual_memory().available / 1024**2
    if available < minimum_mb:
        raise MemoryError(f'Research stopped: only {available:.0f} MiB available; need {minimum_mb}')
    return round(available, 1)


def sequence_features(known, scale):
    """Only completed input minutes; callers never pass the target suffix here."""
    import numpy as np
    if known.shape[1] != 244 or scale.shape != (len(known),):
        raise ValueError('Expected 240 context minutes and four observed prefix minutes')
    recent = known[:, -24:]
    denom = np.maximum(.02, scale)[:, None]
    volume = known['volume'][:, -84:-24]
    valid_volume = np.isfinite(volume) & (volume >= 0)
    count = valid_volume.sum(axis=1)
    mean = np.divide(np.where(valid_volume, volume, 0).sum(axis=1), count,
                     out=np.zeros(len(known)), where=count > 0)
    rv = recent['volume']; missing = (~np.isfinite(rv)) | (rv < 0) | (count[:, None] != 60) | (mean[:, None] <= 0)
    relative = np.divide(np.where(missing, 0, rv), mean[:, None],
                         out=np.zeros_like(rv), where=mean[:, None] > 0)
    channels = [(recent['close']-known['close'][:, -25:-1])/denom,
                (recent['close']-recent['open'])/denom,
                (recent['high']-recent['low'])/denom,
                (recent['close']-recent['low'])/np.maximum(.01, recent['high']-recent['low'])-.5,
                np.log1p(np.minimum(100, relative)), missing.astype(float)]
    return np.stack(channels, axis=2).reshape(len(known), -1)


def partitions(origins, ends):
    import numpy as np
    bounds = [iso_us(CONFIG[k]) for k in ('fit_end', 'probability_calibration_end', 'band_calibration_end', 'test_end')]
    result = {}; low = -1
    for name, high in zip(('fit', 'probability_calibration', 'band_calibration', 'test'), bounds):
        result[name] = np.flatnonzero((origins >= low) & (ends < high)); low = high
    return result


def dataset(rows):
    import numpy as np
    from .advanced_minute_study import vectors
    positions = np.arange(240, len(rows)-9)
    starts = rows['start_us'][positions]
    positions = positions[(starts % PARENT == 0) & ((starts//PARENT) % 3 == (starts//86400_000_000) % 3)]
    values = {k: [] for k in ('x', 'origins', 'mark', 'scale', 'actual_path', 'targets')}
    rejected = 0
    for offset in range(0, len(positions), 128):
        if offset % 4096 == 0: resources()
        ids = positions[offset:offset+128]
        block = rows[ids[:, None]+np.arange(-240, 10)]
        valid = (np.diff(block['start_us'], axis=1) == MINUTE).all(axis=1)
        valid &= ((block['end_us']-block['start_us']) == MINUTE).all(axis=1)
        for k in ('open', 'high', 'low', 'close'):
            valid &= (np.isfinite(block[k]) & (block[k] > 0)).all(axis=1)
        valid &= ((block['low'] <= np.minimum(block['open'], block['close'])) &
                  (np.maximum(block['open'], block['close']) <= block['high'])).all(axis=1)
        rejected += int((~valid).sum()); block = block[valid]; ids = ids[valid]
        if not len(ids): continue
        context, prefix = block[:, :240], block[:, 240:244]
        tr = np.maximum.reduce([context['high'][:, -20:]-context['low'][:, -20:],
            abs(context['high'][:, -20:]-context['close'][:, -21:-1]),
            abs(context['low'][:, -20:]-context['close'][:, -21:-1])])
        scale = np.maximum(.02, tr.mean(axis=1))
        x = np.column_stack([vectors(context, prefix, 4, .01), sequence_features(block[:, :244], scale)])
        if not np.isfinite(x).all(): raise ValueError('Invalid feature values')
        change = block['close'][:, -1]-block['open'][:, 245]
        for k, v in dict(x=x.astype('float32'), origins=rows['start_us'][ids],
            mark=prefix['close'][:, -1], scale=scale, actual_path=block['close'][:, 244:250],
            targets=np.where(change > .01, 2, np.where(change < -.01, 0, 1)).astype('int8')).items():
            values[k].append(v)
    if not values['x']: raise ValueError('No complete eligible input/target windows')
    data = {k: np.concatenate(v) for k, v in values.items()}
    data['path'] = (data['actual_path']-data['mark'][:, None])/data['scale'][:, None]
    data['parts'] = partitions(data['origins'], data['origins']+2*PARENT)
    data['rejected'] = rejected
    return data


def expand(x):
    import numpy as np
    return np.column_stack([np.repeat(x, 6, axis=0), np.tile(np.arange(1, 7)/6, len(x))]).astype('float32')


def correction(q, truth):
    import numpy as np
    q = np.sort(q, axis=2)
    radius = np.maximum(.02, (q[:, :, 2]-q[:, :, 0])/2)
    score = np.maximum((q[:, :, 0]-truth)/radius, (truth-q[:, :, 2])/radius).max(axis=1)
    rank = min(len(score), math.ceil((len(score)+1)*.8))
    return max(0., float(np.sort(score)[rank-1]))


def corrected(q, offset):
    import numpy as np
    q = np.sort(q, axis=2).copy()
    radius = np.maximum(.02, (q[:, :, 2]-q[:, :, 0])/2)
    q[:, :, 0] -= offset*radius; q[:, :, 2] += offset*radius
    return q


def path_scores(q, actual):
    import numpy as np
    lo, mid, hi = q[:, :, 0], q[:, :, 1], q[:, :, 2]
    return dict(mae=abs(mid-actual).mean(axis=1), mean_width=(hi-lo).mean(axis=1),
        joint_coverage=((lo <= actual) & (actual <= hi)).all(axis=1).astype(float),
        marginal_coverage=((lo <= actual) & (actual <= hi)).mean(axis=1),
        band_score=(hi-lo+10*np.maximum(lo-actual, 0)+10*np.maximum(actual-hi, 0)).mean(axis=1))


def frozen(data, ids):
    import numpy as np
    from .minute_comparison import numeric_probabilities
    from .forecast_study import temperature
    manifest = json.loads((ROOT/'minute-current.json').read_text())
    raw = (ROOT/manifest['directory']/manifest['file']).read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest['sha256']: raise ValueError('Frozen model hash changed')
    head = json.loads(gzip.decompress(raw))['heads']['next']
    body = data['x'][ids, 17]*data['scale'][ids]
    keys = 9+np.where(body > .01, 2, np.where(body < -.01, 0, 1))
    return temperature(numeric_probabilities(head['model'], data['x'][ids, :len(AGGREGATES)], keys), head['temperature'])


def evaluate(data, directory):
    import numpy as np
    from xgboost import XGBClassifier, XGBRegressor
    from xgboost.callback import TrainingCallback
    from .forecast_study import brier, temperature
    from .price_range_study import paired_interval
    class MemoryGuard(TrainingCallback):
        def after_iteration(self, model, epoch, evals_log):
            if epoch % 20 == 0: resources(128)
            return False
    fit, pc, bc, test = (data['parts'][k] for k in ('fit', 'probability_calibration', 'band_calibration', 'test'))
    if min(map(len, (fit, pc, bc, test))) < 500: raise ValueError('Insufficient separated periods')
    x, y = data['x'], data['targets']; outputs = {}; temperatures = {}
    for name, width in (('aggregate_control', len(AGGREGATES)), ('sequence', x.shape[1])):
        print(canonical(dict(stage='fit_direction', candidate=name, memory_available_mb=resources())), flush=True)
        model = XGBClassifier(**CONFIG['direction'], callbacks=[MemoryGuard()]).fit(x[fit, :width], y[fit])
        cp = model.predict_proba(x[pc, :width])
        temp = min(CONFIG['temperatures'], key=lambda t: brier(temperature(cp, t), y[pc]).mean())
        outputs[name] = temperature(model.predict_proba(x[test, :width]), temp); temperatures[name] = temp
        model.save_model(directory/(name+'.json')); del model; gc.collect()
    prior = (np.bincount(y[fit], minlength=3)+1)/(len(fit)+3)
    frequency = np.tile(prior, (len(test), 1)); live = frozen(data, test)
    cfg = {**RULES, 'family_alpha': .025, 'minimum_selected_calls': 500, 'minimum_selected_days': 20}
    primary = evidence(dict(targets=y[test], origins=data['origins'][test], selected_policy=outputs['sequence'],
        training_frequency=frequency, prefix_frequency=outputs['aggregate_control']), cfg)
    if primary['selected_coverage'] < .05:
        primary['reasons'].append('selected_coverage_below_5_percent')
        primary['historical_criteria_passed'] = False
    print(canonical(dict(stage='fit_close_grid', memory_available_mb=resources())), flush=True)
    pathfit = fit
    maximum = CONFIG['maximum_pooled_path_fit_rows']//6
    if len(pathfit) > maximum: pathfit = pathfit[np.linspace(0, len(pathfit)-1, maximum, dtype=int)]
    path_model = XGBRegressor(**CONFIG['path'], callbacks=[MemoryGuard()]).fit(expand(x[pathfit]), data['path'][pathfit].ravel())
    path_model.save_model(directory/'close-grid.json')
    def pred(ids):
        return path_model.predict(expand(x[ids])).reshape(len(ids), 6, 3)
    qc = pred(bc); qt = pred(test)
    crossed = float((np.diff(qt, axis=2) < 0).any(axis=(1, 2)).mean())
    offset = correction(qc, data['path'][bc])
    base_shape = np.quantile(data['path'][pc], [.1, .5, .9], axis=0).T
    base_cal = np.tile(base_shape, (len(bc), 1, 1)); base_test = np.tile(base_shape, (len(test), 1, 1))
    base_offset = correction(base_cal, data['path'][bc])
    scale, mark = data['scale'][test, None, None], data['mark'][test, None, None]
    q = mark+scale*corrected(qt, offset); baseline = mark+scale*corrected(base_test, base_offset)
    actual = data['actual_path'][test]; candidate_scores = path_scores(q, actual); baseline_scores = path_scores(baseline, actual)
    intervals = {k: paired_interval(baseline_scores[k]-candidate_scores[k], data['origins'][test]) for k in ('mae', 'band_score')}
    path = dict(targets=len(test), days=len(np.unique(data['origins'][test]//86400_000_000)),
        sequence={k: float(v.mean()) for k, v in candidate_scores.items()},
        mark_baseline={k: float(v.mean()) for k, v in baseline_scores.items()}, gain_intervals=intervals,
        crossed_before_sort_fraction=crossed, joint_band_correction=offset, baseline_correction=base_offset)
    path['exploratory_path_criteria_passed'] = bool(path['targets'] >= 1000 and path['days'] >= 20 and
        path['sequence']['joint_coverage'] >= .75 and path['sequence']['mean_width'] <= path['mark_baseline']['mean_width'] and
        all(v[0] > 0 for v in intervals.values()))
    arrays = dict(origins=data['origins'][test], targets=y[test], features=x[test], scale=data['scale'][test],
        mark=data['mark'][test], sequence=outputs['sequence'], aggregate_control=outputs['aggregate_control'],
        frozen=live, frequency=frequency, actual_path=actual, close_grid=q, baseline_grid=baseline)
    calibration = dict(temperatures=temperatures, joint_band_correction=offset, baseline_shape=base_shape.tolist(),
        baseline_correction=base_offset, feature_names=FEATURE_NAMES)
    report = dict(direction=primary, direction_metrics={k: metrics(v, y[test], data['origins'][test], .6)
        for k, v in dict(**outputs, frozen_live=live, training_frequency=frequency).items()}, path=path,
        counts={k: len(v) for k, v in data['parts'].items()}, rejected_origins=data['rejected'],
        path_fit_parents=len(pathfit), reliable_direction_established=False, reliable_path_established=False,
        published=False, execution_eligible=False)
    return report, arrays, calibration


def main():
    from importlib.metadata import version
    import numpy as np
    from threadpoolctl import threadpool_limits
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--register-only', action='store_true')
    args = parser.parse_args()
    if os.name == 'nt':
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    resources()
    rows, sources = read_sources(PATHS)
    rows = rows[rows['end_us'] <= iso_us(CONFIG['test_end'])]
    protected = {n: hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in PROTECTED}
    names = ('sequence_forecast_study.py', 'advanced_minute_study.py', 'advanced_minute_features.py',
             'historical_direction.py', 'price_range_study.py', 'forecast_study.py', 'minute_comparison.py')
    plan = dict(config=CONFIG, sources=sources, protected_manifests=protected,
        source_fingerprints={n: hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names},
        dependencies={n: version(n) for n in ('numpy', 'xgboost', 'scikit-learn')})
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = ROOT/('sequence-'+identifier); directory.mkdir(parents=True, exist_ok=True)
    p = directory/'plan.json'
    if p.exists():
        old = json.loads(p.read_text()); old.pop('registered_us')
        if old != plan: raise ValueError('Registered experiment changed')
    else:
        with p.open('x', encoding='utf-8') as f: f.write(canonical({**plan, 'registered_us': now_us()}))
    print(canonical(dict(stage='registered', study_id=identifier, directory=str(directory))), flush=True)
    if args.register_only: return
    if any((directory/n).exists() for n in ('report.json', 'aggregate_control.json', 'sequence.json', 'close-grid.json')):
        raise ValueError('Preserve completed or partial fit artifacts; do not silently rerun')
    with threadpool_limits(limits=1):
        data = dataset(rows); del rows; gc.collect()
        print(canonical(dict(stage='dataset', counts={k: len(v) for k, v in data['parts'].items()}, features=len(FEATURE_NAMES))), flush=True)
        report, arrays, calibration = evaluate(data, directory)
    np.savez_compressed(directory/'predictions.npz', **arrays)
    (directory/'calibration.json').write_text(canonical(calibration), encoding='utf-8')
    report.update(study_id=identifier, config=CONFIG,
        artifact_hashes={n: hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in
            ('aggregate_control.json', 'sequence.json', 'close-grid.json', 'predictions.npz', 'calibration.json')},
        protected_manifests_unchanged=all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest() == h for n, h in protected.items()))
    with (directory/'report.json').open('x', encoding='utf-8') as f: f.write(canonical(report))
    print(canonical(dict(stage='complete', study_id=identifier, direction=report['direction'], path=report['path'])), flush=True)


if __name__ == '__main__': main()
