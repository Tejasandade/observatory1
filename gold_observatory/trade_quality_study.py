"""Isolated learned net-trade research. Never imported by the live service.

Run in the research virtual environment. Fit only on past resolved outcomes;
separate probability/return calibration and untouched-by-fit qualification.
Monthly test portfolios are independent of the old heuristic strategy engine.
"""
import os
for _n in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_n] = '1'

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import gc
import gzip
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
from statistics import NormalDist
import sys
import time

from .models import canonical, digest, iso_us, now_us
from . import trade_quality as tq
from .strategy_lab import SCENARIOS, contexts, path, summary

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / 'artifacts/trade-quality-inputs-20261102'
DEST = ROOT / 'artifacts/learned-trade-quality-20261102'
DEPENDENCIES = ('numpy', 'scipy', 'scikit-learn', 'xgboost', 'threadpoolctl')
CODE = ('trade_quality.py', 'trade_quality_study.py', 'strategy_lab.py', 'models.py')
OUTCOMES = ('rejected', 'target', 'stopped', 'stop_gap', 'time_exit',
            'unknown_gap', 'unknown_order', 'unknown_boundary')


def checked(path):
    value = json.loads(Path(path).read_text())
    if digest({k: v for k, v in value.items() if k != 'checksum'}) != value.get('checksum'):
        raise ValueError('Research document checksum mismatch')
    return value


def read_rows(directory, meta):
    rows = []; h = hashlib.sha256()
    with gzip.open(Path(directory) / meta['file'], 'rb') as f:
        for raw in f:
            h.update(raw); rows.append(json.loads(raw))
    if h.hexdigest() != meta['sha256_json_lines'] or len(rows) != meta['rows']:
        raise ValueError('Frozen input rows changed')
    return rows


def resources():
    import psutil
    available = psutil.virtual_memory().available
    rss = psutil.Process().memory_info().rss
    if available < 96 * 1024 ** 2 or rss > 600 * 1024 ** 2:
        raise MemoryError('Research memory guard; no live service restart or relaxed model budget')
    return {'available_mb': round(available / 1024 ** 2), 'working_mb': round(rss / 1024 ** 2)}


def atomic(path, value):
    temp = Path(path).with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8'); temp.replace(path)


def register(directory, inputs):
    manifest = checked(inputs / 'manifest.json')
    prior = checked(ROOT / 'artifacts/strategy-lab-20261102/specification.json')
    core = {'version': tq.VERSION, 'inputs_checksum': manifest['checksum'], 'inputs': str(inputs),
        'settings': tq.SETTINGS, 'features': tq.FEATURE_NAMES, 'price_feature_count': len(tq.PRICE_NAMES),
        'xgboost': tq.XGB_PARAMETERS, 'linear': {'ridge_alpha': 50., 'logistic_C': .1, 'max_iter': 500},
        'blend': {'economic_xgb': .5, 'economic_linear': .5},
        'models': tq.MODEL_NAMES, 'primary': 'economic_blend', 'folds': tq.FOLDS,
        'costs': prior['costs'], 'scenarios': SCENARIOS,
        'code_sha256': {n: hashlib.sha256((Path(__file__).parent / n).read_bytes()).hexdigest() for n in CODE},
        'dependencies': {n: importlib.metadata.version(n) for n in DEPENDENCIES},
        'scope': 'Exploratory final-revision native prices/reference rates; no claim of historical receipt or broker-fill accuracy. Related historical prices previously inspected.',
        'target': 'Conditional net return and positive-net-return probability of long/short, frozen 1.5 prior ATR stop, 2R target, maximum 12 native bars; modeled next-open execution.',
        'samples': 'Both sides are related counterfactual actions; training stride four bars, equal total fit weight per asset/timeframe. No class balancing.',
        'news': 'Existing live publication/calendar protection preserved. Historical actual/consensus surprise unavailable; no current RSS item is backdated into training.',
        'order_flow': 'Existing receipt-causal sampled-flow studies lack adequate historical support. No fabricated historical flow; no commercial Binance-derived features.',
        'selection': 'One fixed learned architecture and matched controls. No grid search or test-dependent feature/threshold changes.',
        'promotion_allowed': False, 'execution_enabled': False}
    core['checksum'] = digest(core)
    directory.mkdir(parents=True, exist_ok=True)
    plan = directory / 'protocol.json'
    if plan.exists():
        old = json.loads(plan.read_text())
        if {k: v for k, v in old.items() if k != 'registered_us'} != core:
            raise ValueError('Frozen trade-learning protocol changed')
    else:
        with plan.open('x', encoding='utf-8') as f: json.dump({**core, 'registered_us': now_us()}, f, indent=2)
    return core, manifest


