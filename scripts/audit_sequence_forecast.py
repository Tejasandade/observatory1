"""Independently reconstruct saved sequence-test inputs, predictions and scores."""
import os
for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[name] = '1'
import argparse
import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    import numpy as np
    import psutil
    from xgboost import XGBClassifier, XGBRegressor
    from threadpoolctl import threadpool_limits
    from gold_observatory import sequence_forecast_study as study
    from gold_observatory.forecast_study import temperature
    from gold_observatory.price_range_study import paired_interval
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory'); parser.add_argument('--output', required=True)
    args = parser.parse_args(); directory = Path(args.directory); output = Path(args.output)
    if output.exists(): raise ValueError('Preserve earlier audits')
    if os.name == 'nt': psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    checks = []
    def check(name, condition):
        if not condition: raise AssertionError(name)
        checks.append(name)
    plan = json.loads((directory/'plan.json').read_text())
    report = json.loads((directory/'report.json').read_text())
    calibration = json.loads((directory/'calibration.json').read_text())
    from gold_observatory import separated_sequence_study
    check('frozen_configuration', plan['config'] == separated_sequence_study.CONFIG == report['config'])
    for name, expected in plan['source_fingerprints'].items():
        check('source_'+name, hashlib.sha256((Path('gold_observatory')/name).read_bytes()).hexdigest() == expected)
    for name, expected in plan['protected_manifests'].items():
        check('live_manifest_'+name, hashlib.sha256((study.ROOT/name).read_bytes()).hexdigest() == expected)
    for name, expected in report['artifact_hashes'].items():
        check('artifact_'+name, hashlib.sha256((directory/name).read_bytes()).hexdigest() == expected)
    with np.load(directory/'predictions.npz', allow_pickle=False) as f: saved = {k: f[k] for k in f.files}
    origins = saved['origins']; y = saved['targets']; n = len(y)
    check('nonoverlapping_targets', bool((np.diff(origins) >= 10*study.MINUTE).all()))
    check('reserved_later_window_untouched', bool((origins+2*study.PARENT < study.iso_us('2026-10-21T08:00:00Z')).all()))
    rows, audits = separated_sequence_study.read_sources_bounded(study.PATHS)
    check('input_cache_fingerprints', audits == plan['sources'])
    # Reconstruct the full test slice; no need to load all fitting features again.
    rows = rows[(rows['start_us'] >= origins.min()-240*study.MINUTE) &
                (rows['end_us'] <= study.iso_us(study.CONFIG['test_end']))]
    with threadpool_limits(limits=1):
        data = separated_sequence_study.dataset(rows); ids = data['parts']['test']
        for name, key in (('origins', 'origins'), ('features', 'x'), ('targets', 'targets'),
                          ('actual_path', 'actual_path'), ('mark', 'mark'), ('scale', 'scale')):
            check('reconstructed_'+name, bool(np.array_equal(saved[name], data[key][ids])))
        # Reconstruct classes directly from raw own-open versus own-close, not a predicted mark.
        pos = np.searchsorted(rows['start_us'], origins)
        body = rows['close'][pos+9]-rows['open'][pos+5]
        check('own_open_labels', np.array_equal(y, np.where(body > .01, 2, np.where(body < -.01, 0, 1))))
        for name, width in (('sequence', len(study.FEATURE_NAMES)), ('aggregate_control', len(study.AGGREGATES))):
            model = XGBClassifier(n_jobs=1); model.load_model(directory/(name+'.json'))
            p = temperature(model.predict_proba(saved['features'][:, :width]), calibration['temperatures'][name])
            check('reloaded_'+name, bool(np.allclose(p, saved[name], atol=1e-8)))
        check('frozen_comparator', bool(np.allclose(study.frozen(data, ids), saved['frozen'], atol=1e-8)))
        for name, report_key in (('sequence', 'sequence'), ('aggregate_control', 'aggregate_control'),
                                 ('frozen', 'frozen_live'), ('frequency', 'training_frequency')):
            p = saved[name]; expected = report['direction_metrics'][report_key]
            check('valid_probability_'+name, bool(np.isfinite(p).all() and (p >= 0).all() and np.allclose(p.sum(axis=1), 1)))
            check('accuracy_'+name, np.isclose((p.argmax(axis=1) == y).mean(), expected['accuracy']))
            brier = ((p-np.eye(3)[y])**2).sum(axis=1).mean()
            check('brier_'+name, np.isclose(brier, expected['brier']))
            selected = (p.max(axis=1) >= .6) & (p.argmax(axis=1) != 1)
            check('selected_count_'+name, int(selected.sum()) == expected['selected_calls'])
        model = XGBRegressor(n_jobs=1); model.load_model(directory/'close-grid.json')
        raw = model.predict(study.expand(saved['features'])).reshape(n, 6, 3)
        q = saved['mark'][:, None, None]+saved['scale'][:, None, None]*study.corrected(raw, calibration['joint_band_correction'])
        check('reloaded_close_grid', bool(np.allclose(q, saved['close_grid'], atol=1e-8)))
        base = saved['mark'][:, None, None]+saved['scale'][:, None, None]*study.corrected(
            np.tile(calibration['baseline_shape'], (n, 1, 1)), calibration['baseline_correction'])
        check('baseline_grid', bool(np.allclose(base, saved['baseline_grid'], atol=1e-8)))
        scores = {}
        for name, key in (('sequence', 'close_grid'), ('mark_baseline', 'baseline_grid')):
            q = saved[key]; truth = saved['actual_path']
            check('ordered_grid_'+name, bool((np.diff(q, axis=2) >= 0).all() and np.isfinite(q).all()))
            lo, mid, hi = q[:, :, 0], q[:, :, 1], q[:, :, 2]
            scores[name] = dict(mae=abs(mid-truth).mean(axis=1), mean_width=(hi-lo).mean(axis=1),
                joint_coverage=((truth >= lo) & (truth <= hi)).all(axis=1).astype(float),
                marginal_coverage=((truth >= lo) & (truth <= hi)).mean(axis=1),
                band_score=(hi-lo+10*(np.maximum(lo-truth, 0)+np.maximum(truth-hi, 0))).mean(axis=1))
            for metric, values in scores[name].items():
                check(name+'_'+metric, bool(np.isclose(values.mean(), report['path'][name][metric])))
        for metric in ('mae', 'band_score'):
            interval = paired_interval(scores['mark_baseline'][metric]-scores['sequence'][metric], origins)
            check('paired_interval_'+metric, bool(np.allclose(interval, report['path']['gain_intervals'][metric])))
    check('not_published', report['published'] is False and report['execution_eligible'] is False)
    check('no_reliability_claim', report['reliable_direction_established'] is False and report['reliable_path_established'] is False)
    result = dict(study_id=report['study_id'], checks_passed=len(checks), checks=checks,
        targets=n, dates=len(np.unique(origins//86400_000_000)), software_audit_passed=True,
        reliable_direction_established=False, reliable_path_established=False)
    with output.open('x', encoding='utf-8') as f: json.dump(result, f, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != 'checks'}))


if __name__ == '__main__': main()
