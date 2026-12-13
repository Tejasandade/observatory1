"""Fixed, chronological test of completed-minute conditional close ranges.

Price ranges are a different target from candle colour. Previously inspected
historical revisions are exploratory; this experiment cannot certify direction.
"""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path

for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[name] = '1'

from .models import canonical, now_us
from .historical_direction import read_sources, iso_us
from .advanced_minute_features import CONTEXT, FEATURE_NAMES, advanced_features
from .minute_features import MINUTE, PARENT

CONFIG = dict(version='minute-close-quantiles-v1', instrument='delta:PAXGUSD', timeframe='5m',
    phases=[1, 2, 3, 4], quantiles=[.1, .5, .9], context_minutes=CONTEXT,
    fit_end='2026-09-01T00:00:00Z', calibration_end='2026-10-01T00:00:00Z',
    test_end='2026-10-21T08:00:00Z', origin_stride=3, maximum_fit=48000,
    estimator=dict(max_iter=80, max_leaf_nodes=7, min_samples_leaf=120,
        learning_rate=.05, l2_regularization=20, max_bins=63, early_stopping=False, random_state=23),
    target='Next unopened 5m close minus last completed minute close, scaled by pre-parent volatility',
    calibration='Prior calendar month only; separate nonnegative 80% residual correction per checkpoint',
    baseline='Last completed minute mark plus phase-conditional empirical calibration residual quantiles',
    uncertainty='Paired seven-UTC-day blocks; four checkpoint comparisons, family alpha 0.05',
    promotion='Experimental price ranges only if each checkpoint beats matched mark baseline on interval score with adjusted bounds and coverage >=0.75; never directional qualification',
    prior_exposure='Related historical dates and outcomes already inspected; exploratory, not independent confirmation',
    availability='Final downloaded revisions, causal prefix reconstruction, not historical receipt-time replay')
PATHS = ['data/candle-downloads/history-cache.sqlite3',
         'data/forecast-minute-evaluation-20261021/history-cache.sqlite3']


