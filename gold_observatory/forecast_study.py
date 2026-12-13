"""Isolated, registered chronological PAXG study. Never imported by live capture.

Fixed candidate set -> two forward selection folds -> disjoint calibration ->
one final test. Safe numeric bundles support optional shadow inference only.
"""
from __future__ import annotations

import os
for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

import argparse
import gzip
import hashlib
import json
import math
import sqlite3
import time
from pathlib import Path

from .models import canonical, now_us
from .research_features import VERSION, FEATURE_NAMES, FRAMES, features, label, portable_predict

CONFIG = {'version': 'paxg-study-v3', 'candidate_set': ['prior', 'logistic', 'trees', 'ensemble'],
          'ensemble': 'Fixed equal-weight logistic and shallow-tree probabilities; selected only by earlier forward folds',
          'origin_sampling': 'nonoverlapping; UTC-day phase rotates through all within-hour candle positions',
          'selection_folds': [[.35, .5], [.5, .65]], 'fit_end': .65,
          'calibration_end': .8, 'neutral_atr_fraction': .1,
          'temperatures': [.7, 1., 1.5, 2., 3.],
          'logistic_C': .25, 'tree_iterations': 60, 'tree_leaves': 7,
          'tree_learning_rate': .05, 'tree_l2': 10, 'tree_min_leaf': 60,
          'minimum_final_origins': 300, 'bootstrap_blocks': 'UTC day',
          'bootstrap_repetitions': 200, 'seed': 17,
          'promotion': 'shadow_only; prospective gate required'}


def study_config(tick):
    # Tick size changes candle-colour labels and volatility floors, so it is
    # part of the immutable experiment identity, not just a CLI input.
    return {**CONFIG, 'verified_tick_size': tick}


