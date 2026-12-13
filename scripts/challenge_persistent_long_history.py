"""Fixed long-history price-transfer challenge. No live publication/trading.

Earlier Binance spot prices are NOT executable Delta perpetual fills. Current
Delta fees, quantities, short positions and adverse carry are hypothetical
sensitivities. Preserve all outcomes and missing/shortened intervals.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import canonical, digest, iso_us, now_us
from gold_observatory.persistent_portfolio import MARKETS, simulate, score
from scripts.study_persistent_portfolio import checked
from scripts.study_strategy_transfer import decode

DEST = ROOT / 'artifacts/persistent-long-history-20261102'
PARENT = ROOT / 'artifacts/persistent-portfolio-20261102'
ENDPOINT = 'https://data-api.binance.vision/api/v3/klines'
START = '2021-01-01T00:00:00Z'
END = '2026-01-01T00:00:00Z'
CASES = {'delta:PAXGUSD': 'PAXGUSDT', 'delta:BTCUSD': 'BTCUSDT'}
POLICIES = ('adaptive_daily', 'trend_daily', 'vol_long_control', 'cash_control')
SCENARIOS = {
    'adverse_carry': {'fee_multiplier': 1., 'delay_hours': 0, 'funding': 'adverse_annual', 'annual_rate': .1095},
    'double_cost_delay_adverse': {'fee_multiplier': 2., 'delay_hours': 1, 'funding': 'adverse_annual', 'annual_rate': .1095},
    'no_funding_diagnostic': {'fee_multiplier': 1., 'delay_hours': 0, 'funding': 'none'},
}


def acquire(client, directory, symbol):
    cursor, stop = iso_us(START), iso_us(END); bars = []; pages = []
    for index in range(50):
        if cursor >= stop: break
        path = directory / (symbol + f'-1h-page-{index:02d}.json.gz')
        params = {'symbol': symbol, 'interval': '1h', 'startTime': cursor // 1000,
                  'endTime': stop // 1000 - 1, 'limit': 1000}
        if path.exists():
            with gzip.open(path, 'rt') as f: saved = json.load(f)
            if saved['params'] != params: raise ValueError('Saved request differs')
        else:
            for attempt in range(3):
                try:
                    response = client.get(ENDPOINT, params=params); response.raise_for_status()
                    if len(response.content) > 2_000_000: raise ValueError('Oversized public response')
                    saved = {'params': params, 'received_us': now_us(), 'response': response.json()}
                    break
                except httpx.HTTPError:
                    if attempt == 2: raise
                    time.sleep(2 ** attempt)
            with gzip.open(path, 'xt', encoding='utf-8') as f: f.write(canonical(saved))
            time.sleep(.2)
        data = saved['response']; quarantine = []
        selected = decode(data, {'duration_s': 3600}, cursor, stop, quarantine=quarantine)
        pages.append({'file': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                      'raw_rows': len(data), 'accepted_rows': len(selected), 'quarantined': quarantine})
        if not data: break
        bars.extend(selected); cursor = int(data[-1][0]) * 1000 + 3600_000_000
        if index % 10 == 0: print(canonical({'download': symbol, 'pages': index + 1, 'rows': len(bars)}), flush=True)
    if cursor < stop: raise ValueError('Bounded requested period incomplete')
    return bars, pages


def main(directory=DEST):
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT / 'artifacts'): raise ValueError('Use isolated research artifacts')
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'report.json').exists(): raise ValueError('Do not overwrite a completed challenge')
    parent = checked(PARENT / 'protocol.json'); parent_report = checked(PARENT / 'report.json')
    core = {'version': 'persistent-long-history-v1', 'start': START, 'end': END, 'symbols': CASES,
            'policies': POLICIES, 'primary': 'adaptive_daily', 'scenarios': SCENARIOS,
            'parent_protocol_checksum': parent['checksum'], 'parent_report_checksum': parent_report['checksum'],
            'products': parent['products'], 'endpoint': ENDPOINT,
            'code_sha256': parent['code_sha256'],
            'parser_sha256': hashlib.sha256((ROOT / 'scripts/study_strategy_transfer.py').read_bytes()).hexdigest(),
            'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'scope': 'Isolated earlier-period Binance spot price-transfer stress; Delta costs/shorts/carry hypothetical. Price outcomes partly exposed in prior project research; not certified untouched.',
            'selection': 'Fixed adaptive lead and three controls before this input acquisition. No parameter tuning or test-selected subperiod.',
            'carry': 'Adverse 10.95% annual notional reserve for every held hour, no positive funding receipts. Not historical funding settlement verification.',
            'source_use': 'Offline isolated research only; no Binance-derived model or signals published to client engine.',
            'promotion_allowed': False, 'execution_enabled': False}
    core['checksum'] = digest(core); planned = directory / 'protocol.json'
    if planned.exists():
        old = checked(planned)
        if canonical({k: v for k, v in old.items() if k not in ('checksum', 'registered_us')}) != canonical({k: v for k, v in core.items() if k != 'checksum'}):
            raise ValueError('Long-history protocol changed')
    else:
        # checksum includes the registration time; core definitions still compare
        # canonically when a bounded download is resumed.
        saved = {**core, 'registered_us': now_us()}; saved.pop('checksum'); saved['checksum'] = digest(saved)
        with planned.open('x', encoding='utf-8') as f: json.dump(saved, f, indent=2)
    plan = checked(planned)
    for name, h in plan['code_sha256'].items():
        if hashlib.sha256((ROOT / 'gold_observatory' / name).read_bytes()).hexdigest() != h:
            raise ValueError('Frozen portfolio code changed')
    prices = {}; acquisition = {}
    with httpx.Client(timeout=25, headers={'User-Agent': 'Candlex-Offline-Research/1.0', 'Accept': 'application/json'}) as client:
        for market, symbol in CASES.items():
            bars, pages = acquire(client, directory, symbol); prices[market] = bars
            acquisition[market] = {'bars': len(bars), 'pages': pages, 'normalized_checksum': digest(bars),
                'gaps': sum(a['end_us'] != b['start_us'] for a, b in zip(bars, bars[1:]))}
    report = {'protocol_checksum': plan['checksum'], 'acquisition': acquisition, 'results': {},
              'reliability_established': False, 'execution_enabled': False, 'promotion_allowed': False}
    for policy in POLICIES:
        report['results'][policy] = {}
        for scenario, settings in SCENARIOS.items():
            result = simulate(prices, {m: [] for m in MARKETS}, parent['products'], policy, settings, iso_us(START), iso_us(END))
            filename = policy + '-' + scenario + '.json.gz'
            with gzip.open(directory / filename, 'xt', encoding='utf-8') as f: f.write(canonical(result))
            report['results'][policy][scenario] = {'score': score(result, 12), 'path_checksum': digest(result), 'file': filename}
            print(canonical({'policy': policy, 'scenario': scenario,
                             'net_return': report['results'][policy][scenario]['score']['net_return']}), flush=True)
    report['checksum'] = digest(report)
    with (directory / 'report.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    print(canonical({'completed': True, 'checksum': report['checksum']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, default=DEST)
    main(parser.parse_args().destination)