def prepare(directory, inputs, spec, manifest):
    import numpy as np
    references = tq.References({m: {name: read_rows(inputs, meta) for name, meta in v['references'].items()}
                                for m, v in manifest['markets'].items()})
    dataset = {}
    for market, group in manifest['markets'].items():
        for frame in tq.FRAMES:
            label = market.split(':')[1] + '-' + frame
            datafile = directory / (label + '.npz'); meta_file = directory / (label + '-dataset.json')
            if datafile.exists() and meta_file.exists():
                meta = checked(meta_file)
                if meta['protocol_checksum'] != spec['checksum'] or hashlib.sha256(datafile.read_bytes()).hexdigest() != meta['npz_sha256']:
                    raise ValueError('Frozen dataset differs')
                dataset[label] = meta; continue
            bars = read_rows(inputs, group['native'][frame])
            records, exclusions = tq.build_examples(bars, market, frame, references, spec['costs'][market], SCENARIOS['base'])
            fields = ('entry_index', 'exit_index', 'signal_us', 'entry_us', 'exit_us', 'entry', 'stop', 'target',
                      'risk', 'denominator', 'exit', 'fees_and_funding', 'net_r', 'conservative_r', 'gross_r')
            arrays = {'x': np.asarray([r['features'] for r in records], dtype='float32'),
                      'event_us': np.asarray([r['event_us'] for r in records], dtype='int64'),
                      'index': np.asarray([r['index'] for r in records], dtype='int32'),
                      'side': np.asarray([r['side'] for r in records], dtype='int8'),
                      'outcome': np.asarray([OUTCOMES.index(r['trade']['outcome']) if r['trade'] else 0 for r in records], dtype='int8'),
                      'regime': np.asarray([r['trade']['regime'] if r['trade'] else '' for r in records], dtype='U16')}
            for name in fields:
                arrays[name] = np.asarray([r['trade'].get(name, float('nan')) if r['trade'] else float('nan') for r in records], dtype='float64')
            np.savez_compressed(datafile, **arrays)
            meta = {'protocol_checksum': spec['checksum'], 'market': market, 'frame': frame, 'records': len(records),
                    'eligible_actions': sum(r['trade'] is not None for r in records),
                    'resolved_actions': sum(r['trade'] is not None and r['trade']['net_r'] is not None for r in records),
                    'excluded': exclusions, 'npz_sha256': hashlib.sha256(datafile.read_bytes()).hexdigest(),
                    'record_contract': 'Counterfactual alternatives; not independent trades or account performance'}
            meta['checksum'] = digest(meta); atomic(meta_file, meta); dataset[label] = meta
            print(canonical({'stage': 'dataset', 'cohort': label, 'records': len(records),
                              'eligible_actions': meta['eligible_actions'], **resources()}), flush=True)
            del bars, records, arrays; gc.collect()
    del references; gc.collect()
    return dataset


def load_data(directory, datasets):
    import numpy as np
    result = {}
    for label in datasets:
        with np.load(directory / (label + '.npz'), allow_pickle=False) as f:
            result[label] = {k: f[k] for k in f.files}
    return result


def mask(data, lower, upper, stride=1):
    import numpy as np
    return ((data['event_us'] >= lower) & (data['event_us'] < upper)
            & (data['exit_us'] < upper) & np.isfinite(data['net_r'])
            & (data['index'] % stride == 0))


def record_subset(data, choose):
    import numpy as np
    result = []
    for i in np.flatnonzero(choose):
        outcome = OUTCOMES[int(data['outcome'][i])]
        trade = None
        if outcome != 'rejected':
            trade = {k: int(data[k][i]) for k in ('entry_index', 'exit_index', 'signal_us', 'entry_us', 'exit_us')}
            trade.update({k: float(data[k][i]) if np.isfinite(data[k][i]) else None for k in
                          ('entry', 'stop', 'target', 'risk', 'denominator', 'exit', 'fees_and_funding', 'net_r', 'conservative_r', 'gross_r')})
            trade.update(outcome=outcome, regime=str(data['regime'][i]), side=int(data['side'][i]), family='learned_net_trade', expert='learned-net-h12')
        result.append({'event_us': int(data['event_us'][i]), 'index': int(data['index'][i]), 'side': int(data['side'][i]), 'trade': trade})
    return result