def read_cache(path, frame):
    import numpy as np
    duration = FRAMES[frame]['seconds'] * 1_000_000
    dtype = [(k, 'i8' if k.endswith('_us') else 'f8') for k in
             ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume', 'received_us')]
    db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=2)
    try:
        db.execute('BEGIN')
        n = db.execute("SELECT COUNT(*) FROM candles WHERE instrument='delta:PAXGUSD' AND frame=?", (frame,)).fetchone()[0]
        rows = db.execute("SELECT start_s,open,high,low,close,volume,received_us FROM candles WHERE instrument='delta:PAXGUSD' AND frame=? ORDER BY start_s", (frame,))
        values = np.fromiter(((s*1_000_000, s*1_000_000+duration, o, h, l, c, float('nan') if v is None else v, r)
                              for s, o, h, l, c, v, r in rows), dtype=dtype, count=n)
    finally:
        db.close()
    valid = np.ones(len(values), dtype=bool)
    for key in ('open', 'high', 'low', 'close'):
        valid &= np.isfinite(values[key]) & (values[key] > 0)
    valid &= (values['low'] <= np.minimum(values['open'], values['close'])) & (np.maximum(values['open'], values['close']) <= values['high'])
    valid &= (values['start_us'] % duration == 0)
    audit = {'bars': len(values), 'invalid_bars': int((~valid).sum()),
             'missing_intervals': int(np.maximum(0, np.diff(values['start_us']) // duration - 1).sum()),
             'first_us': int(values['start_us'][0]) if len(values) else None,
             'last_us': int(values['end_us'][-1]) if len(values) else None,
             'missing_volume': int((~np.isfinite(values['volume'])).sum()),
             'negative_volume': int((values['volume'] < 0).sum()),
             'source_hash': hashlib.sha256(values.tobytes()).hexdigest(),
             'availability': 'Final downloaded revisions. Historical availability is reconstructed, not proved by receipt timestamps.',
             'volume_basis': 'Provider total contracts; not aggressor buy/sell',
             'excluded_features': {'captured_buy_sell': 'Sequence, duplicate and capture coverage not verified for this dataset',
                                   'book_depth': 'No continuous historical full-depth path in candle cache',
                                   'open_interest': 'No aligned audited historical series in this study'}}
    # Invalid rows remain visible in the audit; their absence creates gaps.
    return values[valid], audit


def dataset(rows, frame, tick):
    import numpy as np
    cfg = FRAMES[frame];horizon = cfg['maximum_step']
    examples = []
    last_origin = -horizon
    for origin in range(59, len(rows) - horizon):
        # Fixed-stride samples cover one minute-of-hour only. Rotate phase by
        # UTC day without inspecting prices/outcomes, preserving label separation.
        phase = (int(rows[origin]['end_us']) // 86_400_000_000) % horizon
        if origin % horizon != phase or origin-last_origin < horizon:
            continue
        future = rows[origin + 1:origin + horizon + 1]
        if any(int(a['end_us']) != int(b['start_us']) for a, b in zip(rows[origin:origin+horizon], future)):
            continue
        f = features(rows[origin - 59:origin + 1], tick)
        if f:
            examples.append((origin, f))
            last_origin = origin
    if not examples:
        raise ValueError('No contiguous research examples')
    indices = np.asarray([i for i, _ in examples], dtype='int64')
    x = np.asarray([f['values'] for _, f in examples], dtype='float64')
    scales = np.asarray([f['scale'] for _, f in examples])
    targets = {}
    for step in cfg['steps']:
        changes = rows['close'][indices + step] - rows['close'][indices]
        targets['direction_' + str(step)] = np.asarray([label(v, f['neutral_band']) for v, (_, f) in zip(changes, examples)])
    targets['candle_2'] = np.asarray([label(float(rows[i+2]['close'] - rows[i+2]['open']), tick) for i in indices])
    deltas = np.column_stack([(rows['close'][indices + h] - rows['close'][indices]) / scales for h in range(1, horizon + 1)])
    return {'x': x, 'indices': indices, 'scales': scales, 'targets': targets, 'deltas': deltas,
            'origins': rows['end_us'][indices], 'label_ends': rows['end_us'][indices+horizon]}


def partition(data, train_fraction, end_fraction, total=None):
    """Purge labels, not just feature rows, at every chronological boundary."""
    import numpy as np
    n = len(data['x']);total = total or n
    start = int(total * train_fraction);end = int(total * end_fraction)
    if not 1 <= start < end <= n:
        raise ValueError('Insufficient chronological partitions')
    train = np.flatnonzero(data['label_ends'][:start] < data['origins'][start])
    evaluation = np.arange(start, end)
    if end < n:
        evaluation = evaluation[data['label_ends'][evaluation] < data['origins'][end]]
    return train, evaluation


def classifier(kind, x, y):
    import numpy as np
    if kind == 'prior' or len(np.unique(y)) < 2:
        return {'kind': 'prior', 'probabilities': ((np.bincount(y, minlength=3)+1)/(len(y)+3)).tolist()}
    if kind == 'ensemble':
        return {'kind':'ensemble','weights':[.5,.5],
                'members':[classifier('logistic',x,y),classifier('trees',x,y)]}
    if kind == 'logistic':
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        return make_pipeline(StandardScaler(), LogisticRegression(C=CONFIG['logistic_C'], max_iter=200)).fit(x, y)
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_iter=60, learning_rate=.05, max_leaf_nodes=7,
            min_samples_leaf=60, l2_regularization=10, max_bins=63, early_stopping=False, random_state=17).fit(x, y)


def probabilities(model, x):
    import numpy as np
    if isinstance(model, dict):
        if model.get('kind')=='ensemble':
            return sum(w*probabilities(m,x) for w,m in zip(model['weights'],model['members']))
        return np.tile(model['probabilities'], (len(x), 1))
    p = np.zeros((len(x), 3));p[:, model.classes_.astype(int)] = model.predict_proba(x)
    return p


def temperature(p, value):
    import numpy as np
    logits = np.log(np.maximum(1e-9, p))/value
    logits -= logits.max(axis=1, keepdims=True)
    q = np.exp(logits)
    return q / q.sum(axis=1, keepdims=True)


def brier(p, y):
    import numpy as np
    return ((p - np.eye(3)[y])**2).sum(axis=1)


def metrics(p, y, origins, baseline):
    import numpy as np
    loss = brier(p, y);base = brier(baseline, y)
    improvements = base - loss
    days = origins // 86_400_000_000
    day_ids = np.unique(days)
    daily = [(float(improvements[days == d].sum()), int((days == d).sum())) for d in day_ids]
    rng = np.random.default_rng(17);bootstrap = []
    for _ in range(CONFIG['bootstrap_repetitions']):
        sample = rng.integers(0, len(daily), size=len(daily))
        bootstrap.append(sum(daily[i][0] for i in sample)/sum(daily[i][1] for i in sample))
    bins = []
    for low in (0., .2, .4, .6, .8):
        group = (p[:, 2] >= low) & ((p[:, 2] < low + .2) if low < .8 else (p[:, 2] <= 1))
        if group.any():
            bins.append({'lower': low, 'count': int(group.sum()), 'probability': float(p[group, 2].mean()),
                         'observed_up': float((y[group] == 2).mean())})
    # Report uncertainty and calibration separately from raw hit rate.
    return {'origins': len(y), 'brier': float(loss.mean()), 'baseline_brier': float(base.mean()),
            'brier_skill': float(1 - loss.mean()/base.mean()) if base.mean() else None,
            'accuracy': float((p.argmax(axis=1) == y).mean()),
            'log_loss': float(-np.log(np.maximum(1e-9, p[np.arange(len(y)), y])).mean()),
            'improvement_interval95': [float(v) for v in np.quantile(bootstrap, [.025, .975])],
            'calibration_bins': bins,
            'ece_up': sum(b['count']*abs(b['probability']-b['observed_up']) for b in bins)/len(y)}


def export_model(model):
    if isinstance(model, dict):
        if model.get('kind')=='ensemble':
            return {**model,'members':[export_model(m) for m in model['members']]}
        return model
    if hasattr(model, 'steps'):
        scaler, estimator = model.steps[0][1], model.steps[1][1]
        value = {'mean': scaler.mean_.tolist(), 'scale': scaler.scale_.tolist()}
        if hasattr(estimator, 'classes_'):
            return {**value, 'kind': 'logistic', 'classes': estimator.classes_.astype(int).tolist(),
                    'coefficients': estimator.coef_.tolist(), 'intercepts': estimator.intercept_.tolist()}
        return {**value, 'kind': 'ridge', 'coefficients': estimator.coef_.tolist(), 'intercept': float(estimator.intercept_)}
    stages = []
    for stage in model._predictors:
        stages.append([[[float(n['value']), int(n['feature_idx']), float(n['num_threshold']),
                         int(n['left']), int(n['right']), bool(n['is_leaf'])] for n in tree.nodes] for tree in stage])
    return {'kind': 'trees', 'classes': model.classes_.astype(int).tolist(),
            'baseline': model._baseline_prediction.reshape(-1).tolist(), 'stages': stages}


def evaluate(rows, frame, tick, *, progress=print, minimum_origins=1500):
    import numpy as np
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    data = dataset(rows, frame, tick);x = data['x'];n = len(x)
    if n < minimum_origins:
        raise ValueError(f'Need at least 1,500 non-overlapping contiguous origins; {frame} has {n}.')
    train, calibration = partition(data, .65, .8)
    _, final = partition(data, .8, 1.)
    if not (data['label_ends'][train].max() < data['origins'][calibration].min()
            and data['label_ends'][calibration].max() < data['origins'][final].min()):
        raise AssertionError('Chronological leakage across label boundaries')
    selection = {head: {kind: [] for kind in CONFIG['candidate_set']} for head in data['targets']}
    point_selection = {step: {'zero': [], 'ridge': []} for step in range(FRAMES[frame]['maximum_step'])}
    for a, b in CONFIG['selection_folds']:
        fit, valid = partition(data, a, b)
        progress(canonical({'stage': 'selection', 'frame': frame, 'fit': len(fit), 'validation': len(valid)}), flush=True)
        for head, y in data['targets'].items():
            for kind in CONFIG['candidate_set']:
                model = classifier(kind, x[fit], y[fit])
                selection[head][kind].append(float(brier(probabilities(model, x[valid]), y[valid]).mean()))
        for h in point_selection:
            y = data['deltas'][:, h]
            model = make_pipeline(StandardScaler(), Ridge(alpha=100)).fit(x[fit], y[fit])
            point_selection[h]['zero'].append(float(np.abs(y[valid]).mean()))
            point_selection[h]['ridge'].append(float(np.abs(model.predict(x[valid])-y[valid]).mean()))
    heads = {}
    for head, y in data['targets'].items():
        chosen = min(CONFIG['candidate_set'], key=lambda k: sum(selection[head][k])/len(selection[head][k]))
        model = classifier(chosen, x[train], y[train])
        cal = probabilities(model, x[calibration]);base_model = classifier('prior', x[train], y[train])
        best_t = min(CONFIG['temperatures'], key=lambda t: float(-np.log(np.maximum(1e-9, temperature(cal, t)[np.arange(len(calibration)), y[calibration]])).mean()))
        p = temperature(probabilities(model, x[final]), best_t)
        result = metrics(p, y[final], data['origins'][final], probabilities(base_model, x[final]))
        exported = export_model(model)
        # Native vs portable parity is required before any artifact is published.
        native = probabilities(model, x[final[:8]])
        portable = np.asarray([portable_predict(exported, row) for row in x[final[:8]]])
        if not np.allclose(native, portable, atol=1e-8):
            raise ValueError('Portable classifier differs from native model')
        passes = chosen != 'prior' and len(final) >= 300 and result['improvement_interval95'][0] > 1e-6 and result['ece_up'] <= .08
        heads[head] = {'model': exported, 'temperature': best_t, 'baseline': base_model['probabilities'],
                       'selection': selection[head], 'selected': chosen, 'test': result,
                       'research_gate_passed': bool(passes), 'live_validated': False}
        progress(canonical({'stage': 'final_test', 'frame': frame, 'head': head, 'selected': chosen,
                            'brier_skill': result['brier_skill'], 'research_gate_passed': bool(passes)}), flush=True)
    price_heads = {}
    for h in point_selection:
        chosen = min(('zero', 'ridge'), key=lambda k: sum(point_selection[h][k])/len(point_selection[h][k]))
        y = data['deltas'][:, h]
        model = make_pipeline(StandardScaler(), Ridge(alpha=100)).fit(x[train], y[train]) if chosen == 'ridge' else None
        pred = lambda ids: model.predict(x[ids]) if model else np.zeros(len(ids))
        residuals = np.abs(pred(calibration)-y[calibration])
        radii = [float(np.quantile(residuals, q, method='higher')) for q in (.5, .8)]
        errors = np.abs(pred(final)-y[final]);dollars = errors*data['scales'][final]
        baseline = np.abs(y[final])*data['scales'][final]
        price_heads[str(h+1)] = {'model': export_model(model) if model else {'kind': 'zero'},
                'radius50': radii[0], 'radius80': radii[1], 'selection': point_selection[h],
                'test': {'origins': len(final), 'mae': float(dollars.mean()), 'baseline_mae': float(baseline.mean()),
                         'coverage50': float((errors <= radii[0]).mean()), 'coverage80': float((errors <= radii[1]).mean())}}
    # Intact paths come only from the fitted training partition, never calibration/test.
    library_ids = train[np.linspace(0, len(train)-1, min(256, len(train))).astype(int)]
    library = []
    for j in library_ids:
        i = int(data['indices'][j]);reference = float(rows[i]['close']);scale = float(data['scales'][j])
        library.append({'features': x[j].tolist(), 'origin_end_us': int(rows[i]['end_us']),
                        'points': [{k: (float(b[k])-reference)/scale for k in ('open', 'high', 'low', 'close')}
                                   for b in rows[i+1:i+FRAMES[frame]['maximum_step']+1]]})
    return {'schema': 'candlex-shadow-v1', 'version': CONFIG['version'], 'instrument': 'delta:PAXGUSD', 'timeframe': frame,
            'tick_size': tick, 'feature_names': FEATURE_NAMES, 'heads': heads, 'price_heads': price_heads,
            'path_library': library, 'feature_mean': x[train].mean(axis=0).tolist(),
            'feature_scale': np.maximum(x[train].std(axis=0), .01).tolist(),
            'feature_low': np.quantile(x[train], .001, axis=0).tolist(),
            'feature_high': np.quantile(x[train], .999, axis=0).tolist(),
            'partitions': {'origins': n, 'train': len(train), 'calibration': len(calibration), 'test': len(final),
                           'trained_through_us': int(data['label_ends'][train].max()),
                           'calibrated_through_us': int(data['label_ends'][calibration].max()),
                           'test_start_us': int(data['origins'][final].min()),
                           'test_end_us': int(data['label_ends'][final].max()), 'minimum_origin_gap_bars': FRAMES[frame]['maximum_step'],
                           'sampled_phases': sorted(set((data['indices']%FRAMES[frame]['maximum_step']).tolist()))},
            'research_gate_passed': all(v['research_gate_passed'] for v in heads.values()),
            'execution_eligible': False, 'promotion_status': 'shadow_only',
            'availability': 'Final-revision reconstruction, not a verified as-received historical replay'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', default='data/candle-downloads/history-cache.sqlite3')
    parser.add_argument('--root', default='data/forecast-research')
    parser.add_argument('--tick', type=float, required=True)
    parser.add_argument('--publish-shadow', action='store_true', help='Publish numeric bundles to the research-only view; never enable orders')
    args = parser.parse_args()
    if not math.isfinite(args.tick) or args.tick <= 0:
        parser.error('Verified positive tick size required')
    if os.name == 'nt':
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
    from threadpoolctl import threadpool_limits
    from importlib.metadata import version
    root = Path(args.root);root.mkdir(parents=True, exist_ok=True)
    registry = sqlite3.connect(root/'experiments.sqlite3', timeout=3)
    registry.execute('CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY,created_us INTEGER,config_hash TEXT,data_hash TEXT,status TEXT,output TEXT)')
    arrays, audits = {}, {}
    for frame in FRAMES:
        arrays[frame], audits[frame] = read_cache(args.cache, frame)
    config = study_config(args.tick)
    config_hash = hashlib.sha256(canonical(config).encode()).hexdigest()
    data_hash = hashlib.sha256(canonical(audits).encode()).hexdigest()
    identifier = hashlib.sha256((config_hash+data_hash).encode()).hexdigest()[:20]
    dest = root/('study-'+identifier)
    if dest.exists():
        parser.exit(2, 'This registered study already exists; results are not overwritten or retuned.\n')
    dest.mkdir()
    prior = registry.execute('SELECT COUNT(*) FROM experiments WHERE data_hash=?', (data_hash,)).fetchone()[0]
    registry.execute('INSERT INTO experiments VALUES(?,?,?,?,?,?)', (identifier,now_us(),config_hash,data_hash,'started',str(dest)))
    registry.commit()
    report = {'id': identifier, 'config': config, 'config_hash': config_hash, 'data_hash': data_hash, 'audit': audits,
              'prior_registered_uses_of_dataset': prior, 'holdout_status': 'first_registered_study' if not prior else 'reused_dataset',
              'dependencies': {p: version(p) for p in ('numpy','scipy','scikit-learn')}, 'frames': {},
              'foundation_models': {'timesfm_2_5': 'Not run on this memory-constrained host', 'chronos_2': 'Not run on this memory-constrained host'},
              'execution_eligible': False, 'promoted': False}
    try:
        files = {}
        with threadpool_limits(limits=1):
            for frame in FRAMES:
                bundle = evaluate(arrays.pop(frame), frame, args.tick)
                bundle.update(study_id=identifier, data_hash=data_hash, created_us=now_us())
                bundle['test_period_reused'] = bool(prior)
                if prior:
                    for head in bundle['heads'].values():
                        head['retrospective_thresholds_passed'] = head['research_gate_passed']
                        head['research_gate_passed'] = False
                    bundle['research_gate_passed'] = False
                body = gzip.compress(canonical(bundle).encode(), compresslevel=3, mtime=0)
                name = frame+'.json.gz';(dest/name).write_bytes(body)
                files[frame] = {'file': name, 'sha256': hashlib.sha256(body).hexdigest()}
                report['frames'][frame] = {k: v for k,v in bundle.items() if k not in ('heads','price_heads','path_library','feature_low','feature_high','feature_mean','feature_scale')}
                report['frames'][frame]['heads'] = {k: {a:b for a,b in v.items() if a!='model'} for k,v in bundle['heads'].items()}
                report['frames'][frame]['price_heads'] = {k: v['test'] for k,v in bundle['price_heads'].items()}
        (dest/'report.json').write_text(canonical(report)+'\n', encoding='utf-8')
        manifest = {'schema':'candlex-shadow-v1','study_id':identifier,'directory':dest.name,'files':files,
                    'report_sha256':hashlib.sha256((dest/'report.json').read_bytes()).hexdigest(),'execution_eligible':False}
        (dest/'manifest.json').write_text(canonical(manifest)+'\n',encoding='utf-8')
        if args.publish_shadow:
            pending = root/'current.pending.json';pending.write_text(canonical(manifest)+'\n',encoding='utf-8');pending.replace(root/'current.json')
        registry.execute("UPDATE experiments SET status='finished' WHERE id=?", (identifier,));registry.commit()
        print(canonical({'stage':'complete','directory':str(dest),'study_id':identifier,'promoted':False}),flush=True)
    except BaseException:
        registry.execute("UPDATE experiments SET status='failed' WHERE id=?", (identifier,));registry.commit()
        raise
    finally:
        registry.close()


if __name__ == '__main__':
    main()
