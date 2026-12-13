"""Registered regime-specialist experiment and frozen later-candle replay.

No code in this module is imported by the live chart. No historical or replay
score is a live-issued forecast certificate or authority to place an order.
"""
import argparse
import gzip
import hashlib
import json
import math
import os
import time
from importlib.metadata import version
from pathlib import Path

for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

from .historical_direction import CONFIG as HISTORICAL_CONFIG, DAY, folds, iso_us, metrics, read_sources, utc
from .minute_features import MINUTE, PARENT
from .models import canonical, now_us
from .regime_features import FEATURE_NAMES, HEADS, dataset, evaluation_mask, regime_ids

NAMES = ('training_frequency', 'regime_frequency', 'global_ensemble', 'regime_shrinkage')
REGIMES = ('range_quiet', 'range_active', 'trend_quiet', 'trend_active')
CONFIG = {**HISTORICAL_CONFIG, 'version': 'regime-horizons-v1', 'feature_names': FEATURE_NAMES,
    'heads': HEADS, 'candidates': list(NAMES), 'trend_efficiency_threshold': .35,
    'volatility_split': 'Median of training-only 60-minute price sigma in bps',
    'expert_minimum_rows': 500, 'expert_logistic_C': .05, 'expert_shrinkage_rows': 4000,
    'expert_maximum_weight': .75, 'regime_prior_strength': 300,
    'minimum_selection': 150, 'minimum_calibration': 100,
    'cost_scenarios_bps': [0., 5., 10., 20.], 'bracket_reward_risk': 1.5,
    'family_alpha': .05/3, 'target': 'Separate next-colour and 15/30-minute meaningful movement',
    'test_sampling': 'Nonoverlapping per target; UTC within-hour phase rotates by day',
    'later_test_days': 14, 'later_minimum_candle_coverage': .95, 'later_minimum_days': 10,
    'later_minimum_targets': {'next_colour': 1000, 'move_15m': 500, 'move_30m': 250},
    'promotion': 'Freeze research candidate only; no live model replacement or directional certificate'}


def fingerprints():
    names = ('regime_study.py', 'regime_features.py', 'historical_direction.py',
        'advanced_minute_features.py', 'advanced_minute_study.py', 'minute_features.py',
        'minute_study.py', 'forecast_study.py', 'minute_comparison.py', 'research_features.py')
    return {n: hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names}


def fit_family(x, y, config=CONFIG):
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from .advanced_minute_study import fit_candidates
    global_model = fit_candidates(x, y)['ensemble']
    cut = float(np.median(x[:, 66])); group = regime_ids(x, cut, config['trend_efficiency_threshold'])
    prior = (np.bincount(y, minlength=3)+1)/(len(y)+3)
    experts, weights, frequencies = {}, {}, []
    for r in range(4):
        mask = group==r; n = int(mask.sum())
        counts = np.bincount(y[mask], minlength=3)
        frequencies.append(((counts+config['regime_prior_strength']*prior)/(n+config['regime_prior_strength'])).tolist())
        if n>=config['expert_minimum_rows'] and len(np.unique(y[mask]))>=2:
            experts[str(r)] = make_pipeline(StandardScaler(), LogisticRegression(
                C=config['expert_logistic_C'], max_iter=300)).fit(x[mask], y[mask])
            weights[str(r)] = min(config['expert_maximum_weight'], n/(n+config['expert_shrinkage_rows']))
    return {'global_model': global_model, 'volatility_cut': cut, 'trend_cut': config['trend_efficiency_threshold'],
        'experts': experts, 'expert_weights': weights, 'prior': prior.tolist(), 'regime_frequency': frequencies,
        'fit_regime_counts': {REGIMES[r]: int((group==r).sum()) for r in range(4)}}


