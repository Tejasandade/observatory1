"""Offline test of Delta's own mark/index/OI/funding information.

No live imports, automatic promotion, private endpoints or order execution.
"""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path

from . import sequence_forecast_study as base
from . import separated_sequence_study as separated
from .models import canonical, now_us

REF_ROOT = Path('data/forecast-reference-20261023')
PERIODS = (1, 5, 15, 30)
REF_NAMES = ([f'{feed}_return_{period}m' for feed in ('index', 'mark') for period in PERIODS]
    + [f'{feed}_mean_range_{period}m' for feed in ('index', 'mark') for period in (5, 30)]
    + [f'{basis}_{stat}' for basis in ('trade_index', 'trade_mark', 'mark_index')
       for stat in ('last', 'mean_30m', 'std_30m', 'change_5m')]
    + [f'oi_log_change_{p}m' for p in PERIODS]
    + ['oi_log_level', 'funding_last', 'funding_change_5m', 'funding_change_30m', 'current_trade_lagged_index_gap'])
CONFIG = {**separated.CONFIG, 'version': 'same-venue-reference-v1',
    'hypothesis': 'Lagged same-venue basis, index/mark changes, OI and funding add predictive information beyond the identical price sequence model',
    'input_start': '2026-07-01T00:00:00Z', 'reference_lag_minutes': 1,
    'reference_context_minutes': 31, 'feature_names': base.FEATURE_NAMES+REF_NAMES,
    'reference_symbols': {'index': '.DEPAXGUSD', 'mark': 'MARK:PAXGUSD', 'oi': 'OI:PAXGUSD', 'funding': 'FUNDING:PAXGUSD'},
    'reference_semantics': 'Final revised OHLC; funding retained in provider native rate units, OI relative changes; not complete order flow',
    'comparisons': 'Same fitted price-sequence control on identical origins and fit/calibration dates; frozen live model; prior frequency; paths against sequence-only and prior-residual baselines',
    'path_gate': 'Positive adjusted MAE and band-score gains against both controls, >=75% whole-grid coverage, no wider bands than either control',
    'selection': 'No hyperparameter search, test-dependent subgroup choice, threshold relaxation or model promotion'}


def load_references(root=REF_ROOT):
    import numpy as np
    manifest = json.loads((root/'manifest.json').read_text())
    if manifest['end_exclusive_s']*1_000_000 != base.iso_us(CONFIG['test_end']):
        raise ValueError('Reference history end differs from the fixed protocol')
    if manifest['start_s']*1_000_000 != base.iso_us(CONFIG['input_start']):
        raise ValueError('Reference history start differs from protocol')
    product = root/'product.json'
    if hashlib.sha256(product.read_bytes()).hexdigest() != manifest['product_sha256']:
        raise ValueError('Reference product metadata changed')
    result = {}
    for name, symbol in CONFIG['reference_symbols'].items():
        meta = manifest['feeds'][name]; path = root/meta['file']
        if meta['symbol'] != symbol or hashlib.sha256(path.read_bytes()).hexdigest() != meta['sha256']:
            raise ValueError('Reference symbol or history hash changed')
        with np.load(path, allow_pickle=False) as f: rows = f['rows']
        if len(rows) != meta['rows'] or (np.diff(rows['start_us']) <= 0).any():
            raise ValueError('Reference timestamps must be unique and ordered')
        if (rows['end_us']-rows['start_us'] != base.MINUTE).any():
            raise ValueError('Reference duration differs')
        result[name] = rows
    return result, manifest


def aligned_window(rows, ends):
    """Return exact 31 completed minutes, never forward-fill a missing period."""
    import numpy as np
    pos = np.searchsorted(rows['end_us'], ends, side='right')-1
    indices = pos[:, None]+np.arange(-30, 1)
    valid = (indices[:, 0] >= 0) & (pos >= 0) & (pos < len(rows))
    if not len(rows): raise ValueError('Empty reference feed')
    block = rows[np.clip(indices, 0, len(rows)-1)]
    expected = ends[:, None]+np.arange(-30, 1)*base.MINUTE
    valid &= (block['end_us'] == expected).all(axis=1)
    valid &= (block['end_us']-block['start_us'] == base.MINUTE).all(axis=1)
    for n in ('open', 'high', 'low', 'close'):
        valid &= np.isfinite(block[n]).all(axis=1)
    valid &= ((block['low'] <= np.minimum(block['open'], block['close'])) &
              (block['high'] >= np.maximum(block['open'], block['close']))).all(axis=1)
    return block, valid


