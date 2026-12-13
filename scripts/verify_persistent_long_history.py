"""Rebuild preserved public candles and replay the long-history challenge."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import digest, iso_us
from gold_observatory.persistent_portfolio import MARKETS, simulate, score
from scripts.study_persistent_portfolio import checked
from scripts.study_strategy_transfer import decode


def verify(directory):
    directory = Path(directory)
    spec = checked(directory / 'protocol.json'); report = checked(directory / 'report.json')
    if spec['checksum'] != report['protocol_checksum']: raise ValueError('Challenge binding differs')
    for name, h in spec['code_sha256'].items():
        if hashlib.sha256((ROOT / 'gold_observatory' / name).read_bytes()).hexdigest() != h:
            raise ValueError('Portfolio code changed')
    if hashlib.sha256((ROOT / 'scripts/study_strategy_transfer.py').read_bytes()).hexdigest() != spec['parser_sha256']:
        raise ValueError('Frozen source parser changed')
    if hashlib.sha256((ROOT / 'scripts/challenge_persistent_long_history.py').read_bytes()).hexdigest() != spec['runner_sha256']:
        raise ValueError('Long-history runner changed')
    data = {}; source_rows = quarantined = 0
    for market, source in report['acquisition'].items():
        bars = []; cursor = iso_us(spec['start']); stop = iso_us(spec['end'])
        for meta in source['pages']:
            path = directory / meta['file']
            if hashlib.sha256(path.read_bytes()).hexdigest() != meta['sha256']:
                raise ValueError('Raw public response differs')
            with gzip.open(path, 'rt') as f: saved = json.load(f)
            rows = saved['response']; rejected = []
            selected = decode(rows, {'duration_s': 3600}, cursor, stop, quarantine=rejected)
            if rejected != meta['quarantined'] or len(selected) != meta['accepted_rows']:
                raise ValueError('Quarantined source intervals differ')
            quarantined += len(rejected); bars.extend(selected)
            cursor = int(rows[-1][0]) * 1000 + 3600_000_000
        if digest(bars) != source['normalized_checksum'] or len(bars) != source['bars']:
            raise ValueError('Normalized public input changed')
        data[market] = bars; source_rows += len(bars)
    count = events = 0
    for policy, cases in report['results'].items():
        for scenario, expected in cases.items():
            with gzip.open(directory / expected['file'], 'rt') as f: saved = json.load(f)
            result = simulate(data, {m: [] for m in MARKETS}, spec['products'], policy,
                              spec['scenarios'][scenario], iso_us(spec['start']), iso_us(spec['end']))
            if digest(saved) != expected['path_checksum'] or digest(result) != expected['path_checksum'] or score(result, 12) != expected['score']:
                raise ValueError('Long-history portfolio/cash replay differs')
            count += 1; events += len(result['orders'])
    return {'verified': True, 'public_candles_rebuilt': source_rows, 'shortened_intervals_quarantined': quarantined,
            'portfolio_scenarios_replayed': count, 'related_order_events_reproduced': events,
            'report_checksum': report['checksum'], 'network_used': False, 'live_database_opened': False,
            'execution_enabled': False, 'reliability_established': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path); parser.add_argument('--proof', type=Path)
    args = parser.parse_args(); result = verify(args.directory)
    if args.proof:
        with args.proof.open('x', encoding='utf-8') as f: json.dump(result, f, indent=2)
    print(json.dumps(result), flush=True)