def family_predict(family, x):
    import numpy as np
    from .forecast_study import probabilities
    from .minute_comparison import numeric_probabilities
    if family.get('portable'):
        predict = lambda m, xx: numeric_probabilities(m, xx, np.zeros(len(xx), dtype=int))
    else:
        predict = probabilities
    group = regime_ids(x, family['volatility_cut'], family['trend_cut'])
    global_p = predict(family['global_model'], x); specialised = global_p.copy()
    for key, expert in family['experts'].items():
        mask = group==int(key); w = family['expert_weights'][key]
        if mask.any(): specialised[mask] = (1-w)*global_p[mask]+w*predict(expert, x[mask])
    return {'training_frequency': np.tile(family['prior'], (len(x), 1)),
        'regime_frequency': np.asarray(family['regime_frequency'])[group],
        'global_ensemble': global_p, 'regime_shrinkage': specialised}


def portable_family(family):
    from .forecast_study import export_model
    return {**family, 'global_model': export_model(family['global_model']),
        'experts': {k: export_model(v) for k,v in family['experts'].items()}, 'portable': True}


def partitions(data, window, head):
    import numpy as np
    from .historical_direction import split
    ends = data['origins']+HEADS[head]['end_minutes']*MINUTE
    parts = split({'origins': data['origins'], 'label_ends': ends}, window)
    sample = evaluation_mask(data['origins'], HEADS[head]['span_minutes'])
    for name in ('selection', 'calibration', 'test'):
        parts[name] = parts[name][sample[parts[name]]]
    return parts, ends


def train_head(data, window, head, config=CONFIG, trainer=fit_family):
    import numpy as np
    from .forecast_study import brier, temperature
    parts, ends = partitions(data, window, head)
    needed = {'inner_fit': config['minimum_fit'], 'selection': config['minimum_selection'],
        'fit': config['minimum_fit'], 'calibration': config['minimum_calibration']}
    counts = {k: len(v) for k,v in parts.items()}
    if any(counts[k]<v for k,v in needed.items()):
        raise ValueError('Insufficient chronological data for '+head+': '+canonical(counts))
    x, y = data['x'], data['targets'][head]
    inner, valid, fit, cal = (parts[k] for k in ('inner_fit', 'selection', 'fit', 'calibration'))
    family = trainer(x[inner], y[inner], config)
    vp = family_predict(family, x[valid])
    selection = {k: float(brier(vp[k], y[valid]).mean()) for k in NAMES}
    chosen = min(NAMES, key=selection.__getitem__); del family, vp
    family = trainer(x[fit], y[fit], config); cp = family_predict(family, x[cal]); temperatures = {}
    for k in NAMES:
        def loss(t):
            q = temperature(cp[k], t)
            return float(-np.log(np.maximum(1e-9, q[np.arange(len(cal)), y[cal]])).mean())
        temperatures[k] = min(config['temperatures'], key=loss)
    metadata = {'counts': counts, 'selected': chosen, 'selection_brier': selection, 'temperatures': temperatures,
        'fit_regime_counts': family['fit_regime_counts'], 'volatility_cut': family['volatility_cut'],
        'boundaries': {k: {'first_origin_us': int(data['origins'][v].min()),
            'last_label_end_us': int(ends[v].max())} for k,v in parts.items() if len(v)}}
    return family, metadata, parts['test']


def calibrated_predictions(family, temperatures, selected, x):
    from .forecast_study import temperature
    p = {k: temperature(v, temperatures[k]) for k,v in family_predict(family, x).items()}
    p['selected_policy'] = p[selected].copy()
    return p


