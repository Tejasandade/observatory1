"""Earlier-period cross-venue challenge of fixed leads; isolated research only.

This is NOT Delta execution proof, a spot short-selling simulator, a licensed
production data integration, or a new search until a favourable result appears.
Public market data only. No API key, private account, message or order endpoint.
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
from gold_observatory.strategy_lab import (EXPERTS, SCENARIOS, contexts, simulate,
                                          summary, validate_bars)
from scripts.study_extended_entries import atomic

ENDPOINT = 'https://data-api.binance.vision/api/v3/klines'
CASES = (
    {'symbol': 'PAXGUSDT', 'frame': '4h', 'duration_s': 14400, 'start': '2021-01-01T00:00:00Z',
     'end': '2026-01-01T00:00:00Z', 'cost_market': 'delta:PAXGUSD',
     'primary': 'breakout-l60-h4', 'comparators': ['breakout-l20-h4', 'trend_pullback-l60-h12']},
    {'symbol': 'BTCUSDT', 'frame': '1d', 'duration_s': 86400, 'start': '2018-01-01T00:00:00Z',
     'end': '2026-01-01T00:00:00Z', 'cost_market': 'delta:BTCUSD',
     'primary': 'volatility_expansion-l60-h4', 'comparators': ['volatility_expansion-l20-h4', 'trend-l60-h12']},
)


def decode(rows, case, lower, upper, quarantine=None):
    """API milliseconds (explicitly checked), not Vision's mixed archive units."""
    result = []
    duration = case['duration_s'] * 1_000_000
    for r in rows:
        if not isinstance(r, list) or len(r) != 12:
            raise ValueError('Unexpected public candle schema')
        stamp = int(r[0]) * 1000
        close_us = int(r[6]) * 1000
        if not lower <= stamp < upper or stamp % duration:
            raise ValueError('Timestamp units, range or duration mismatch')
        if close_us != stamp + duration - 1000:
            # Provider maintenance/delist intervals can end early. Preserve the
            # raw row and expose the missing interval; never stretch it into a
            # full tradable candle. Unexpected overlong intervals still fail.
            if quarantine is not None and stamp <= close_us < stamp + duration - 1000:
                quarantine.append({'start_us': stamp, 'provider_close_us': close_us,
                                   'reason': 'Provider returned shortened interval; excluded'})
                continue
            raise ValueError('Timestamp units, range or duration mismatch')
        result.append({'start_us': stamp, 'end_us': stamp + duration, 'open': float(r[1]),
                       'high': float(r[2]), 'low': float(r[3]), 'close': float(r[4]),
                       'volume': float(r[5]), 'taker_buy_base_volume': float(r[9])})
        if result[-1]['volume'] < 0 or not 0 <= result[-1]['taker_buy_base_volume'] <= result[-1]['volume'] + 1e-6:
            raise ValueError('Invalid public volume')
    validate_bars(result)
    return result


