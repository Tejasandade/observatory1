"""Rebuild normalized candles from preserved public responses and replay leads."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import digest, iso_us
from gold_observatory.strategy_lab import EXPERTS, contexts, simulate, summary
from scripts.study_strategy_transfer import decode
from scripts.verify_strategy_lab import checked


def verify(directory):
    directory = Path(directory).resolve()
    spec = checked(directory / 'specification.json'); report = checked(directory / 'study.json')
    if spec['checksum'] != report['specification_checksum']:
        raise ValueError('Transfer protocol mismatch')
    if hashlib.sha256((ROOT / 'gold_observatory/strategy_lab.py').read_bytes()).hexdigest() != spec['strategy_code_sha256']:
        raise ValueError('Strategy producer changed')
    if hashlib.sha256((ROOT / 'scripts/study_strategy_transfer.py').read_bytes()).hexdigest() != spec['runner_sha256']:
        raise ValueError('Transfer producer changed')
    count = evaluations = 0
    for result, case in zip(report['cases'], spec['cases'], strict=True):
        if (result['symbol'], result['frame'], result['primary']) != (case['symbol'], case['frame'], case['primary']):
            raise ValueError('Transfer case changed')
        bars = []; cursor = iso_us(case['start']); stop = iso_us(case['end'])
        for page in result['pages']:
            with gzip.open(directory / page['file'], 'rb') as f: raw = f.read()
            if hashlib.sha256(raw).hexdigest() != page['sha256_response']:
                raise ValueError('Provider response changed')
            data = json.loads(raw); quarantine = []
            selected = decode(data, case, cursor, stop, quarantine=quarantine)
            if len(selected) != page['rows'] or quarantine != page['quarantined']:
                raise ValueError('Provider exclusions changed')
            bars.extend(selected)
            cursor = int(data[-1][0]) * 1000 + case['duration_s'] * 1_000_000
        if digest(bars) != result['sha256_normalized'] or len(bars) != result['bars']:
            raise ValueError('Normalized historical input changed')
        count += len(bars); ctxs = contexts(bars)
        for scenario, models in result['scenarios'].items():
            for name, expected in models.items():
                with gzip.open(directory / expected['paths_file'], 'rt') as f:
                    paths = [json.loads(raw) for raw in f]
                if digest(paths) != expected['path_checksum'] or summary(paths, 6) != expected['summary']:
                    raise ValueError('Transfer trade/statistic mismatch')
                expert = next(e for e in EXPERTS if e.id == name)
                replay, skipped = simulate(bars, ctxs, spec['costs'][case['cost_market']], spec['scenarios'][scenario], lambda i, c, e=expert: e)
                if digest(replay) != expected['path_checksum'] or skipped != expected['skips']:
                    raise ValueError('Transfer causal replay mismatch')
                evaluations += 1
    return {'verified': True, 'raw_candles_rebuilt': count, 'portfolio_evaluations_replayed': evaluations,
            'full_causal_replay': True, 'report_checksum': report['checksum'],
            'source': 'Preserved earlier-period Binance public responses; no network or live database opened',
            'execution_enabled': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args(); result = verify(args.directory)
    if args.proof:
        with args.proof.open('x', encoding='utf-8') as f: json.dump(result, f, indent=2)
    print(json.dumps(result), flush=True)