def score(values, head, config=CONFIG):
    import numpy as np
    from .historical_direction import evidence
    s, y = values['origins'], values['targets']
    primary = evidence({**values, 'prefix_frequency': values['global_ensemble']}, config)
    primary['paired_family_adjusted_7day_intervals'] = {k.replace('prefix_frequency', 'global_ensemble'): v
        for k,v in primary['paired_family_adjusted_7day_intervals'].items()}
    primary['reasons'] = [k.replace('prefix_frequency', 'global_ensemble') for k in primary['reasons']]
    regime_scores = {}
    for r, label in enumerate(REGIMES):
        mask = values['regimes']==r
        if mask.any(): regime_scores[label] = metrics(values['selected_policy'][mask], y[mask], s[mask], config['confidence_threshold'])
    p = values['selected_policy']; call = (p.max(axis=1)>=config['confidence_threshold']) & (p.argmax(axis=1)!=1)
    long = p.argmax(axis=1)==2
    lower = np.where(long, values['returns'][:, 0], values['returns'][:, 2])[call]
    upper = np.where(long, values['returns'][:, 1], values['returns'][:, 3])[call]
    scenario = {'basis': 'Hypothetical entries one minute after cutoff, 1R stop / 1.5R target; all-in assumed costs, not verified fees or fills',
        'trades': int(call.sum()), 'ambiguous_minutes': int((upper!=lower).sum()), 'profitability_established': False,
        'costs_bps': {str(cost): {'mean_lower_bps': float((lower-cost).mean()) if len(lower) else None,
            'mean_upper_bps': float((upper-cost).mean()) if len(upper) else None} for cost in config['cost_scenarios_bps']}}
    return {'primary': primary, 'comparators': {k: metrics(values[k], y, s, config['confidence_threshold']) for k in NAMES},
        'regime_diagnostics': regime_scores, 'cost_scenarios': scenario,
        'horizon': HEADS[head], 'live_reliability_established': False}