def acquire(client, directory, case):
    start, stop = iso_us(case['start']), iso_us(case['end'])
    cursor = start; bars = []; pages = []
    # Predeclared hard request limit; no unbounded retry or date-range expansion.
    for index in range(20):
        if cursor >= stop: break
        params = {'symbol': case['symbol'], 'interval': case['frame'],
                  'startTime': cursor // 1000, 'endTime': stop // 1000 - 1, 'limit': 1000}
        response = client.get(ENDPOINT, params=params)
        response.raise_for_status()
        raw = response.content; data = response.json()
        filename = case['symbol'] + '-' + case['frame'] + f'-page-{index:02d}.json.gz'
        with gzip.open(directory / filename, 'xb') as f: f.write(raw)
        quarantined = []
        decoded = decode(data, case, cursor, stop, quarantine=quarantined)
        pages.append({'url': str(response.url), 'received_us': now_us(), 'file': filename,
                      'sha256_response': hashlib.sha256(raw).hexdigest(), 'rows': len(decoded),
                      'raw_rows': len(data), 'quarantined': quarantined})
        if not data: break
        bars.extend(decoded); cursor = int(data[-1][0]) * 1000 + case['duration_s'] * 1_000_000
        print(json.dumps({'download': case['symbol'], 'page': index, 'rows': len(bars)}), flush=True)
        time.sleep(.15)
    validate_bars(bars)
    if not bars or bars[0]['start_us'] != start or bars[-1]['end_us'] != stop:
        raise ValueError('Requested earlier-period coverage is incomplete')
    return bars, pages


def main(destination):
    out = (ROOT / destination).resolve()
    if not out.is_relative_to(ROOT / 'artifacts') or out.exists():
        raise ValueError('Use a new isolated artifacts directory')
    prior_root = ROOT / 'artifacts/strategy-lab-20261102'
    prior = json.loads((prior_root / 'study.json').read_text())
    if digest({k: v for k, v in prior.items() if k != 'checksum'}) != prior['checksum']:
        raise ValueError('Lead study checksum changed')
    cost_spec = json.loads((prior_root / 'specification.json').read_text())
    out.mkdir(parents=True)
    spec = {'version': 'earlier-cross-venue-challenge-v2', 'registered_us': now_us(),
            'lead_study_checksum': prior['checksum'], 'cases': CASES, 'costs': cost_spec['costs'],
            'scenarios': SCENARIOS, 'endpoint': ENDPOINT,
            'strategy_code_sha256': cost_spec['code_sha256'],
            'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'selection': 'Exactly two primary leads plus four fixed comparators, chosen before acquiring these inputs; no tuning on results.',
            'scope': 'Earlier-period Binance spot price-transfer stress. Delta fee/spread/slippage/funding scenarios are hypothetical on these prices. Spot shorts are hypothetical, not borrowable/executable fills.',
            'use': 'Offline isolated research only. No source data, trained model or derived signal is published to the client/trading engine.',
            'amendment': 'First acquisition attempt failed boundary validation before analysis: the provider returns some shortened maintenance intervals. Preserve attempt; v2 excludes and records these intervals as gaps, without filling them.',
            'limitations': ['USD/USDT and spot/perpetual basis differ', 'Final exchange revisions, as-of receipts unknown',
                            'Prior project price exposure not fully audited; not certified untouched history',
                            'All-year and primary metrics cannot be selected retrospectively to claim reliable performance'],
            'execution_enabled': False, 'promotion_allowed': False}
    spec['checksum'] = digest(spec); atomic(out / 'specification.json', spec)
    report = {'specification_checksum': spec['checksum'], 'cases': [], 'promotion_allowed': False,
              'reliability_established': False, 'execution_enabled': False}
    with httpx.Client(timeout=25, headers={'User-Agent': 'Candlex-Offline-Research/1.0', 'Accept': 'application/json'}) as client:
        for case in CASES:
            if hashlib.sha256((ROOT / 'gold_observatory/strategy_lab.py').read_bytes()).hexdigest() != spec['strategy_code_sha256']:
                raise ValueError('Frozen strategy code changed')
            bars, pages = acquire(client, out, case)
            ctxs = contexts(bars); ids = [case['primary'], *case['comparators']]
            row = {'symbol': case['symbol'], 'frame': case['frame'], 'primary': case['primary'],
                   'bars': len(bars), 'gaps': sum(a['end_us'] != b['start_us'] for a, b in zip(bars, bars[1:])),
                   'sha256_normalized': digest(bars), 'pages': pages, 'scenarios': {}}
            for scenario, parameters in SCENARIOS.items():
                row['scenarios'][scenario] = {}
                for identifier in ids:
                    expert = next(e for e in EXPERTS if e.id == identifier)
                    paths, skips = simulate(bars, ctxs, spec['costs'][case['cost_market']], parameters, lambda i, c, e=expert: e)
                    pathfile = case['symbol'] + '-' + case['frame'] + '-' + scenario + '-' + identifier + '-paths.jsonl.gz'
                    with gzip.open(out / pathfile, 'xb') as f:
                        for path in paths: f.write((canonical(path) + '\n').encode())
                    by_year = {}
                    from datetime import datetime, timezone
                    for path in paths:
                        year = str(datetime.fromtimestamp(path['entry_us'] / 1_000_000, timezone.utc).year)
                        by_year.setdefault(year, []).append(path)
                    row['scenarios'][scenario][identifier] = {
                        'summary': summary(paths, 6), 'by_year': {y: summary(v, 6) for y, v in by_year.items()},
                        'skips': skips, 'path_checksum': digest(paths), 'paths_file': pathfile}
            report['cases'].append(row); atomic(out / 'progress.json', report)
    report['completed_us'] = now_us(); report['checksum'] = digest(report)
    atomic(out / 'study.json', report)
    print(json.dumps({'completed': len(report['cases']), 'checksum': report['checksum']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', default='artifacts/strategy-transfer-20261102-v2')
    main(parser.parse_args().destination)
