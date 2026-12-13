"""One fixed joint next-colour / six-minute close-path experiment.

One sampled distribution supplies both outputs. It cannot certify an exact
intraminute route, live direction or execution, and never publishes a model.
"""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path

for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'

from .advanced_minute_features import FEATURE_NAMES
from .historical_direction import read_sources, iso_us, CONFIG as DIRECTION_RULES, evidence
from .models import canonical, now_us
from .price_range_study import PATHS, dataset as prefixes, export, paired_interval

CONFIG = dict(version='joint-colour-close-path-v1', instrument='delta:PAXGUSD', frame='5m',
    phase=4, target='Next unopened own-open candle colour plus six subsequent minute closes',
    fit_end='2026-09-01T00:00:00Z', library_end='2026-09-15T00:00:00Z',
    calibration_end='2026-10-01T00:00:00Z', test_end='2026-10-21T08:00:00Z',
    maximum_fit_rows=42000, donors=96, seed=23, quantiles=[.1, .5, .9],
    estimator=dict(max_iter=80, max_leaf_nodes=7, min_samples_leaf=120,
        learning_rate=.05, l2_regularization=20, max_bins=63, early_stopping=False, random_state=23),
    metric_features=['context_60_range', 'volatility_60_to_240', 'prefix_body', 'prefix_range', 'serial_correlation'],
    residuals='Intact seven-dimensional earlier residuals: next open and six closes; no independent horizon sampling',
    simultaneous_band='Calibration quantile of the maximum normalized six-close exceedance; nominal whole-grid coverage 80%',
    direction_temperatures=[.7, 1., 1.5, 2., 3.], confidence_threshold=.6,
    minimum_selected_calls=500, minimum_selected_days=20, minimum_selected_coverage=.05,
    minimum_accuracy_lower=.55, maximum_selected_ece=.08,
    path_minimum_targets=1000, path_minimum_days=20, path_minimum_joint_coverage=.75,
    path_gate='Positive paired seven-day adjusted energy-score and band-score gains over matched mark/trajectory baseline; useful width not manufactured',
    prior_exposure='Related historical outcomes were already inspected; exploratory only',
    availability='Final candle revisions; feature event-time reconstruction, no historical receipt-time proof',
    promotion='Never publish or certify from this screen; no live or held-out trial reset')


def dataset(rows):
    import numpy as np
    d = prefixes(rows)
    keep = d['phases'] == 4
    d = {k: v[keep] for k, v in d.items() if k != 'parts'}
    position = np.searchsorted(rows['start_us'], d['origins'])
    d['actual_path'] = np.column_stack([rows['open'][position+5],
        *[rows['close'][position+j] for j in range(4, 10)]])
    d['path'] = (d['actual_path']-d['mark'][:, None])/d['scale'][:, None]
    d['targets'] = np.where(d['actual_path'][:, -1]-d['actual_path'][:, 0] > .01, 2,
        np.where(d['actual_path'][:, -1]-d['actual_path'][:, 0] < -.01, 0, 1)).astype('int8')
    bounds = [iso_us(CONFIG[k]) for k in ('fit_end', 'library_end', 'calibration_end', 'test_end')]
    d['parts'] = {}; low = -1
    for name, high in zip(('fit', 'library', 'calibration', 'test'), bounds):
        d['parts'][name] = np.flatnonzero((d['origins'] >= low) & (d['label_ends'] < high)); low = high
    return d


def expand(x):
    import numpy as np
    # Seven outputs share one median model, with explicit horizon and open/close type.
    horizon = np.array([1, 1, 2, 3, 4, 5, 6])/6
    return np.column_stack([np.repeat(x, 7, axis=0), np.tile(horizon, len(x)),
                            np.tile([1, 0, 0, 0, 0, 0, 0], len(x))])


def fit(data):
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingRegressor
    ids = data['parts']['fit']; maximum = CONFIG['maximum_fit_rows']//7
    if len(ids) > maximum: ids = ids[np.linspace(0, len(ids)-1, maximum, dtype=int)]
    model = HistGradientBoostingRegressor(loss='quantile', quantile=.5,
        **CONFIG['estimator']).fit(expand(data['x'][ids]), data['path'][ids].ravel())
    return model


