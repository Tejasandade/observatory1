"""Pre-registered richer minute models, with a frozen incumbent comparison.

Training is isolated from capture. Numeric export only, no pickled estimators.
No candidate is selected on the final or later evaluation results.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path

for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

from .advanced_minute_features import CONTEXT, FEATURE_NAMES, HORIZONS, advanced_features
from .minute_features import MINUTE, PARENT
from .minute_study import conditional, read_minutes
from .models import canonical

CONFIG = {'schema': 'candlex-minute-v2', 'version': 'minute-multiscale-v2',
    'instrument': 'delta:PAXGUSD', 'timeframe': '5m', 'context_minutes': CONTEXT,
    'feature_names': FEATURE_NAMES, 'origin_stride_bars': 3,
    'selection_folds': [[.35, .5], [.5, .65]], 'fit_end': .65, 'calibration_end': .8,
    'candidates': ['prefix_frequency', 'logistic', 'trees', 'ensemble'],
    'ensemble_weights': [.5, .5], 'logistic_C': .1, 'tree_iterations': 100,
    'tree_leaves': 7, 'tree_min_leaf': 120, 'tree_l2': 20, 'tree_learning_rate': .05,
    'temperatures': [.7, 1., 1.5, 2., 3.], 'seed': 23,
    'selective_thresholds': [.55, .6, .65, .7], 'bootstrap_blocks': 'UTC day',
    'label': 'own-open red/flat/green; one verified tick neutral band',
    'availability': 'Final downloaded minute revisions; reconstructed causal prefixes, not receipt-time replay',
    'promotion': 'research only; no orders; incumbent retained unless later comparison supports replacement',
    'later_start': '2026-10-10T00:00:00Z', 'later_end': '2026-10-21T08:00:00Z',
    'later_use': 'frozen comparison only, never fit or calibrate; related 5m outcomes previously inspected'}


def vectors(w, future, phase, tick):
    """Bounded NumPy batch matching the stdlib feature contract exactly."""
    import numpy as np
    o, h, l, c, v = (w[k] for k in ('open', 'high', 'low', 'close', 'volume'))
    po, ph, pl, pc, pv = (future[k][:, :phase] for k in ('open', 'high', 'low', 'close', 'volume'))
    last = c[:, -1]; opening = po[:, 0]; mark = pc[:, -1]
    change = np.diff(c, axis=1)
    tr = np.maximum.reduce([h[:, -20:]-l[:, -20:], abs(h[:, -20:]-c[:, -21:-1]), abs(l[:, -20:]-c[:, -21:-1])])
    scale = np.maximum(tick*2, tr.mean(axis=1))
    rms = lambda a: np.sqrt((a*a).mean(axis=1))
    div = lambda a, b: np.divide(a, b, out=np.zeros_like(a, dtype=float), where=b>0)
    known = lambda a: np.isfinite(a).all(axis=1) & (a>=0).all(axis=1)
    known21 = known(v[:, -21:]); mv = np.where(known21, v[:, -21:-1].mean(axis=1), 0.)
    vol = rms(change[:, -20:]); recent = rms(change[:, -5:]); distance = abs(change[:, -20:]).sum(axis=1)
    second = w['end_us'][:, -1]/1e6
    day = 2*np.pi*(second % 86400)/86400; week = 2*np.pi*(second % 604800)/604800
    vals = [(last-c[:, -1-lag])/scale for lag in (1, 3, 6, 12, 24)]
    vals += [(last-o[:, -1])/scale, (h[:, -1]-l[:, -1])/scale,
        (last-l[:, -1])/np.maximum(tick, h[:, -1]-l[:, -1])-.5,
        np.where(vol>0, np.minimum(5, div(recent, vol)), 1.), div(abs(last-c[:, -21]), distance),
        np.where(known21, np.minimum(10, div(v[:, -1], mv)), 0.), (~known21 | (mv<=0)).astype(float),
        np.sin(day), np.cos(day), np.sin(week), np.cos(week)]
    # v1 prefix volume uses the immediately preceding 20 context minutes.
    allv = np.concatenate([v[:, -20:], pv], axis=1); kp = known(allv)
    mvp = np.where(kp, v[:, -20:].mean(axis=1), 0.)
    lo = pl.min(axis=1); hi = ph.max(axis=1); body = (mark-opening)/scale
    vals += [np.full(len(w), phase/5), body, (hi-lo)/scale, (mark-lo)/np.maximum(tick, hi-lo)-.5,
        np.where(kp, np.minimum(10, div(pv.sum(axis=1), mvp*phase)), 0.), (~kp | (mvp<=0)).astype(float),
        (opening-last)/scale, (mark-po[:, -1])/scale]
    for n in HORIZONS:
        low = l[:, -n:].min(axis=1); high = h[:, -n:].max(axis=1)
        vals.extend([(last-o[:, -n])/(scale*np.sqrt(n)), (high-low)/(scale*np.sqrt(n)),
            (last-low)/np.maximum(tick, high-low)-.5, rms(change[:, -min(n, 239):])/scale])
    path = np.concatenate([opening[:, None], pc], axis=1)
    dist = abs(np.diff(path, axis=1)).sum(axis=1)
    upper = hi-np.maximum(opening, mark); lower = np.minimum(opening, mark)-lo
    a = change[:, -21:-1]; b = change[:, -20:]
    denom = np.sqrt((a*a).sum(axis=1)*(b*b).sum(axis=1))
    r5 = h[:, -5:].max(axis=1)-l[:, -5:].min(axis=1)
    r60 = h[:, -60:].max(axis=1)-l[:, -60:].min(axis=1)
    wick = ((np.minimum(o[:, -20:], c[:, -20:])-l[:, -20:])
        -(h[:, -20:]-np.maximum(o[:, -20:], c[:, -20:]))).mean(axis=1)/scale
    kv = known(v); kv60 = known(v[:, -60:])
    vals += [np.clip((mark-opening)/np.maximum(tick, vol*np.sqrt(5-phase)), -20, 20),
        div(abs(mark-opening), dist), (lower-upper)/scale, (pc[:, 0]-opening)/scale, (mark-pc[:, 0])/scale,
        np.where(known(pv), np.minimum(10, div(pv[:, -1]*phase, pv.sum(axis=1))), 0.), wick,
        div((a*b).sum(axis=1), denom), np.minimum(10, div(rms(change[:, -60:]), rms(change))),
        np.minimum(10, div(r5, r60)),
        np.where(kv60, np.minimum(10, div(v[:, -5:].mean(axis=1), v[:, -60:].mean(axis=1))), 0.),
        np.where(kv, np.minimum(10, div(v[:, -60:].mean(axis=1), v.mean(axis=1))), 0.),
        (change[:, -20:]>tick).mean(axis=1), ((pc-po)>tick).mean(axis=1),
        np.copysign(np.minimum(100, body*body), body), np.full(len(w), (5-phase)/5), (~kv).astype(float)]
    return np.column_stack(vals)


def dataset(rows, tick):
    import numpy as np
    indices = np.arange(CONTEXT, len(rows)-9)
    start = rows['start_us'][indices]
    indices = indices[(start % PARENT == 0) & ((start//PARENT) % 3 == (start//86_400_000_000) % 3)]
    capacity = len(indices)*4
    x = np.empty((capacity, len(FEATURE_NAMES)), dtype='float64')
    origins = np.empty(capacity, dtype='int64'); ends = origins.copy(); phases = origins.copy(); keys = origins.copy()
    targets = np.empty((capacity, 2), dtype='int8'); count = 0; skipped = 0
    for offset in range(0, len(indices), 512):
        ids = indices[offset:offset+512]
        window = rows[ids[:, None]+np.arange(-CONTEXT, 10)]
        valid = (np.diff(window['start_us'], axis=1)==MINUTE).all(axis=1)
        for k in ('open', 'high', 'low', 'close'):
            valid &= (np.isfinite(window[k]) & (window[k]>0)).all(axis=1)
        valid &= ((window['low']<=np.minimum(window['open'], window['close']))
            & (np.maximum(window['open'], window['close'])<=window['high'])).all(axis=1)
        skipped += int((~valid).sum()); window = window[valid]; ids = ids[valid]
        if not len(ids): continue
        context = window[:, :CONTEXT]; future = window[:, CONTEXT:]
        ys = np.column_stack([np.where(future['close'][:, j+4]-future['open'][:, j]>tick, 2,
            np.where(future['close'][:, j+4]-future['open'][:, j]<-tick, 0, 1)) for j in (0, 5)])
        size = len(ids)*4
        for phase in (1, 2, 3, 4):
            dest = slice(count+phase-1, count+size, 4)
            x[dest] = vectors(context, future, phase, tick)
            origins[dest] = rows['start_us'][ids]; ends[dest] = origins[dest]+2*PARENT
            phases[dest] = phase; targets[dest] = ys
            diff = future['close'][:, phase-1]-future['open'][:, 0]
            keys[dest] = (phase-1)*3+np.where(diff>tick, 2, np.where(diff<-tick, 0, 1))
        # Catch divergence between research batching and portable runtime inputs.
        for j in (0, len(ids)-1):
            for phase in (1, 2, 3, 4):
                f = advanced_features(context[j], future[j, :phase], tick)
                if not f or not np.allclose(x[count+j*4+phase-1], f['values'], atol=1e-9, rtol=1e-9):
                    raise ValueError('Batched feature parity failed')
        count += size
    if count < 100: raise ValueError('Insufficient contiguous advanced prefixes')
    return {'x': x[:count], 'origins': origins[:count], 'label_ends': ends[:count],
        'phases': phases[:count], 'keys': keys[:count], 'targets': targets[:count], 'skipped_origins': skipped}


def fit_candidates(x, y):
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.ensemble import HistGradientBoostingClassifier
    if len(np.unique(y)) < 2:
        p = {'kind': 'prior', 'probabilities': ((np.bincount(y, minlength=3)+1)/(len(y)+3)).tolist()}
        return {'logistic': p, 'trees': p, 'ensemble': p}
    linear = make_pipeline(StandardScaler(), LogisticRegression(C=.1, max_iter=300)).fit(x, y)
    trees = HistGradientBoostingClassifier(max_iter=100, learning_rate=.05, max_leaf_nodes=7,
        min_samples_leaf=120, l2_regularization=20, max_bins=63, early_stopping=False, random_state=23).fit(x, y)
    return {'logistic': linear, 'trees': trees,
        'ensemble': {'kind': 'ensemble', 'weights': [.5, .5], 'members': [linear, trees]}}


def phase_report(p, y, data, ids, base):
    import numpy as np
    from .forecast_study import metrics
    result = {}
    for phase in (1, 2, 3, 4):
        mask = data['phases'][ids]==phase; q = p[mask]; truth = y[ids][mask]; b = base[mask]
        r = metrics(q, truth, data['origins'][ids][mask], b)
        r['baseline_accuracy'] = float((b.argmax(axis=1)==truth).mean())
        r['test_days'] = len(np.unique(data['origins'][ids][mask]//86_400_000_000))
        r['research_gate_passed'] = bool(len(truth)>=300 and r['test_days']>=20 and r['improvement_interval95'][0]>1e-6)
        r['selective'] = {}
        for threshold in CONFIG['selective_thresholds']:
            call = (q.max(axis=1)>=threshold) & (q.argmax(axis=1)!=1)
            r['selective'][str(threshold)] = {'calls': int(call.sum()), 'coverage': float(call.mean()),
                'accuracy': float((q[call].argmax(axis=1)==truth[call]).mean()) if call.any() else None}
        result[str(phase)] = r
    return result


def evaluate(data, tick, progress=print):
    import numpy as np
    from .forecast_study import partition, probabilities, export_model, brier, temperature
    from .research_features import portable_predict
    x = data['x']; train, cal = partition(data, .65, .8); _, test = partition(data, .8, 1.)
    heads = {}
    for column, name in enumerate(('forming', 'next')):
        y = data['targets'][:, column]; scores = {k: [] for k in CONFIG['candidates']}
        for a, b in CONFIG['selection_folds']:
            fit, valid = partition(data, a, b); table = np.asarray(conditional(data['keys'][fit], y[fit]))
            scores['prefix_frequency'].append(float(brier(table[data['keys'][valid]], y[valid]).mean()))
            for kind, model in fit_candidates(x[fit], y[fit]).items():
                scores[kind].append(float(brier(probabilities(model, x[valid]), y[valid]).mean()))
            progress(canonical({'head': name, 'selection_fold': [a, b], 'scores': scores}), flush=True)
        chosen = min(scores, key=lambda k: sum(scores[k]))
        table = np.asarray(conditional(data['keys'][train], y[train]))
        model = fit_candidates(x[train], y[train])[chosen] if chosen!='prefix_frequency' else None
        predict = lambda ids: probabilities(model, x[ids]) if model is not None else table[data['keys'][ids]]
        cp = predict(cal); cb = table[data['keys'][cal]]
        loss = lambda q: float(-np.log(np.maximum(1e-9, q[np.arange(len(cal)), y[cal]])).mean())
        temp = min(CONFIG['temperatures'], key=lambda t: loss(temperature(cp, t)))
        bt = min(CONFIG['temperatures'], key=lambda t: loss(temperature(cb, t)))
        p = temperature(predict(test), temp); base = temperature(table[data['keys'][test]], bt)
        exported = export_model(model) if model is not None else {'kind': 'prefix_frequency', 'table': table.tolist()}
        if model is not None and not np.allclose(probabilities(model, x[test[:32]]),
                [portable_predict(exported, row) for row in x[test[:32]]], atol=1e-8):
            raise ValueError('Portable advanced model parity failed')
        phases = phase_report(p, y, data, test, base)
        # Preserve the runtime's existing single-threshold evidence contract.
        for r in phases.values():
            r['selective_thresholds'] = r.pop('selective'); r['selective'] = {'threshold': .7, **r['selective_thresholds']['0.7']}
        prior = (np.bincount(y[train], minlength=3)+1)/(len(train)+3)
        heads[name] = {'model': exported, 'temperature': temp, 'baseline_temperature': bt,
            'baseline_table': table.tolist(), 'frequency_baseline': prior.tolist(), 'selected': chosen,
            'selection': scores, 'phases': phases}
        progress(canonical({'head': name, 'selected': chosen, 'phases': {k: {
            'accuracy': v['accuracy'], 'baseline_accuracy': v['baseline_accuracy'], 'brier': v['brier'],
            'baseline_brier': v['baseline_brier']} for k, v in phases.items()}}), flush=True)
    return {**{k: CONFIG[k] for k in ('schema', 'version', 'instrument', 'timeframe', 'availability')},
        'feature_names': FEATURE_NAMES, 'context_minutes': CONTEXT, 'tick_size': tick, 'heads': heads,
        'feature_low': np.quantile(x[train], .001, axis=0).tolist(),
        'feature_high': np.quantile(x[train], .999, axis=0).tolist(),
        'partitions': {'prefixes': len(x), 'train': len(train), 'calibration': len(cal), 'test': len(test),
            'trained_through_us': int(data['label_ends'][train].max()), 'calibrated_through_us': int(data['label_ends'][cal].max()),
            'test_start_us': int(data['origins'][test].min()), 'test_end_us': int(data['label_ends'][test].max())},
        'execution_eligible': False, 'promotion_status': 'shadow_only'}


def register(root, tick):
    plan = {**CONFIG, 'verified_tick': tick}
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = Path(root)/('minute-'+identifier)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory/'plan.json'
    if path.exists() and path.read_text(encoding='utf-8')!=canonical(plan):
        raise ValueError('Registered plan changed')
    if not path.exists(): path.write_text(canonical(plan), encoding='utf-8')
    return identifier, directory


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', default='data/candle-downloads/history-cache.sqlite3')
    p.add_argument('--root', default='data/forecast-research'); p.add_argument('--tick', type=float, required=True)
    p.add_argument('--register-only', action='store_true'); args = p.parse_args()
    if not 0<args.tick<1: raise ValueError('Verified positive PAXG tick required')
    identifier, directory = register(args.root, args.tick)
    if args.register_only:
        print(canonical({'registered': identifier, 'directory': str(directory)})); return
    if (directory/'model.json.gz').exists(): raise ValueError('Completed experiment cannot be overwritten')
    if os.name=='nt':
        import ctypes
        kernel = ctypes.windll.kernel32; kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000): raise OSError('Research priority failed')
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        rows, audit = read_minutes(args.cache); data = dataset(rows, args.tick)
        print(canonical({'dataset': len(data['x']), 'features': len(FEATURE_NAMES), 'audit': audit}), flush=True)
        result = evaluate(data, args.tick)
    result.update(study_id=identifier, audit={**audit, 'skipped_origins': data['skipped_origins']})
    body = gzip.compress(canonical(result).encode()); (directory/'model.json.gz').write_bytes(body)
    report = {**result, 'heads': {k: {n: v for n, v in h.items() if n not in ('model', 'baseline_table')} for k, h in result['heads'].items()}}
    (directory/'report.json').write_text(canonical(report), encoding='utf-8')
    print(canonical({'study_id': identifier, 'bytes': len(body), 'published': False}), flush=True)


if __name__=='__main__': main()