def register(root, audits, config=CONFIG):
    start = (now_us()//DAY+1)*DAY
    plan = {'schema': 'candlex-regime-study-v1', 'config': config, 'sources': audits,
        'code_fingerprints': fingerprints(), 'dependencies': {k: version(k) for k in ('numpy', 'scipy', 'scikit-learn')},
        'verified_tick': .01, 'later_window': {'start_us': start, 'end_us': start+config['later_test_days']*DAY,
            'basis': 'Frozen-model replay of later downloaded final candle revisions; not live-issued evidence'}}
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = Path(root)/('regime-'+identifier); directory.mkdir(parents=True, exist_ok=True)
    path = directory/'plan.json'; plan['study_id'] = identifier
    if path.exists():
        old = json.loads(path.read_text(encoding='utf-8'))
        if {k:v for k,v in old.items() if k!='registered_us'}!=plan: raise ValueError('Registered regime plan changed')
    else: path.write_text(canonical({**plan, 'registered_us': now_us()}), encoding='utf-8')
    return identifier, directory


def historical(data, directory, study_id, config=CONFIG, progress=print):
    import numpy as np
    all_values = {k: [] for k in HEADS}; reports = []; began = time.monotonic()
    for number, window in enumerate(folds(config), 1):
        fold = {'window': window, 'heads': {}}
        for head in HEADS:
            stem = Path(directory)/f'fold-{number:02d}-{head}'
            if stem.with_suffix('.json').exists():
                saved = json.loads(stem.with_suffix('.json').read_text())
                if saved['study_id']!=study_id or saved['window']!=window: raise ValueError('Fold identity mismatch')
                if hashlib.sha256(stem.with_suffix('.npz').read_bytes()).hexdigest()!=saved['predictions_sha256']:
                    raise ValueError('Saved regime predictions changed')
                with np.load(stem.with_suffix('.npz'), allow_pickle=False) as f: values = {k: f[k] for k in f.files}
                meta = saved['metadata']
            else:
                family, meta, test = train_head(data, window, head, config)
                if len(test)<40: raise ValueError('Insufficient evaluation period for '+head)
                p = calibrated_predictions(family, meta['temperatures'], meta['selected'], data['x'][test])
                values = {'origins': data['origins'][test], 'targets': data['targets'][head][test],
                    'regimes': regime_ids(data['x'][test], family['volatility_cut'], family['trend_cut']),
                    'returns': data['scenario_returns'][head][test], **p}
                np.savez_compressed(stem.with_suffix('.npz'), **values)
                saved = {'study_id': study_id, 'window': window, 'metadata': meta,
                    'predictions_sha256': hashlib.sha256(stem.with_suffix('.npz').read_bytes()).hexdigest()}
                stem.with_suffix('.json').write_text(canonical(saved), encoding='utf-8')
            all_values[head].append(values); fold['heads'][head] = meta
            progress(canonical({'stage': 'regime_walkforward', 'fold': number, 'total_folds': len(folds(config)),
                'head': head, 'selected': meta['selected'], 'targets': len(values['targets']),
                'elapsed_seconds': round(time.monotonic()-began, 1)}), flush=True)
        reports.append(fold)
    results = {}
    for head, values in all_values.items():
        combined = {k: np.concatenate([v[k] for v in values]) for k in values[0]}
        if (np.diff(combined['origins'])<HEADS[head]['span_minutes']*MINUTE).any():
            raise ValueError('Overlapping evaluation targets')
        results[head] = score(combined, head, config)
    return {'schema': 'candlex-regime-report-v1', 'study_id': study_id, 'heads': results, 'folds': reports,
        'elapsed_seconds': time.monotonic()-began, 'rejected_origins': data['rejected_origins'],
        'published': False, 'live_reliability_established': False, 'execution_eligible': False,
        'limitations': [config['availability'], config['prior_exposure'],
            'All heads and comparisons were registered before this run; the history is exploratory',
            'Regime subgroup scores are diagnostics, never a test-set-selected trading filter',
            'Three heads share the family error allowance; candle colour and movement accuracy are not interchangeable',
            'No historical buy/sell volume, book events, real fills or actual account fees are invented']}


def freeze(data, directory, study_id, plan, config=CONFIG):
    import numpy as np
    end = max(int(v['last_us']) for v in plan['sources'])
    window = {'fit_start': end-(config['training_days']+config['calibration_days'])*DAY,
        'selection_start': end-(config['selection_days']+config['calibration_days'])*DAY,
        'calibration_start': end-config['calibration_days']*DAY, 'test_start': end, 'test_end': end+DAY}
    candidate = {'schema': 'candlex-frozen-regime-v1', 'study_id': study_id, 'feature_names': FEATURE_NAMES,
        'verified_tick': plan['verified_tick'], 'frozen_us': now_us(), 'data_end_us': end, 'heads': {},
        'later_window': plan['later_window'], 'execution_eligible': False, 'live_reliability_established': False}
    if candidate['frozen_us']>=plan['later_window']['start_us']: raise ValueError('Later window already began before freezing')
    for head in HEADS:
        family, meta, _ = train_head(data, window, head, config)
        portable = portable_family(family); probe = data['x'][-32:]
        expected = family_predict(family, probe); actual = family_predict(portable, probe)
        if any(not np.allclose(expected[k], actual[k], atol=1e-8) for k in NAMES):
            raise ValueError('Frozen regime model inference parity failed')
        candidate['heads'][head] = {'family': portable, 'metadata': meta}
    raw = gzip.compress(canonical(candidate).encode(), mtime=0)
    (Path(directory)/'candidate.json.gz').write_bytes(raw)
    manifest = {'schema': 'candlex-regime-candidate-manifest-v1', 'study_id': study_id,
        'file': 'candidate.json.gz', 'sha256': hashlib.sha256(raw).hexdigest(),
        'frozen_us': candidate['frozen_us'], 'later_window': plan['later_window'],
        'plan_sha256': hashlib.sha256((Path(directory)/'plan.json').read_bytes()).hexdigest(),
        'execution_eligible': False, 'active_model_replaced': False}
    (Path(directory)/'candidate-manifest.json').write_text(canonical(manifest), encoding='utf-8')
    return manifest


def later(directory, caches, output, progress=print):
    import numpy as np
    directory = Path(directory); output = Path(output)
    if output.exists(): raise ValueError('Later evaluation reports cannot be overwritten')
    manifest = json.loads((directory/'candidate-manifest.json').read_text()); raw = (directory/manifest['file']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest['sha256']: raise ValueError('Frozen candidate changed')
    if hashlib.sha256((directory/'plan.json').read_bytes()).hexdigest()!=manifest['plan_sha256']:
        raise ValueError('Frozen plan changed')
    plan = json.loads((directory/'plan.json').read_text()); candidate = json.loads(gzip.decompress(raw))
    if candidate['study_id']!=plan['study_id'] or candidate['frozen_us']>=plan['later_window']['start_us']:
        raise ValueError('Candidate was not frozen before the reserved period')
    if plan['code_fingerprints']!=fingerprints(): raise ValueError('Frozen feature or replay code changed')
    rows, audit = read_sources(caches); data = dataset(rows, plan['verified_tick'])
    start, end = (plan['later_window'][k] for k in ('start_us', 'end_us'))
    results = {}; config = plan['config']
    for head, h in HEADS.items():
        ids = np.flatnonzero((data['origins']+4*MINUTE>=start)
            & (data['origins']+h['end_minutes']*MINUTE<=end)
            & evaluation_mask(data['origins'], h['span_minutes']))
        if not len(ids):
            results[head] = {'status': 'awaiting_new_candles', 'targets': 0}; continue
        model = candidate['heads'][head]; f, meta = model['family'], model['metadata']
        p = calibrated_predictions(f, meta['temperatures'], meta['selected'], data['x'][ids])
        values = {'origins': data['origins'][ids], 'targets': data['targets'][head][ids],
            'regimes': regime_ids(data['x'][ids], f['volatility_cut'], f['trend_cut']),
            'returns': data['scenario_returns'][head][ids], **p}
        replay_config = {**config, 'minimum_test_days': config['later_minimum_days'],
            'minimum_total_targets': config['later_minimum_targets'][head]}
        result = score(values, head, replay_config)
        possible = np.arange(start//PARENT*PARENT-DAY, end, PARENT, dtype='int64')
        sample = evaluation_mask(possible, h['span_minutes'])
        expected = int((sample & (possible+4*MINUTE>=start) & (possible+h['end_minutes']*MINUTE<=end)).sum())
        coverage = len(ids)/expected if expected else 0.
        result.update(candle_coverage=coverage, expected_targets=expected)
        if int(rows['end_us'][-1])<end:
            result['primary'].update(status='collecting_later_candles', historical_criteria_passed=False)
        elif coverage<config['later_minimum_candle_coverage']:
            result['primary'].update(status='insufficient_later_candle_coverage', historical_criteria_passed=False)
        result['basis'] = plan['later_window']['basis']; results[head] = result
    report = {'schema': 'candlex-regime-later-report-v1', 'study_id': candidate['study_id'], 'evaluated_us': now_us(),
        'window': plan['later_window'], 'candidate_sha256': manifest['sha256'], 'sources': audit,
        'heads': results, 'refitted': False, 'published': False, 'live_reliability_established': False,
        'execution_eligible': False}
    output.parent.mkdir(parents=True, exist_ok=True); output.write_text(canonical(report), encoding='utf-8')
    progress(canonical({'stage': 'later_replay', 'report': str(output), 'refitted': False}), flush=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--cache', action='append')
    p.add_argument('--root', default='data/forecast-research'); p.add_argument('--register-only', action='store_true')
    p.add_argument('--evaluate-later'); p.add_argument('--output'); args = p.parse_args()
    if os.name=='nt':
        import ctypes
        k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(), 0x4000): raise OSError('Research priority failed')
    from threadpoolctl import threadpool_limits
    caches = args.cache or ['data/candle-downloads/history-cache.sqlite3', 'data/forecast-minute-evaluation-20261021/history-cache.sqlite3']
    with threadpool_limits(limits=1):
        if args.evaluate_later:
            if not args.output: p.error('--evaluate-later requires a new --output path')
            later(args.evaluate_later, caches, args.output); return
        rows, audit = read_sources(caches); identifier, directory = register(args.root, audit)
        print(canonical({'stage': 'registered', 'study_id': identifier, 'directory': str(directory), 'minutes': len(rows)}), flush=True)
        if args.register_only: return
        if (directory/'report.json').exists(): raise ValueError('Completed regime study cannot be overwritten')
        data = dataset(rows, .01); del rows
        print(canonical({'stage': 'regime_dataset', 'origins': len(data['x']), 'rejected': data['rejected_origins']}), flush=True)
        report = historical(data, directory, identifier)
        manifest = freeze(data, directory, identifier, json.loads((directory/'plan.json').read_text()))
        report['frozen_candidate'] = manifest
        (directory/'report.json').write_text(canonical(report), encoding='utf-8')
        print(canonical({'stage': 'complete', 'study_id': identifier, 'heads': {k:v['primary'] for k,v in report['heads'].items()},
            'later_window': manifest['later_window'], 'published': False}), flush=True)


if __name__=='__main__': main()
