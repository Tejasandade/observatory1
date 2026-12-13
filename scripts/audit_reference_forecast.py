"""Reconstruct the reference-feed experiment and audit saved models and metrics."""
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
    from gold_observatory import reference_forecast_study as ref
    from gold_observatory import sequence_forecast_study as base
    from gold_observatory import separated_sequence_study as separated
    from gold_observatory.forecast_study import temperature
    from gold_observatory.price_range_study import paired_interval
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory'); parser.add_argument('--output', required=True)
    args = parser.parse_args(); directory = Path(args.directory); output = Path(args.output)
    if output.exists(): raise ValueError('Previous audit must be preserved')
    if os.name == 'nt': psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    checks = []
    def check(name, okay):
        if not okay: raise AssertionError(name)
        checks.append(name)
    plan = json.loads((directory/'plan.json').read_text())
    report = json.loads((directory/'report.json').read_text())
    cal = json.loads((directory/'calibration.json').read_text())
    check('configuration', plan['config'] == ref.CONFIG == report['config'])
    for name, expected in plan['source_fingerprints'].items():
        check('source_'+name, hashlib.sha256((Path('gold_observatory')/name).read_bytes()).hexdigest() == expected)
    check('downloader_source', hashlib.sha256(Path('scripts/download_reference_history.py').read_bytes()).hexdigest() == plan['download_script_sha256'])
    check('reference_manifest', hashlib.sha256((ref.REF_ROOT/'manifest.json').read_bytes()).hexdigest() == plan['reference_manifest_sha256'])
    for name, expected in plan['protected_manifests'].items():
        check('live_manifest_'+name, hashlib.sha256((base.ROOT/name).read_bytes()).hexdigest() == expected)
    for name, expected in report['artifact_hashes'].items():
        check('artifact_'+name, hashlib.sha256((directory/name).read_bytes()).hexdigest() == expected)
    refs, manifest = ref.load_references()
    for name, metadata in manifest['feeds'].items():
        for page in metadata['pages']:
            if hashlib.sha256((ref.REF_ROOT/page['file']).read_bytes()).hexdigest() != page['sha256']:
                raise AssertionError('raw_page_'+page['file'])
        check('all_raw_pages_'+name, True)
    with np.load(directory/'predictions.npz', allow_pickle=False) as f: saved = {k: f[k] for k in f.files}
    origins = saved['origins']; y = saved['targets']; n = len(y)
    check('disjoint_targets', (np.diff(origins) >= 10*base.MINUTE).all())
    check('reserved_window_excluded', (origins+2*base.PARENT < base.iso_us(ref.CONFIG['test_end'])).all())
    rows, audits = separated.read_sources_bounded(base.PATHS)
    check('price_cache_hashes', audits == plan['price_sources'])
    rows = rows[(rows['start_us'] >= origins.min()-240*base.MINUTE) &
                (rows['end_us'] <= base.iso_us(ref.CONFIG['test_end']))]
    with threadpool_limits(limits=1):
        data = ref.dataset(rows, refs); ids = data['parts']['test']
        for name, key in (('origins', 'origins'), ('features', 'x'), ('targets', 'targets'),
                          ('actual_path', 'actual_path'), ('mark', 'mark'), ('scale', 'scale')):
            check('reconstructed_'+name, np.array_equal(saved[name], data[key][ids]))
        pos = np.searchsorted(rows['start_us'], origins)
        body = rows['close'][pos+9]-rows['open'][pos+5]
        check('own_open_colour_labels', np.array_equal(y, np.where(body>.01, 2, np.where(body<-.01, 0, 1))))
        # Direct, timestamp-based source checks independent of the feature constructor.
        for name, feed in refs.items():
            cutoff = origins+3*base.MINUTE
            positions = np.searchsorted(feed['end_us'], cutoff, side='right')-1
            check('reference_cutoff_'+name, np.array_equal(feed['end_us'][positions], cutoff))
            check('full_reference_context_'+name, (np.diff(feed['start_us'][positions[:,None]+np.arange(-30,1)], axis=1) == base.MINUTE).all())
        feature_offset = len(base.FEATURE_NAMES)
        for k, a, b in (('trade_index_last', rows, refs['index']), ('trade_mark_last', rows, refs['mark']),
                         ('mark_index_last', refs['mark'], refs['index'])):
            cutoff = origins+3*base.MINUTE
            av = a['close'][np.searchsorted(a['end_us'], cutoff)]
            bv = b['close'][np.searchsorted(b['end_us'], cutoff)]
            expected = ((av-bv)/saved['scale']).astype('float32')
            check('independent_'+k, np.array_equal(expected, saved['features'][:,feature_offset+ref.REF_NAMES.index(k)]))
        for name, width in (('control', len(base.FEATURE_NAMES)), ('reference', len(ref.CONFIG['feature_names']))):
            model = XGBClassifier(n_jobs=1); model.load_model(directory/(name+'-colour.json'))
            p = temperature(model.predict_proba(saved['features'][:,:width]), cal['temperatures'][name])
            check('reloaded_colour_'+name, np.allclose(p, saved[name], atol=1e-8)); del model
            model = XGBRegressor(n_jobs=1); model.load_model(directory/(name+'-path.json'))
            raw = model.predict(base.expand(saved['features'][:,:width])).reshape(n,6,3)
            check('reloaded_raw_path_'+name, np.allclose(raw, saved[name+'_raw_grid'], atol=1e-8))
            grid = saved['mark'][:,None,None]+saved['scale'][:,None,None]*base.corrected(raw, cal['band_corrections'][name])
            check('reloaded_corrected_path_'+name, np.allclose(grid, saved[name+'_grid'], atol=1e-8)); del model
        check('frozen_live_predictions', np.allclose(base.frozen(data, ids), saved['frozen'], atol=1e-8))
        check('frequency_predictions', np.allclose(saved['frequency'], np.tile(cal['prior'],(n,1))))
        baseline = saved['mark'][:,None,None]+saved['scale'][:,None,None]*base.corrected(
            np.tile(cal['baseline_shape'],(n,1,1)),cal['baseline_correction'])
        check('baseline_path', np.allclose(baseline, saved['baseline_grid'], atol=1e-8))
        for name in ('control','reference','frozen','frequency'):
            p = saved[name]; metric = report['direction_metrics'][name]
            check('valid_probability_'+name, np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(axis=1),1))
            check('accuracy_'+name, np.isclose((p.argmax(axis=1)==y).mean(), metric['accuracy']))
            check('brier_'+name, np.isclose(((p-np.eye(3)[y])**2).sum(axis=1).mean(), metric['brier']))
            calls = (p.max(axis=1)>=.6)&(p.argmax(axis=1)!=1)
            check('selected_calls_'+name, int(calls.sum()) == metric['selected_calls'])
        scores = {}
        for name in ('reference','control','baseline'):
            q = saved[name+'_grid']; actual = saved['actual_path']; lo, mid, hi = q[:,:,0],q[:,:,1],q[:,:,2]
            check('ordered_finite_path_'+name, np.isfinite(q).all() and (np.diff(q,axis=2)>=0).all())
            scores[name] = dict(mae=abs(mid-actual).mean(axis=1),mean_width=(hi-lo).mean(axis=1),
                joint_coverage=((lo<=actual)&(actual<=hi)).all(axis=1).astype(float),
                marginal_coverage=((lo<=actual)&(actual<=hi)).mean(axis=1),
                band_score=(hi-lo+10*np.maximum(lo-actual,0)+10*np.maximum(actual-hi,0)).mean(axis=1))
            for metric, v in scores[name].items():
                check(name+'_'+metric,np.isclose(v.mean(),report['path']['metrics'][name][metric]))
        for name in ('control','baseline'):
            for metric in ('mae','band_score'):
                check('interval_'+name+'_'+metric,np.allclose(paired_interval(scores[name][metric]-scores['reference'][metric],origins),report['path']['gain_intervals'][name][metric]))
        check('acceptance_results_recomputed', ref.assess_arrays(saved)['direction'] == report['direction'])
    check('no_model_promoted', report['published'] is False and report['execution_eligible'] is False)
    check('no_false_reliability', report['reliable_direction_established'] is False and report['reliable_path_established'] is False)
    result = dict(study_id=report['study_id'], checks_passed=len(checks), checks=checks,
        targets=n, dates=len(np.unique(origins//86400_000_000)), software_audit_passed=True,
        reliable_direction_established=False,reliable_path_established=False)
    with output.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='checks'}))


if __name__ == '__main__': main()
