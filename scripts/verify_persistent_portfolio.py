"""Replay portfolio/cash accounting from frozen files without the live journal."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import digest, iso_us
from gold_observatory.persistent_portfolio import MARKETS, SCENARIOS, simulate, score
from scripts.study_persistent_portfolio import checked, rows, market_walk, percentile


def verify(parent_directory, challenge_directory=None):
    parent_directory = Path(parent_directory)
    spec = checked(parent_directory / 'protocol.json'); report = checked(parent_directory / 'report.json')
    if report['protocol_checksum'] != spec['checksum']: raise ValueError('Portfolio protocol binding mismatch')
    for name, h in spec['code_sha256'].items():
        if hashlib.sha256((ROOT / 'gold_observatory' / name).read_bytes()).hexdigest() != h:
            raise ValueError('Portfolio code differs from its frozen version')
    inputs = Path(spec['input_directory']); manifest = checked(inputs / 'manifest.json')
    if manifest['checksum'] != spec['input_manifest_checksum']: raise ValueError('Input manifest differs')
    prices = {m: rows(inputs, manifest['markets'][m]['native']['1h']) for m in MARKETS}
    funding = {m: rows(inputs, manifest['markets'][m]['references']['funding']) for m in MARKETS}
    audit = checked(parent_directory / 'execution-audit.json')
    if audit['checksum'] != spec['execution_audit_checksum']: raise ValueError('Execution audit differs')
    for observation in audit['sample']:
        market = observation['instrument']; p = spec['products'][market]
        a = market_walk(observation['asks'], 10000, observation['mid'], p['contract_value'])
        b = market_walk(observation['bids'], 10000, observation['mid'], p['contract_value'])
        if abs(max(0, a - observation['asks'][0][0]) - observation['extra_buy_impact']) > 1e-8 or abs(max(0, observation['bids'][0][0] - b) - observation['extra_sell_impact']) > 1e-8:
            raise ValueError('Verified-depth walk differs')
    count = orders = daily = 0
    for policy, cases in report['results'].items():
        for scenario, expected in cases.items():
            if scenario == 'review': continue
            with gzip.open(parent_directory / expected['file'], 'rt') as f: recorded = json.load(f)
            result = simulate(prices, funding, spec['products'], policy, SCENARIOS[scenario], iso_us(spec['start']), iso_us(spec['end']))
            if digest(recorded) != expected['path_checksum'] or digest(result) != expected['path_checksum'] or score(result, 28) != expected['score']:
                raise ValueError('Portfolio reproduction mismatch')
            count += 1; orders += len(result['orders']); daily += expected['score']['days']
    if challenge_directory:
        directory = Path(challenge_directory)
        plan = checked(directory / 'protocol.json'); challenge = checked(directory / 'report.json')
        if plan['parent_report_checksum'] != report['checksum'] or plan['parent_protocol_checksum'] != spec['checksum'] or challenge['protocol_checksum'] != plan['checksum']:
            raise ValueError('Earlier challenge binding differs')
        for period, groups in challenge['results'].items():
            start, end = plan['periods'][period]
            for policy, cases in groups.items():
                for scenario, expected in cases.items():
                    with gzip.open(directory / expected['file'], 'rt') as f: recorded = json.load(f)
                    result = simulate(prices, funding, spec['products'], policy, SCENARIOS[scenario], iso_us(start), iso_us(end))
                    if digest(recorded) != expected['path_checksum'] or digest(result) != expected['path_checksum'] or score(result, 32) != expected['score']:
                        raise ValueError('Earlier challenge reproduction mismatch')
                    count += 1; orders += len(result['orders']); daily += expected['score']['days']
    return {'verified': True, 'portfolio_scenarios_replayed': count, 'related_order_events_reproduced': orders,
            'related_daily_observations_reproduced': daily, 'main_report_checksum': report['checksum'],
            'live_database_opened': False, 'network_used': False, 'execution_enabled': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path); parser.add_argument('--challenge', type=Path)
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args(); result = verify(args.directory, args.challenge)
    if args.proof:
        with args.proof.open('x', encoding='utf-8') as f: json.dump(result, f, indent=2)
    print(json.dumps(result), flush=True)