def predictions(model, data, ids):
    import numpy as np
    library = data['parts']['library']; fit_ids = data['parts']['fit']
    centre = lambda index: model.predict(expand(data['x'][index])).reshape(-1, 7)
    residual = data['path'][library]-centre(library)
    metric = [FEATURE_NAMES.index(n) for n in CONFIG['metric_features']]
    sigma = np.maximum(.05, data['x'][fit_ids][:, metric].std(axis=0))
    reference = data['x'][library][:, metric]/sigma
    result, baseline = [], []
    medians = centre(ids)
    for i, pos in enumerate(ids):
        distance = ((reference-data['x'][pos, metric]/sigma)**2).sum(axis=1)
        donor = np.argsort(distance, kind='stable')[:CONFIG['donors']]
        result.append(medians[i]+residual[donor])
        baseline.append(data['path'][library][donor])
    return np.array(result), np.array(baseline)


def colour(samples, scales):
    import numpy as np
    body = (samples[:, :, -1]-samples[:, :, 0])*scales[:, None]
    classes = np.where(body > .01, 2, np.where(body < -.01, 0, 1))
    # Fixed unit pseudocounts avoid zero probabilities without discarding flat labels.
    return np.column_stack([(1+(classes == k).sum(axis=1))/(classes.shape[1]+3) for k in range(3)])


def tube(samples, correction=0.):
    import numpy as np
    q = np.quantile(samples[:, :, 1:], [.1, .5, .9], axis=1).transpose(1, 0, 2)
    radius = np.maximum(.01, (q[:, 2]-q[:, 0])/2)
    return np.stack([q[:, 0]-correction*radius, q[:, 1], q[:, 2]+correction*radius], axis=1)


def calibrate_tube(samples, truth):
    import numpy as np
    q = tube(samples); radius = np.maximum(.01, (q[:, 2]-q[:, 0])/2)
    score = np.maximum((q[:, 0]-truth[:, 1:])/radius, (truth[:, 1:]-q[:, 2])/radius).max(axis=1)
    rank = min(1., math.ceil((len(score)+1)*.8)/len(score))
    return max(0., float(np.quantile(score, rank, method='higher')))


def path_scores(samples, bounds, truth):
    import numpy as np
    # Multivariate energy score uses intact close trajectories, not seven marginal scores.
    s = samples[:, :, 1:]; actual = truth[:, 1:]
    energy = []
    for paths, target in zip(s, actual):
        energy.append(np.linalg.norm(paths-target, axis=1).mean()
            -.5*np.linalg.norm(paths[:, None]-paths[None, :], axis=2).mean())
    lo, mid, hi = bounds[:, 0], bounds[:, 1], bounds[:, 2]
    return dict(energy=np.array(energy), median_mae=abs(mid-actual).mean(axis=1),
        mean_width=(hi-lo).mean(axis=1),
        joint_coverage=((lo <= actual) & (actual <= hi)).all(axis=1).astype(float),
        marginal_coverage=((lo <= actual) & (actual <= hi)).mean(axis=1),
        band_score=(hi-lo+10*np.maximum(lo-actual, 0)+10*np.maximum(actual-hi, 0)).mean(axis=1))


def frozen_direction(data, ids):
    import numpy as np
    from .research_features import portable_predict, calibrated
    root = Path('data/forecast-research'); manifest = json.loads((root/'minute-current.json').read_text())
    bundle = json.loads(gzip.decompress((root/manifest['directory']/manifest['file']).read_bytes()))
    head = bundle['heads']['next']; model = head['model']
    result = []
    for pos in ids:
        body = data['x'][pos, 17]*data['scale'][pos]
        cls = 2 if body > .01 else 0 if body < -.01 else 1
        raw = model['table'][9+cls] if model['kind'] == 'prefix_frequency' else portable_predict(model, data['x'][pos])
        result.append(calibrated(raw, head['temperature']))
    return np.array(result)


