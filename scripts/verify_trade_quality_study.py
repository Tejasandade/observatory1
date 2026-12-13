"""Restore native model files and reproduce saved monthly paper decisions.

Research environment only. No network, source journal, account or live model
manifest is opened. Both candidate and price-control portfolios are checked.
"""
import argparse
import gc
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import digest, iso_us
from gold_observatory import trade_quality as tq
from gold_observatory import trade_quality_study as study
from gold_observatory.strategy_lab import SCENARIOS, contexts, summary


def verify(directory):
    import numpy as np
    from threadpoolctl import threadpool_limits
    directory = Path(directory).resolve()
    report = study.checked(directory / 'report.json')
    protocol = json.loads((directory / 'protocol.json').read_text())
    if digest({k: v for k, v in protocol.items() if k not in ('checksum', 'registered_us')}) != protocol['checksum']:
        raise ValueError('Trade-learning protocol checksum mismatch')
    if report['protocol_checksum'] != protocol['checksum']:
        raise ValueError('Trade-learning protocol binding differs')
    for name, expected in protocol['code_sha256'].items():
        if hashlib.sha256((ROOT / 'gold_observatory' / name).read_bytes()).hexdigest() != expected:
            raise ValueError('Frozen trade producer changed: ' + name)
    for name, expected in report['artifact_hashes'].items():
        path = (directory / name).resolve()
        if not path.is_relative_to(directory) or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('Research artifact changed: ' + name)
    inputs = Path(protocol['inputs']); manifest = study.checked(inputs / 'manifest.json')
    if manifest['checksum'] != protocol['inputs_checksum']:
        raise ValueError('Historical inputs binding mismatch')
    # Check preserved provider payloads, including the two missing OI hours;
    # successful responses are not silently treated as complete coverage.
    for request in manifest['requests']:
        if hashlib.sha256((inputs / request['file']).read_bytes()).hexdigest() != request['sha256']:
            raise ValueError('Preserved public input response changed')
    data = study.load_data(directory, report['datasets'])
    reproduced = {label: {name: {kind: [] for kind in ('diagnostic', 'qualified', 'double_cost', 'delay_funding')}
                          for name in tq.MODEL_NAMES} for label in data}
    predictions_checked = 0; portfolios = 0
    with threadpool_limits(limits=1):
        for fold in report['folds']:
            folder = directory / ('fold-' + str(fold['fold']))
            models, linear = study.load_models(folder)
            test_start, test_end = fold['test_start_us'], fold['test_end_us']
            qual_start = fold['calibration_before_us']
            for label, values in data.items():
                selected = (values['event_us'] >= qual_start) & (values['event_us'] < test_end)
                records = study.record_subset(values, selected)
                raw = study.raw_predictions(models, linear, values['x'][selected])
                meta = report['datasets'][label]
                bars = study.read_rows(inputs, manifest['markets'][meta['market']]['native'][meta['frame']]); ctxs = contexts(bars)
                with np.load(folder / (label + '-predictions.npz'), allow_pickle=False) as saved:
                    if not np.array_equal(saved['event_us'], values['event_us'][selected]) or not np.array_equal(saved['side'], values['side'][selected]):
                        raise ValueError('Prediction/action alignment changed')
                    for name, row in fold['cohorts'][label].items():
                        if 'calibration' not in row: continue
                        e, p = study.apply_calibration(raw[name], row['calibration'])
                        np.testing.assert_allclose(e, saved[name + '_expected'], rtol=1e-7, atol=1e-7)
                        np.testing.assert_allclose(p, saved[name + '_probability'], rtol=1e-7, atol=1e-7)
                        predictions_checked += len(e)
                        qpaths = tq.portfolio(records, e, p, qual_start, test_start)
                        gate = study.qualification(qpaths)
                        if gate != row['qualification']: raise ValueError('Past-only model qualification differs')
                        diagnostic = tq.portfolio(records, e, p, test_start, test_end)
                        qualified = diagnostic if gate['qualified'] else []
                        if summary(diagnostic, 18) != row['diagnostic'] or summary(qualified, 18) != row['qualified']:
                            raise ValueError('Monthly paper statistic mismatch')
                        for kind, paths in (('diagnostic', diagnostic), ('qualified', qualified)):
                            reproduced[label][name][kind].extend([{**r, 'fold': fold['fold']} for r in paths]); portfolios += 1
                        for scenario in ('double_cost', 'delay_funding'):
                            paths = []
                            if gate['qualified']:
                                r, x, z = study.stressed(records, (e, p), bars, ctxs, protocol['costs'][meta['market']], SCENARIOS[scenario])
                                paths = tq.portfolio(r, x, z, test_start, test_end)
                            if summary(paths, 18) != row['sensitivity'][scenario]:
                                raise ValueError('Execution sensitivity mismatch')
                            reproduced[label][name][scenario].extend([{**r, 'fold': fold['fold']} for r in paths]); portfolios += 1
                del bars, ctxs, records, raw; gc.collect()
            del models, linear; gc.collect()
            print(json.dumps({'verified_fold': fold['fold'], 'predictions': predictions_checked}), flush=True)
    paths_checked = 0
    for label, models in reproduced.items():
        for name, kinds in models.items():
            expected = report['cohorts'][label][name]
            for kind, paths in kinds.items():
                artifact = expected[kind]
                with gzip.open(directory / artifact['paths_file'], 'rt') as f: saved = [json.loads(raw) for raw in f]
                if (digest(paths) != artifact['path_checksum'] or digest(saved) != artifact['path_checksum']
                        or summary(paths, 18) != artifact['summary']):
                    raise ValueError('Full paper path reproduction differs')
                paths_checked += len(paths)
            gain = study.paired_daily_gain(kinds['qualified'], reproduced[label]['price_xgb']['qualified'], iso_us(tq.FOLDS[0]), iso_us(tq.FOLDS[-1]))
            if gain != expected['paired_price_control']:
                raise ValueError('Matched price-only comparison differs')
    return {'verified': True, 'monthly_portfolio_views_checked': portfolios,
            'counterfactual_prediction_pairs_checked': predictions_checked,
            'related_paper_paths_reproduced': paths_checked, 'report_checksum': report['checksum'],
            'source_journal_opened': False, 'network_used': False,
            'execution_enabled': False, 'reliability_established': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args(); result = verify(args.directory)
    if args.proof:
        with args.proof.open('x', encoding='utf-8') as f: json.dump(result, f, indent=2)
    print(json.dumps(result), flush=True)