def constant_probability(y, weight=None):
    import numpy as np
    if weight is None: weight = np.ones(len(y))
    return float((np.sum(weight * y) + 1) / (np.sum(weight) + 2))


def fit_models(x, y, weights, folder):
    import numpy as np
    from xgboost import XGBClassifier, XGBRegressor
    from xgboost.callback import TrainingCallback
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.preprocessing import StandardScaler
    class Guard(TrainingCallback):
        def after_iteration(self, model, epoch, evals_log):
            if epoch % 20 == 0: resources()
            return False
    models = {}
    labels = (y > 0).astype('int8')
    for name, width in (('price_xgb', len(tq.PRICE_NAMES)), ('economic_xgb', len(tq.FEATURE_NAMES))):
        net = XGBRegressor(**tq.XGB_PARAMETERS, objective='reg:squarederror', callbacks=[Guard()]).fit(x[:, :width], y, sample_weight=weights)
        if len(np.unique(labels)) > 1:
            positive = XGBClassifier(**tq.XGB_PARAMETERS, objective='binary:logistic', eval_metric='logloss', callbacks=[Guard()]).fit(x[:, :width], labels, sample_weight=weights)
            positive.save_model(folder / (name + '-probability.json'))
        else:
            positive = constant_probability(labels, weights)
            atomic(folder / (name + '-constant-probability.json'), {'p': positive})
        net.save_model(folder / (name + '-net.json'))
        models[name] = (net, positive, width)
    scaler = StandardScaler().fit(x, sample_weight=weights)
    normalized = scaler.transform(x)
    ridge = Ridge(alpha=50.).fit(normalized, y, sample_weight=weights)
    logistic = LogisticRegression(C=.1, max_iter=500, random_state=97).fit(normalized, labels, sample_weight=weights) if len(np.unique(labels)) > 1 else None
    linear = {'mean': scaler.mean_.tolist(), 'scale': scaler.scale_.tolist(),
              'net_coefficients': ridge.coef_.tolist(), 'net_intercept': float(ridge.intercept_),
              'probability_coefficients': logistic.coef_[0].tolist() if logistic else None,
              'probability_intercept': float(logistic.intercept_[0]) if logistic else None,
              'constant_probability': constant_probability(labels, weights)}
    atomic(folder / 'economic-linear.json', linear)
    return models, linear


def load_models(folder):
    """Load only native XGBoost JSON and numeric linear coefficients, no pickle."""
    from xgboost import XGBClassifier, XGBRegressor
    models = {}
    for name, width in (('price_xgb', len(tq.PRICE_NAMES)), ('economic_xgb', len(tq.FEATURE_NAMES))):
        net = XGBRegressor(n_jobs=1); net.load_model(folder / (name + '-net.json'))
        constant = folder / (name + '-constant-probability.json')
        if constant.exists(): positive = float(json.loads(constant.read_text())['p'])
        else:
            positive = XGBClassifier(n_jobs=1); positive.load_model(folder / (name + '-probability.json'))
        models[name] = (net, positive, width)
    return models, json.loads((folder / 'economic-linear.json').read_text())


def sigmoid(x):
    import numpy as np
    return 1 / (1 + np.exp(-np.clip(x, -35, 35)))


def raw_predictions(models, linear, x):
    import numpy as np
    outputs = {}
    for name, (net, positive, width) in models.items():
        p = positive.predict_proba(x[:, :width])[:, 1] if not isinstance(positive, float) else np.full(len(x), positive)
        outputs[name] = (net.predict(x[:, :width]).astype('float64'), p.astype('float64'))
    scaled = (x - np.asarray(linear['mean'])) / np.asarray(linear['scale'])
    net = scaled @ np.asarray(linear['net_coefficients']) + linear['net_intercept']
    p = sigmoid(scaled @ np.asarray(linear['probability_coefficients']) + linear['probability_intercept']) if linear['probability_coefficients'] else np.full(len(x), linear['constant_probability'])
    old_net, old_p = outputs['economic_xgb']
    outputs['economic_blend'] = ((old_net + net) / 2, (old_p + p) / 2)
    return outputs


