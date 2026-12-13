"""Verify offline study hashes and statistics; optional complete causal replay."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import digest
from gold_observatory.strategy_lab import SCENARIOS, review, study_cohort, summary
from scripts.study_extended_entries import read_frozen


def checked(path):
    body = json.loads(path.read_text(encoding='utf-8'))
    if digest({k: v for k, v in body.items() if k != 'checksum'}) != body.get('checksum'):
        raise ValueError('Document checksum mismatch: ' + path.name)
    return body


def verify(directory, replay=False):
    directory = Path(directory)
    spec = checked(directory / 'specification.json'); report = checked(directory / 'study.json')
    if report['specification_checksum'] != spec['checksum']:
        raise ValueError('Specification binding mismatch')
    if hashlib.sha256((ROOT / 'gold_observatory/strategy_lab.py').read_bytes()).hexdigest() != spec['code_sha256']:
        raise ValueError('Research producer code changed')
    if hashlib.sha256((ROOT / 'scripts/study_strategy_lab.py').read_bytes()).hexdigest() != spec['runner_sha256']:
        raise ValueError('Research runner code changed')
    source = Path(spec['input_manifest']).parent
    inventory = json.loads(Path(spec['input_manifest']).read_text())
    if digest(inventory['inventory']) != spec['input_checksum'] or inventory['checksum'] != spec['input_checksum']:
        raise ValueError('Input manifest binding mismatch')
    evaluations = paths_count = 0
    for cohort in report['cohorts']:
        market, frame = cohort['instrument'], cohort['timeframe']
        if cohort['input'] != inventory['inventory'][market][frame]:
            raise ValueError('Cohort inputs changed')
        bars = read_frozen(source, cohort['input'])
        for scenario, result in cohort['scenarios'].items():
            pathfile = directory / result['paths_file']
            if pathfile.parent != directory or pathfile.suffix != '.gz':
                raise ValueError('Invalid trade file path')
            trades = {name: [] for name in result['models']}
            with gzip.open(pathfile, 'rt', encoding='utf-8') as stream:
                for raw in stream:
                    row = json.loads(raw); model = row.pop('model')
                    trades[model].append(row); paths_count += 1
            for model, paths in trades.items():
                row = result['models'][model]
                if digest(paths) != row['path_checksum'] or summary(paths, spec['multiplicity_trials']) != row['summary']:
                    raise ValueError('Trade/statistic mismatch')
                evaluations += 1
            if replay:
                reproduced, reproduced_paths = study_cohort(bars, spec['costs'][market], SCENARIOS[scenario], spec['multiplicity_trials'])
                for model in result['models']:
                    if (digest(reproduced_paths[model]) != result['models'][model]['path_checksum']
                            or reproduced['models'][model]['summary'] != result['models'][model]['summary']):
                        raise ValueError('Causal replay mismatch')
                if reproduced['folds'] != result['folds']:
                    raise ValueError('Selector fit/fold reproduction mismatch')
        for model, row in cohort['scenarios']['base']['models'].items():
            expected = review(row, cohort['scenarios']['double_cost']['models'][model],
                              cohort['scenarios']['delay_funding']['models'][model])
            if row['review'] != expected:
                raise ValueError('Review mismatch')
        print(json.dumps({'verified': market + '/' + frame, 'full_replay': replay}), flush=True)
    return {'verified': True, 'cohorts': len(report['cohorts']), 'portfolio_evaluations': evaluations,
            'related_trade_paths': paths_count, 'full_causal_replay': replay,
            'report_checksum': report['checksum'], 'execution_enabled': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--replay', action='store_true')
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args()
    result = verify(args.directory.resolve(), args.replay)
    if args.proof:
        with args.proof.open('x', encoding='utf-8') as f: json.dump(result, f, indent=2)
    print(json.dumps(result), flush=True)