def reference_features(price, references, origins, scale, mark):
    import numpy as np
    ends = origins+(CONFIG['phase']-CONFIG['reference_lag_minutes'])*base.MINUTE
    trade, valid = aligned_window(price, ends)
    blocks = {}
    for name, rows in references.items():
        block, good = aligned_window(rows, ends)
        if name != 'funding': good &= (block['low'] > 0).all(axis=1)
        blocks[name] = block; valid &= good
    denom = np.maximum(.02, scale)
    features = []
    for name in ('index', 'mark'):
        values = blocks[name]['close']
        features.extend((values[:, -1]-values[:, -1-p])/denom for p in PERIODS)
    for name in ('index', 'mark'):
        ranges = blocks[name]['high']-blocks[name]['low']
        features.extend(ranges[:, -p:].mean(axis=1)/denom for p in (5, 30))
    for a, b in ((trade['close'], blocks['index']['close']), (trade['close'], blocks['mark']['close']),
                 (blocks['mark']['close'], blocks['index']['close'])):
        basis = (a-b)/denom[:, None]
        features.extend([basis[:, -1], basis[:, -30:].mean(axis=1), basis[:, -30:].std(axis=1), basis[:, -1]-basis[:, -6]])
    oi = np.maximum(1e-12, blocks['oi']['close'])
    features.extend(np.log(oi[:, -1]/oi[:, -1-p]) for p in PERIODS)
    funding = blocks['funding']['close']
    features.extend([np.log1p(oi[:, -1]), funding[:, -1], funding[:, -1]-funding[:, -6],
                     funding[:, -1]-funding[:, -31], (mark-blocks['index']['close'][:, -1])/denom])
    x = np.column_stack(features).astype('float32')
    valid &= np.isfinite(x).all(axis=1)
    if x.shape[1] != len(REF_NAMES): raise ValueError('Reference feature schema mismatch')
    return x, valid


def dataset(rows, references):
    import numpy as np
    # Match price-only control to the same restricted historical period.
    rows = rows[(rows['start_us'] >= base.iso_us(CONFIG['input_start'])) &
                (rows['end_us'] <= base.iso_us(CONFIG['test_end']))]
    data = separated.dataset(rows)
    features, valid = reference_features(rows, references, data['origins'], data['scale'], data['mark'])
    rejection = int((~valid).sum())
    output = {k: v[valid] for k, v in data.items() if k not in ('parts', 'rejected', 'overlapping_origins_removed')}
    output['x'] = np.column_stack([output['x'], features[valid]])
    output['parts'] = base.partitions(output['origins'], output['origins']+2*base.PARENT)
    output['rejected_price'] = data['rejected']; output['rejected_reference'] = rejection
    output['overlapping_origins_removed'] = data['overlapping_origins_removed']
    if not len(output['origins']): raise ValueError('No complete shared reference origins')
    return output