def dataset(rows, tick=.01):
    import numpy as np
    from .advanced_minute_study import vectors
    positions = np.arange(CONTEXT, len(rows)-9)
    starts = rows['start_us'][positions]
    positions = positions[(starts % PARENT == 0) & ((starts//PARENT) % 3 == (starts//86400_000_000) % 3)]
    values = {k: [] for k in ('x', 'origins', 'label_ends', 'phases', 'mark', 'scale', 'actual')}
    for offset in range(0, len(positions), 256):
        ids = positions[offset:offset+256]
        w = rows[ids[:, None]+np.arange(-CONTEXT, 10)]
        valid = (np.diff(w['start_us'], axis=1) == MINUTE).all(axis=1)
        valid &= ((w['end_us']-w['start_us']) == MINUTE).all(axis=1)
        for key in ('open', 'high', 'low', 'close'):
            valid &= (np.isfinite(w[key]) & (w[key] > 0)).all(axis=1)
        valid &= ((w['low'] <= np.minimum(w['open'], w['close'])) &
                  (np.maximum(w['open'], w['close']) <= w['high'])).all(axis=1)
        w = w[valid]; ids = ids[valid]
        if not len(w): continue
        context, future = w[:, :CONTEXT], w[:, CONTEXT:]
        tr = np.maximum(context['high'][:, -20:]-context['low'][:, -20:],
            np.maximum(abs(context['high'][:, -20:]-context['close'][:, -21:-1]),
                       abs(context['low'][:, -20:]-context['close'][:, -21:-1])))
        scale = np.maximum(2*tick, tr.mean(axis=1))
        for phase in CONFIG['phases']:
            x = vectors(context, future, phase, tick)
            f = advanced_features(context[0], future[0, :phase], tick)
            if not np.allclose(x[0], f['values']) or not np.isclose(scale[0], f['scale']):
                raise ValueError('Runtime feature/scale parity failed')
            for key, value in dict(x=x, origins=rows['start_us'][ids],
                label_ends=rows['start_us'][ids]+2*PARENT, phases=np.full(len(ids), phase),
                mark=future['close'][:, phase-1], scale=scale, actual=future['close'][:, 9]).items():
                values[key].append(value)
    result = {k: np.concatenate(v) for k, v in values.items()}
    order = np.lexsort((result['phases'], result['origins']))
    result = {k: v[order] for k, v in result.items()}
    result['y'] = (result['actual']-result['mark'])/result['scale']
    result['parts'] = partitions(result)
    return result


def partitions(data):
    import numpy as np
    a, b, c = [iso_us(CONFIG[k]) for k in ('fit_end', 'calibration_end', 'test_end')]
    s, e = data['origins'], data['label_ends']
    fit = np.flatnonzero(e < a)
    if len(fit) > CONFIG['maximum_fit']:
        fit = fit[np.linspace(0, len(fit)-1, CONFIG['maximum_fit'], dtype=int)]
    return dict(fit=fit, calibration=np.flatnonzero((s >= a) & (e < b)),
                test=np.flatnonzero((s >= b) & (e < c)))


def export(model):
    return dict(baseline=float(model._baseline_prediction.ravel()[0]),
        stages=[[[float(n['value']), int(n['feature_idx']), float(n['num_threshold']),
                 int(n['left']), int(n['right']), bool(n['is_leaf'])] for n in stage[0].nodes]
                for stage in model._predictors])


def correct(raw, truth, phases):
    import numpy as np
    raw = np.sort(raw, axis=1); offsets = {}
    for phase in CONFIG['phases']:
        ids = phases == phase
        residual = np.maximum(raw[ids, 0]-truth[ids], truth[ids]-raw[ids, 2])
        rank = min(1., math.ceil((len(residual)+1)*.8)/len(residual))
        offsets[str(phase)] = max(0., float(np.quantile(residual, rank, method='higher')))
    return offsets


def adjusted(raw, phases, offsets):
    import numpy as np
    value = np.sort(raw, axis=1).copy()
    offset = np.array([offsets[str(int(p))] for p in phases])
    value[:, 0] -= offset; value[:, 2] += offset
    return value


def loss(q, y):
    import numpy as np
    lo, mid, hi = q.T
    score = hi-lo+10*np.maximum(lo-y, 0)+10*np.maximum(y-hi, 0)
    return dict(absolute_error=abs(mid-y), width=hi-lo,
                coverage=((lo <= y) & (y <= hi)).astype(float), interval_score=score)


def paired_interval(gain, origins):
    import numpy as np
    day = origins//86400_000_000
    keys = np.arange(day.min(), day.max()+1)
    daily = np.array([[gain[day == d].sum(), (day == d).sum()] for d in keys])
    rng = np.random.default_rng(23); samples = []
    for _ in range(2000):
        starts = rng.integers(0, len(keys), size=math.ceil(len(keys)/7))
        ids = ((starts[:, None]+np.arange(7)) % len(keys)).ravel()[:len(keys)]
        total, count = daily[ids].sum(axis=0)
        samples.append(total/count)
    return np.quantile(samples, [.05/8, 1-.05/8]).tolist()


def evaluate(data, progress=print):
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingRegressor
    parts = data['parts']; fit, cal, test = [parts[k] for k in ('fit', 'calibration', 'test')]
    if min(len(fit), len(cal), len(test)) < 1000: raise ValueError('Insufficient chronological partitions')
    models = []
    for q in CONFIG['quantiles']:
        progress('Fitting price quantile '+str(q), flush=True)
        models.append(HistGradientBoostingRegressor(loss='quantile', quantile=q,
            **CONFIG['estimator']).fit(data['x'][fit], data['y'][fit]))
    predict = lambda ids: np.column_stack([m.predict(data['x'][ids]) for m in models])
    cp = predict(cal); offsets = correct(cp, data['y'][cal], data['phases'][cal])
    q = adjusted(predict(test), data['phases'][test], offsets)
    base = np.empty_like(q); baseline = {}
    for phase in CONFIG['phases']:
        baseline[str(phase)] = np.quantile(data['y'][cal][data['phases'][cal] == phase], CONFIG['quantiles']).tolist()
        base[data['phases'][test] == phase] = baseline[str(phase)]
    scale, mark, truth = data['scale'][test], data['mark'][test], data['actual'][test]
    q = mark[:, None]+scale[:, None]*q; base = mark[:, None]+scale[:, None]*base
    candidate, control = loss(q, truth), loss(base, truth)
    report = {}; supported = True
    for phase in CONFIG['phases']:
        ids = data['phases'][test] == phase
        gain = control['interval_score'][ids]-candidate['interval_score'][ids]
        interval = paired_interval(gain, data['origins'][test][ids])
        row = dict(targets=int(ids.sum()), days=len(np.unique(data['origins'][test][ids]//86400_000_000)),
            candidate={k: float(v[ids].mean()) for k, v in candidate.items()},
            mark_baseline={k: float(v[ids].mean()) for k, v in control.items()},
            interval_score_gain=float(gain.mean()), gain_family_adjusted_interval=interval)
        row['price_range_gate_passed'] = bool(row['days'] >= 20 and row['targets'] >= 500
            and row['candidate']['coverage'] >= .75 and interval[0] > 0)
        supported &= row['price_range_gate_passed']; report[str(phase)] = row
    bundle = dict(schema='candlex-price-range-v1', version=CONFIG['version'],
        instrument=CONFIG['instrument'], timeframe='5m', feature_names=FEATURE_NAMES, tick_size=.01,
        models=[export(m) for m in models], offsets=offsets, baseline=baseline,
        feature_low=np.quantile(data['x'][fit], .001, axis=0).tolist(),
        feature_high=np.quantile(data['x'][fit], .999, axis=0).tolist(),
        partitions={k: iso_us(CONFIG[n]) for k, n in [('trained_through_us', 'fit_end'),
            ('calibrated_through_us', 'calibration_end'), ('test_end_us', 'test_end')]},
        evidence=report, experimental_price_range_supported=bool(supported),
        directional_accuracy_established=False, execution_eligible=False)
    # Explicit numerical tree export must reproduce the estimator before any use.
    from .price_range_model import predict_numeric
    for i in test[::max(1, len(test)//40)]:
        if not np.allclose([predict_numeric(m, data['x'][i]) for m in bundle['models']], predict(np.array([i]))[0], atol=1e-9):
            raise ValueError('Numeric price export failed parity')
    return (bundle, dict(phases=report, experimental_price_range_supported=bool(supported),
        directional_accuracy_established=False, counts={k: len(v) for k, v in parts.items()}),
        dict(origins=data['origins'][test], phases=data['phases'][test], actual=truth,
             predictions=q, baseline_predictions=base))


def run(register_only=False):
    import numpy as np
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)
    rows, sources = read_sources(PATHS)
    # The reserved later-data study is deliberately excluded.
    rows = rows[rows['end_us'] <= iso_us(CONFIG['test_end'])]
    protected = {name: hashlib.sha256((Path('data/forecast-research')/name).read_bytes()).hexdigest()
                 for name in ('minute-current.json', 'flow-current.json', 'current.json')}
    plan = dict(config=CONFIG, sources=sources, protected_manifests=protected,
        fingerprints={name: hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
            for name in ('price_range_study.py', 'price_range_model.py', 'advanced_minute_features.py', 'advanced_minute_study.py')})
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = Path('data/forecast-research')/('price-range-'+identifier); directory.mkdir(parents=True, exist_ok=True)
    p = directory/'plan.json'
    if not p.exists(): p.write_text(canonical({**plan, 'registered_us': now_us()}), encoding='utf-8')
    print('Registered '+str(directory), flush=True)
    if register_only: return
    if (directory/'report.json').exists(): raise ValueError('Completed study cannot be overwritten')
    data = dataset(rows); print('Partitions '+str({k: len(v) for k, v in data['parts'].items()}), flush=True)
    bundle, report, arrays = evaluate(data)
    bundle['study_id'] = identifier
    raw = gzip.compress(canonical(bundle).encode(), mtime=0)
    (directory/'candidate.json.gz').write_bytes(raw)
    np.savez_compressed(directory/'predictions.npz', **arrays)
    report.update(study_id=identifier, config=CONFIG, candidate_sha256=hashlib.sha256(raw).hexdigest(),
        predictions_sha256=hashlib.sha256((directory/'predictions.npz').read_bytes()).hexdigest(),
        protected_manifests_unchanged=all(hashlib.sha256((Path('data/forecast-research')/n).read_bytes()).hexdigest()==h for n, h in protected.items()),
        execution_eligible=False)
    (directory/'report.json').write_text(canonical(report), encoding='utf-8')
    print(canonical(report), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--register-only', action='store_true')
    run(parser.parse_args().register_only)