def calibrate(raw, targets):
    """Fit a bounded probability shrink and return bias on earlier calibration."""
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    expected, probabilities = raw
    labels = targets > 0
    p = np.clip(probabilities, 1e-5, 1 - 1e-5)
    logits = np.log(p / (1 - p)).reshape(-1, 1)
    if len(np.unique(labels)) == 2:
        # Positive slope constraint: never turn a bad classifier into its
        # retrospective inverse. Intercept-only shrink if the slope is negative.
        fit = LogisticRegression(C=.1, max_iter=500, random_state=97).fit(logits, labels)
        slope = max(0., float(fit.coef_[0, 0])); intercept = float(fit.intercept_[0])
        if slope == 0:
            prior = constant_probability(labels); intercept = math.log(prior / (1 - prior))
    else:
        prior = constant_probability(labels); slope = 0.; intercept = math.log(prior / (1 - prior))
    return {'net_bias': float(np.mean(targets - expected) * len(targets) / (len(targets) + 200)),
            'probability_slope': slope, 'probability_intercept': intercept, 'fit_rows': len(targets)}


def apply_calibration(raw, cal):
    import numpy as np
    expected, p = raw; p = np.clip(p, 1e-5, 1 - 1e-5)
    return expected + cal['net_bias'], sigmoid(cal['probability_slope'] * np.log(p / (1 - p)) + cal['probability_intercept'])


def qualification(paths):
    m = summary(paths)
    reasons = []
    if m['resolved'] < tq.SETTINGS['minimum_calibration_trades']: reasons.append('Fewer than 15 resolved qualification trades')
    if m['utc_week_blocks'] < tq.SETTINGS['minimum_calibration_week_blocks']: reasons.append('Fewer than three qualification week blocks')
    if (m['resolution_coverage'] or 0) < .95: reasons.append('Qualification path coverage below 95%')
    if m['clustered_se'] is None or m['conservative_mean_net_r'] - tq.SETTINGS['calibration_lower_mean_penalty'] * m['clustered_se'] <= 0:
        reasons.append('Earlier qualification net lower bound is not positive')
    return {'qualified': not reasons, 'reasons': reasons, 'summary': m}


def stressed(records, predictions, bars, ctxs, cost, scenario):
    """Re-execute fixed model proposals; do not refit on stressed test outcomes."""
    expected, p = predictions
    adjusted = []; updated = []
    for row, mean in zip(records, expected):
        trade, _ = path(bars, ctxs, row['index'], tq.EXPERT, row['side'], cost, scenario, len(bars))
        prior = row['trade']; adjustment = 0.
        if prior and trade:
            # Conservative increase in declared reserved execution cost. The
            # probability remains the BASE probability, not a recalibrated
            # claim about the stress case.
            adjustment = max(0., trade['denominator'] - prior['denominator']) / prior['denominator']
        updated.append({**row, 'trade': trade}); adjusted.append(float(mean) - adjustment)
    return updated, adjusted, p