def assess_arrays(arrays):
    import numpy as np
    from .historical_direction import evidence, metrics
    from .price_range_study import paired_interval
    y, origins = arrays['targets'], arrays['origins']
    cfg = {**base.RULES, 'family_alpha': .025, 'minimum_selected_calls': 500, 'minimum_selected_days': 20}
    checks = {}
    for name in ('control', 'frozen'):
        check = evidence(dict(targets=y, origins=origins, selected_policy=arrays['reference'],
            training_frequency=arrays['frequency'], prefix_frequency=arrays[name]), cfg)
        if check['selected_coverage'] < .05:
            check['reasons'].append('selected_coverage_below_5_percent'); check['historical_criteria_passed'] = False
        checks[name] = check
    scores = {n: base.path_scores(arrays[n+'_grid'], arrays['actual_path']) for n in ('reference', 'control', 'baseline')}
    intervals = {n: {k: paired_interval(scores[n][k]-scores['reference'][k], origins)
                    for k in ('mae', 'band_score')} for n in ('control', 'baseline')}
    path = dict(targets=len(y), days=len(np.unique(origins//86400_000_000)),
        metrics={n: {k: float(v.mean()) for k, v in s.items()} for n, s in scores.items()}, gain_intervals=intervals)
    path['exploratory_criteria_passed'] = bool(len(y) >= 1000 and path['days'] >= 20 and
        path['metrics']['reference']['joint_coverage'] >= .75 and all(
        path['metrics']['reference']['mean_width'] <= path['metrics'][n]['mean_width'] and
        all(v[0] > 0 for v in intervals[n].values()) for n in ('control', 'baseline')))
    return dict(direction=checks, direction_metrics={n: metrics(arrays[n], y, origins, .6)
        for n in ('reference', 'control', 'frozen', 'frequency')}, path=path,
        exploratory_direction_criteria_passed=all(c['historical_criteria_passed'] for c in checks.values()),
        reliable_direction_established=False, reliable_path_established=False, published=False, execution_eligible=False)


def evaluate(data, directory):
    import numpy as np
    from xgboost import XGBClassifier, XGBRegressor
    from xgboost.callback import TrainingCallback
    from .forecast_study import brier, temperature
    class MemoryGuard(TrainingCallback):
        def after_iteration(self, model, epoch, evals_log):
            if epoch % 20 == 0: base.resources(128)
            return False
    fit, pc, bc, test = (data['parts'][n] for n in ('fit', 'probability_calibration', 'band_calibration', 'test'))
    if min(map(len, (fit, pc, bc, test))) < 500: raise ValueError('Insufficient disjoint fit/calibration/test periods')
    x, y = data['x'], data['targets']
    arrays = dict(origins=data['origins'][test], targets=y[test], features=x[test],
        scale=data['scale'][test], mark=data['mark'][test], actual_path=data['actual_path'][test])
    calibration = dict(temperatures={}, band_corrections={})
    width_control = len(base.FEATURE_NAMES)
    pathfit = fit
    maximum = CONFIG['maximum_pooled_path_fit_rows']//6
    if len(pathfit) > maximum: pathfit = pathfit[np.linspace(0, len(pathfit)-1, maximum, dtype=int)]
    scale, mark = data['scale'][test, None, None], data['mark'][test, None, None]
    for name, width in (('control', width_control), ('reference', x.shape[1])):
        print(canonical(dict(stage='fit_direction', candidate=name, memory_mb=base.resources())), flush=True)
        model = XGBClassifier(**CONFIG['direction'], callbacks=[MemoryGuard()]).fit(x[fit, :width], y[fit])
        p = model.predict_proba(x[pc, :width])
        t = min(CONFIG['temperatures'], key=lambda t: brier(temperature(p, t), y[pc]).mean())
        arrays[name] = temperature(model.predict_proba(x[test, :width]), t)
        calibration['temperatures'][name] = t
        model.save_model(directory/(name+'-colour.json')); del model; gc.collect()
        print(canonical(dict(stage='fit_path', candidate=name, memory_mb=base.resources())), flush=True)
        model = XGBRegressor(**CONFIG['path'], callbacks=[MemoryGuard()]).fit(
            base.expand(x[pathfit, :width]), data['path'][pathfit].ravel())
        qc = model.predict(base.expand(x[bc, :width])).reshape(len(bc), 6, 3)
        qt = model.predict(base.expand(x[test, :width])).reshape(len(test), 6, 3)
        offset = base.correction(qc, data['path'][bc]); calibration['band_corrections'][name] = offset
        arrays[name+'_raw_grid'] = qt
        arrays[name+'_grid'] = mark+scale*base.corrected(qt, offset)
        model.save_model(directory/(name+'-path.json')); del model; gc.collect()
    prior = (np.bincount(y[fit], minlength=3)+1)/(len(fit)+3)
    arrays['frequency'] = np.tile(prior, (len(test), 1)); arrays['frozen'] = base.frozen(data, test)
    shape = np.quantile(data['path'][pc], [.1, .5, .9], axis=0).T
    bc_grid = np.tile(shape, (len(bc), 1, 1)); test_grid = np.tile(shape, (len(test), 1, 1))
    offset = base.correction(bc_grid, data['path'][bc])
    arrays['baseline_grid'] = mark+scale*base.corrected(test_grid, offset)
    calibration.update(baseline_shape=shape.tolist(), baseline_correction=offset, feature_names=CONFIG['feature_names'], prior=prior.tolist())
    report = assess_arrays(arrays)
    report.update(counts={n: len(v) for n, v in data['parts'].items()},
        rejected_price=data['rejected_price'], rejected_reference=data['rejected_reference'],
        overlapping_origins_removed=data['overlapping_origins_removed'], path_fit_origins=len(pathfit))
    return report, arrays, calibration


def main():
    import numpy as np
    import psutil
    from importlib.metadata import version
    from threadpoolctl import threadpool_limits
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--register-only', action='store_true')
    args = parser.parse_args()
    if os.name == 'nt': psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    base.resources()
    rows, sources = separated.read_sources_bounded(base.PATHS)
    references, manifest = load_references()
    protected = {n: hashlib.sha256((base.ROOT/n).read_bytes()).hexdigest() for n in base.PROTECTED}
    names = ('reference_forecast_study.py', 'sequence_forecast_study.py', 'separated_sequence_study.py',
        'advanced_minute_features.py', 'advanced_minute_study.py', 'historical_direction.py', 'forecast_study.py',
        'price_range_study.py', 'minute_comparison.py')
    plan = dict(config=CONFIG, price_sources=sources,
        reference_manifest_sha256=hashlib.sha256((REF_ROOT/'manifest.json').read_bytes()).hexdigest(),
        protected_manifests=protected,
        source_fingerprints={n: hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names},
        download_script_sha256=hashlib.sha256(Path('scripts/download_reference_history.py').read_bytes()).hexdigest(),
        dependencies={n: version(n) for n in ('numpy', 'xgboost', 'scikit-learn')})
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = base.ROOT/('reference-'+identifier); directory.mkdir(parents=True, exist_ok=True)
    path = directory/'plan.json'
    if path.exists():
        old = json.loads(path.read_text()); old.pop('registered_us')
        if old != plan: raise ValueError('Registered reference study changed')
    else:
        with path.open('x', encoding='utf-8') as f: f.write(canonical({**plan, 'registered_us': now_us()}))
    print(canonical(dict(stage='registered', study_id=identifier, directory=str(directory))), flush=True)
    if args.register_only: return
    if any((directory/n).exists() for n in ('report.json', 'control-colour.json', 'reference-colour.json')):
        raise ValueError('Cannot overwrite fitted experiment')
    with threadpool_limits(limits=1):
        data = dataset(rows, references); del rows, references; gc.collect()
        print(canonical(dict(stage='dataset', counts={k: len(v) for k, v in data['parts'].items()},
            rejected_reference=data['rejected_reference'], features=data['x'].shape[1])), flush=True)
        report, arrays, calibration = evaluate(data, directory)
    np.savez_compressed(directory/'predictions.npz', **arrays)
    (directory/'calibration.json').write_text(canonical(calibration), encoding='utf-8')
    artifacts = ('control-colour.json', 'control-path.json', 'reference-colour.json', 'reference-path.json',
                 'predictions.npz', 'calibration.json')
    report.update(study_id=identifier, config=CONFIG,
        artifact_hashes={n: hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in artifacts},
        protected_manifests_unchanged=all(hashlib.sha256((base.ROOT/n).read_bytes()).hexdigest() == h for n, h in protected.items()))
    with (directory/'report.json').open('x', encoding='utf-8') as f: f.write(canonical(report))
    print(canonical(dict(stage='complete', study_id=identifier, direction_metrics=report['direction_metrics'], path=report['path'])), flush=True)


if __name__ == '__main__': main()
