"""Fixed earlier-regime challenge; no new threshold search or live publication."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import canonical, digest, iso_us, now_us
from gold_observatory.persistent_portfolio import MARKETS, SCENARIOS, simulate, score
from scripts.study_persistent_portfolio import checked, rows

PARENT = ROOT / 'artifacts/persistent-portfolio-20261102'
DEST = ROOT / 'artifacts/persistent-portfolio-earlier-20261102'


def run():
    parent = checked(PARENT / 'protocol.json'); previous = checked(PARENT / 'report.json')
    if previous['protocol_checksum'] != parent['checksum']: raise ValueError('Parent study binding differs')
    for name, h in parent['code_sha256'].items():
        if hashlib.sha256((ROOT / 'gold_observatory' / name).read_bytes()).hexdigest() != h:
            raise ValueError('Do not change frozen portfolio producer')
    DEST.mkdir()
    spec = {'version': 'persistent-earlier-challenge-v1', 'registered_us': now_us(),
            'parent_protocol_checksum': parent['checksum'], 'parent_report_checksum': previous['checksum'],
            'periods': {'earlier': ['2026-03-20T00:00:00Z', '2026-07-01T00:00:00Z'],
                        'whole_diagnostic': ['2026-03-20T00:00:00Z', '2026-11-01T00:00:00Z']},
            'policies': ['adaptive_daily', 'trend_daily', 'vol_long_control', 'cash_control'],
            'primary': 'adaptive_daily', 'scenarios': SCENARIOS,
            'selection': 'Adaptive lead plus primary trend and controls fixed before this earlier-period test. Same parameters/costs. Whole window is related diagnostic, not independent replication.',
            'code_sha256': parent['code_sha256'], 'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'promotion_allowed': False, 'execution_enabled': False}
    spec['checksum'] = digest(spec)
    with (DEST / 'protocol.json').open('x', encoding='utf-8') as f: json.dump(spec, f, indent=2)
    inputs = Path(parent['input_directory']); manifest = checked(inputs / 'manifest.json')
    prices = {m: rows(inputs, manifest['markets'][m]['native']['1h']) for m in MARKETS}
    funding = {m: rows(inputs, manifest['markets'][m]['references']['funding']) for m in MARKETS}
    report = {'protocol_checksum': spec['checksum'], 'results': {}, 'reliability_established': False,
              'promotion_allowed': False, 'execution_enabled': False}
    for period, (start, end) in spec['periods'].items():
        report['results'][period] = {}
        for policy in spec['policies']:
            report['results'][period][policy] = {}
            for scenario, parameters in SCENARIOS.items():
                result = simulate(prices, funding, parent['products'], policy, parameters, iso_us(start), iso_us(end))
                filename = period + '-' + policy + '-' + scenario + '.json.gz'
                with gzip.open(DEST / filename, 'xt', encoding='utf-8') as f: f.write(canonical(result))
                measured = score(result, 32)
                report['results'][period][policy][scenario] = {'score': measured, 'file': filename, 'path_checksum': digest(result)}
                print(canonical({'period': period, 'policy': policy, 'scenario': scenario,
                                 'net_return': measured['net_return'], 'drawdown': measured['max_close_drawdown']}), flush=True)
    report['checksum'] = digest(report)
    with (DEST / 'report.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    print(canonical({'completed': True, 'checksum': report['checksum']}), flush=True)


if __name__ == '__main__': run()