def evaluate(data):
    import numpy as np
    from .forecast_study import temperature, brier
    fit_ids, lib, cal, test = [data['parts'][k] for k in ('fit', 'library', 'calibration', 'test')]
    if min(len(fit_ids), len(lib), len(cal), len(test)) < 500: raise ValueError('Insufficient separated periods')
    print('Fitting one pooled joint median model', flush=True); model = fit(data)
    print('Calibrating intact residual trajectories', flush=True)
    cs, bs = predictions(model, data, cal)
    raw_p = colour(cs, data['scale'][cal]); temps = CONFIG['direction_temperatures']
    temp = min(temps, key=lambda t: brier(temperature(raw_p, t), data['targets'][cal]).mean())
    correction = calibrate_tube(cs, data['path'][cal]); baseline_correction = calibrate_tube(bs, data['path'][cal])
    print('Scoring the fixed final period once', flush=True)
    sample, control = predictions(model, data, test)
    p = temperature(colour(sample, data['scale'][test]), temp)
    prior = (np.bincount(data['targets'][fit_ids], minlength=3)+1)/(len(fit_ids)+3)
    frequency = np.tile(prior, (len(test), 1)); frozen = frozen_direction(data, test)
    cfg = {**DIRECTION_RULES, 'family_alpha': .025, 'minimum_selected_calls': 500, 'minimum_selected_days': 20}
    direction = evidence(dict(targets=data['targets'][test], origins=data['origins'][test],
        selected_policy=p, training_frequency=frequency, prefix_frequency=frozen), cfg)
    if direction['selected_coverage'] < .05:
        direction['reasons'].append('selected_coverage_below_5_percent')
        direction['historical_criteria_passed'] = False
    q = tube(sample, correction); qb = tube(control, baseline_correction)
    scale, mark = data['scale'][test], data['mark'][test]
    absolute = lambda v: mark[:, None, None]+scale[:, None, None]*v
    sample, control, q, qb = map(absolute, (sample, control, q, qb))
    candidate_scores = path_scores(sample, q, data['actual_path'][test])
    baseline_scores = path_scores(control, qb, data['actual_path'][test])
    path = dict(targets=len(test), dates=len(np.unique(data['origins'][test]//86400_000_000)),
        candidate={k: float(v.mean()) for k, v in candidate_scores.items()},
        baseline={k: float(v.mean()) for k, v in baseline_scores.items()})
    path['gain_intervals'] = {k: paired_interval(baseline_scores[k]-candidate_scores[k], data['origins'][test])
                              for k in ('energy', 'band_score')}
    path['exploratory_path_criteria_passed'] = bool(path['targets'] >= 1000 and path['dates'] >= 20
        and path['candidate']['joint_coverage'] >= .75
        and all(v[0] > 0 for v in path['gain_intervals'].values()))
    report = dict(counts={k: len(v) for k, v in data['parts'].items()}, temperature=float(temp),
        joint_correction=correction, baseline_correction=baseline_correction,
        direction=direction, path=path, reliable_direction_established=False, reliable_path_established=False,
        execution_eligible=False, published=False)
    numeric = dict(model=export(model), feature_names=FEATURE_NAMES+['horizon_fraction', 'next_open_target'],
        donor_features=data['x'][lib], donor_residuals=data['path'][lib])
    arrays = dict(origins=data['origins'][test], targets=data['targets'][test], actual_path=data['actual_path'][test],
        probabilities=p, frozen_probabilities=frozen, frequency=frequency, samples=sample,
        baseline_samples=control, tube=q, baseline_tube=qb)
    return report, numeric, arrays


def run():
    import numpy as np
    if os.name == 'nt':
        import ctypes
        k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
    rows, sources = read_sources(PATHS); rows = rows[rows['end_us'] <= iso_us(CONFIG['test_end'])]
    root = Path('data/forecast-research')
    protected = {n: hashlib.sha256((root/n).read_bytes()).hexdigest() for n in
                 ('minute-current.json', 'flow-current.json', 'current.json', 'price-range-current.json')}
    plan = dict(config=CONFIG, sources=sources, protected_manifests=protected,
        fingerprints={n: hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in
          ('joint_path_study.py', 'price_range_study.py', 'advanced_minute_features.py', 'advanced_minute_study.py')})
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = root/('joint-path-'+identifier); directory.mkdir(parents=True, exist_ok=True)
    path = directory/'plan.json'
    if not path.exists(): path.write_text(canonical({**plan, 'registered_us': now_us()}), encoding='utf-8')
    print('Registered '+str(directory), flush=True)
    if (directory/'report.json').exists(): raise ValueError('Completed report cannot be overwritten')
    data = dataset(rows); print(str({k: len(v) for k, v in data['parts'].items()}), flush=True)
    report, numeric, arrays = evaluate(data)
    np.savez_compressed(directory/'predictions.npz', **arrays)
    np.savez_compressed(directory/'donors.npz', features=numeric.pop('donor_features'), residuals=numeric.pop('donor_residuals'))
    (directory/'numeric-model.json.gz').write_bytes(gzip.compress(canonical(numeric).encode(), mtime=0))
    report.update(study_id=identifier, config=CONFIG,
        artifact_hashes={n: hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in
                         ('predictions.npz', 'donors.npz', 'numeric-model.json.gz')},
        protected_manifests_unchanged=all(hashlib.sha256((root/n).read_bytes()).hexdigest() == v for n, v in protected.items()))
    (directory/'report.json').write_text(canonical(report), encoding='utf-8'); print(canonical(report), flush=True)


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args(); run()