def paired_daily_gain(candidate, control, start, end, trials=18):
    """Compare equal-unit-risk paper portfolios on the same calendar days."""
    begin, stop = start // 86400_000_000, end // 86400_000_000
    differences = {day: 0. for day in range(begin, stop)}
    for sign, paths in ((1, candidate), (-1, control)):
        for row in paths:
            day = min(stop - 1, row['exit_us'] // 86400_000_000)
            if day in differences: differences[day] += sign * row['conservative_r']
    n = len(differences); mean = sum(differences.values()) / n if n else None
    weeks = {}
    for day, value in differences.items():
        block = weeks.setdefault(day // 7, [0., 0]); block[0] += value; block[1] += 1
    se = (math.sqrt(len(weeks) / (len(weeks) - 1) * sum((value - mean * count) ** 2 for value, count in weeks.values())) / n) if len(weeks) > 1 and n else None
    return {'days': n, 'mean_daily_net_r_gain': mean, 'week_blocks': len(weeks),
            'approximate_adjusted_lower_daily_gain': mean - NormalDist().inv_cdf(1 - .05 / trials) * se if se is not None else None,
            'basis': 'Equal unit-risk modeled portfolios, return at exit day, unknowns assumed -1R, flat days included; approximate week-cluster bound'}


def run(directory=DEST, inputs=INPUTS):
    import numpy as np
    import psutil
    from threadpoolctl import threadpool_limits
    if os.name == 'nt': psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    directory, inputs = Path(directory).resolve(), Path(inputs).resolve()
    if not directory.is_relative_to(ROOT / 'artifacts'): raise ValueError('Use an isolated study destination')
    spec, manifest = register(directory, inputs)
    if (directory / 'report.json').exists(): raise ValueError('Completed model study cannot be overwritten')
    if any(directory.glob('fold-*')): raise ValueError('Preserve partial fit artifacts; use an explicit amendment, not a silent refit')
    started = time.monotonic(); dataset = prepare(directory, inputs, spec, manifest)
    data = load_data(directory, dataset); resources()
    report = {'version': tq.VERSION, 'protocol_checksum': spec['checksum'], 'datasets': dataset, 'folds': [],
              'execution_enabled': False, 'promotion_allowed': False, 'reliability_established': False}
    collected = {label: {name: {kind: [] for kind in ('diagnostic', 'qualified', 'double_cost', 'delay_funding')}
                          for name in tq.MODEL_NAMES} for label in dataset}
    with threadpool_limits(limits=1):
        for fold, (left, right) in enumerate(zip(tq.FOLDS, tq.FOLDS[1:])):
            test_start, test_end = iso_us(left), iso_us(right)
            cal_start = test_start - 30 * 86400_000_000; qual_start = test_start - 15 * 86400_000_000
            train_start = cal_start - 90 * 86400_000_000
            train_x = []; train_y = []; train_w = []; counts = {}
            for label, values in data.items():
                selected = mask(values, train_start, cal_start, tq.SETTINGS['training_stride'])
                count = int(selected.sum()); counts[label] = count
                if count:
                    train_x.append(values['x'][selected]); train_y.append(values['net_r'][selected])
                    train_w.append(np.full(count, 1 / count))
            if sum(counts.values()) < tq.SETTINGS['minimum_fit_rows']: raise ValueError('Insufficient resolved training support')
            x = np.concatenate(train_x); y = np.concatenate(train_y); weights = np.concatenate(train_w)
            weights *= len(weights) / weights.sum()
            folder = directory / ('fold-' + str(fold)); folder.mkdir()
            print(canonical({'stage': 'fit', 'fold': fold, 'rows': len(y), 'cohort_counts': counts, **resources()}), flush=True)
            models, linear = fit_models(x, y, weights, folder)
            del x, y, weights, train_x, train_y, train_w; gc.collect()
            result = {'fold': fold, 'train_start_us': train_start, 'training_outcomes_before_us': cal_start,
                      'calibration_before_us': qual_start, 'qualification_before_us': test_start,
                      'test_start_us': test_start, 'test_end_us': test_end, 'fit_counts': counts, 'cohorts': {}}
            for label, values in data.items():
                meta = dataset[label]; cm = mask(values, cal_start, qual_start, tq.SETTINGS['training_stride'])
                em = (values['event_us'] >= qual_start) & (values['event_us'] < test_end)
                raw_cal = raw_predictions(models, linear, values['x'][cm]) if cm.any() else {}
                raw_eval = raw_predictions(models, linear, values['x'][em])
                records = record_subset(values, em)
                cohort_result = {}; bundles = {}
                bars = read_rows(inputs, manifest['markets'][meta['market']]['native'][meta['frame']]); ctxs = contexts(bars)
                for name in tq.MODEL_NAMES:
                    if int(cm.sum()) < tq.SETTINGS['minimum_calibration_rows']:
                        cohort_result[name] = {'status': 'insufficient_earlier_calibration', 'rows': int(cm.sum())}; continue
                    cal = calibrate(raw_cal[name], values['net_r'][cm]); expected, probability = apply_calibration(raw_eval[name], cal)
                    qpaths = tq.portfolio(records, expected, probability, qual_start, test_start)
                    gate = qualification(qpaths)
                    diagnostic = tq.portfolio(records, expected, probability, test_start, test_end)
                    qualified = diagnostic if gate['qualified'] else []
                    for kind, paths_ in (('diagnostic', diagnostic), ('qualified', qualified)):
                        collected[label][name][kind].extend([{**r, 'fold': fold} for r in paths_])
                    sensitivity = {}
                    for scenario in ('double_cost', 'delay_funding'):
                        paths_ = []
                        if gate['qualified']:
                            r, e, p = stressed(records, (expected, probability), bars, ctxs, spec['costs'][meta['market']], SCENARIOS[scenario])
                            paths_ = tq.portfolio(r, e, p, test_start, test_end)
                        collected[label][name][scenario].extend([{**r, 'fold': fold} for r in paths_])
                        sensitivity[scenario] = summary(paths_, 18)
                    # Calibration is scored on final test outcomes, never
                    # assumed valid merely because Platt fitting completed.
                    tm = [i for i, r in enumerate(records) if test_start <= r['event_us'] < test_end and r['trade'] and r['trade']['exit_us'] < test_end]
                    reliability = tq.probability_metrics([records[i] for i in tm], [probability[i] for i in tm])
                    cohort_result[name] = {'calibration': cal, 'qualification': gate,
                        'diagnostic': summary(diagnostic, 18), 'qualified': summary(qualified, 18),
                        'sensitivity': sensitivity, 'test_action_probability_metrics': reliability}
                    bundles[name + '_expected'] = expected; bundles[name + '_probability'] = probability
                np.savez_compressed(folder / (label + '-predictions.npz'), event_us=np.asarray([r['event_us'] for r in records]),
                                    side=np.asarray([r['side'] for r in records]), **bundles)
                result['cohorts'][label] = cohort_result
                atomic(folder / (label + '-calibration.json'), cohort_result)
                del bars, ctxs, raw_cal, raw_eval, records; gc.collect()
            report['folds'].append(result); atomic(directory / 'progress.json', report)
            del models, linear; gc.collect()
            print(canonical({'stage': 'fold_complete', 'fold': fold, **resources()}), flush=True)
    report['cohorts'] = {}
    for label, models in collected.items():
        report['cohorts'][label] = {}
        for name, kinds in models.items():
            model_result = {}
            for kind, paths_ in kinds.items():
                filename = label + '-' + name + '-' + kind + '-paths.jsonl.gz'
                with gzip.open(directory / filename, 'xb') as f:
                    for row in paths_: f.write((canonical(row) + '\n').encode())
                model_result[kind] = {'summary': summary(paths_, 18), 'path_checksum': digest(paths_), 'paths_file': filename,
                                      'entry_days': len({r['entry_us'] // 86400_000_000 for r in paths_})}
            model_result['selected_probability_metrics'] = tq.probability_metrics(
                [{'trade': r} for r in kinds['qualified']], [r['probability_positive_return'] for r in kinds['qualified']])
            model_result['paired_price_control'] = paired_daily_gain(kinds['qualified'], collected[label]['price_xgb']['qualified'], iso_us(tq.FOLDS[0]), iso_us(tq.FOLDS[-1]))
            model_result['positive_test_months'] = sum(
                f['cohorts'][label].get(name, {}).get('qualified', {}).get('conservative_sum_net_r', 0) > 0 for f in report['folds'])
            reasons = []; q = model_result['qualified']; m = q['summary']
            if m['resolved'] < tq.SETTINGS['minimum_review_trades']: reasons.append('Fewer than 100 resolved qualified test trades')
            if q['entry_days'] < tq.SETTINGS['minimum_review_days']: reasons.append('Fewer than 60 entry days')
            if (m['resolution_coverage'] or 0) < .95: reasons.append('Qualified path coverage below 95%')
            if (m['approximate_adjusted_lower_mean_r'] or 0) <= 0: reasons.append('Adjusted clustered net lower bound is not positive')
            if m['conservative_max_drawdown_r'] > 10: reasons.append('Qualified drawdown exceeds 10R')
            if any((model_result[k]['summary']['conservative_mean_net_r'] or 0) <= 0 for k in ('double_cost', 'delay_funding')):
                reasons.append('Execution stress does not remain positive')
            ece = model_result['selected_probability_metrics']['ece']
            if ece is None or ece > .08: reasons.append('Selected probability calibration not established')
            if model_result['positive_test_months'] < 3: reasons.append('Fewer than three positive test months')
            if name != 'price_xgb' and (model_result['paired_price_control']['approximate_adjusted_lower_daily_gain'] or 0) <= 0:
                reasons.append('Incremental daily net return over matched price control is not established')
            reasons.append('Independent execution-venue replication and actual funding/fills still required')
            model_result['review'] = {'reliability_established': False, 'promotion_allowed': False, 'reasons': reasons}
            report['cohorts'][label][name] = model_result
    report['elapsed_s'] = time.monotonic() - started; report['completed_us'] = now_us()
    report['artifact_hashes'] = {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in directory.rglob('*') if p.is_file() and p.name not in ('progress.json', 'protocol.json')}
    report['checksum'] = digest(report)
    atomic(directory / 'report.json', report)
    print(canonical({'stage': 'complete', 'elapsed_s': report['elapsed_s'], 'checksum': report['checksum']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, default=DEST)
    parser.add_argument('--inputs', type=Path, default=INPUTS)
    args = parser.parse_args(); run(args.destination, args.inputs)
