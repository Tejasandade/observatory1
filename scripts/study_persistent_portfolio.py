"""Predeclared persistent-position economics study, isolated from production."""
import argparse
from contextlib import closing
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import canonical, digest, iso_us, now_us
from gold_observatory.microstructure import checked_top
from gold_observatory.persistent_portfolio import MARKETS, POLICIES, SCENARIOS, SETTINGS, VERSION, simulate, score

INPUTS = ROOT / 'artifacts/trade-quality-inputs-20261102'
DEST = ROOT / 'artifacts/persistent-portfolio-20261102'
START = '2026-07-01T00:00:00Z'
END = '2026-11-01T00:00:00Z'


def checked(path):
    obj = json.loads(path.read_text())
    if digest({k: v for k, v in obj.items() if k != 'checksum'}) != obj['checksum']:
        raise ValueError('Input manifest checksum mismatch')
    return obj


def rows(path, meta):
    h = hashlib.sha256(); result = []
    with gzip.open(path / meta['file'], 'rb') as f:
        for raw in f: h.update(raw); result.append(json.loads(raw))
    if h.hexdigest() != meta['sha256_json_lines'] or len(result) != meta['rows']:
        raise ValueError('Frozen hourly input changed')
    return result


def percentile(values, fraction):
    values = sorted(values)
    return values[max(0, math.ceil(fraction * len(values)) - 1)] if values else None


def market_walk(levels, notional_usd, mid, contract_value):
    needed = math.ceil(notional_usd / mid / contract_value)
    remaining = needed; value = 0.
    for price, size in levels:
        take = min(remaining, size); value += take * price; remaining -= take
        if remaining <= 1e-9: return value / needed
    return None


def execution_audit(directory, products):
    sample = []; diagnostics = {m: {'invalid': 0, 'insufficient_verified_top10': 0} for m in MARKETS}
    database = ROOT / 'data/observatory.sqlite3'
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True, timeout=3)) as db:
        db.execute('PRAGMA query_only=ON'); db.execute('PRAGMA cache_size=-2048')
        for seq, instrument, event, receipt, raw in db.execute('SELECT seq,instrument,event_us,received_us,body FROM compressed_depth ORDER BY seq DESC LIMIT 400'):
            if instrument not in MARKETS: continue
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream: decoded = stream.read(2 * 1024 ** 2 + 1)
                if len(decoded) > 2 * 1024 ** 2: raise ValueError('Book expansion limit')
                body = json.loads(decoded)
                book = checked_top(body, instrument, event, receipt)
                bids = [(float(p), float(s)) for p, s in body['raw']['b'][:10]]
                asks = [(float(p), float(s)) for p, s in body['raw']['a'][:10]]
            except (ValueError, KeyError, OSError, TypeError):
                diagnostics[instrument]['invalid'] += 1; continue
            mid = book['mid']; product = products[instrument]
            buy = market_walk(asks, 10000., mid, product['contract_value'])
            sell = market_walk(bids, 10000., mid, product['contract_value'])
            if buy is None or sell is None:
                diagnostics[instrument]['insufficient_verified_top10'] += 1; continue
            sample.append({'seq': seq, 'instrument': instrument, 'event_us': event, 'received_us': receipt,
                'source_sha256': hashlib.sha256(raw).hexdigest(), 'bids': bids, 'asks': asks,
                'mid': mid, 'spread': asks[0][0] - bids[0][0],
                'extra_buy_impact': max(0., buy - asks[0][0]),
                'extra_sell_impact': max(0., bids[0][0] - sell),
                'walk_notional_usd': 10000.})
        if db.total_changes: raise ValueError('Execution audit must be read-only')
    result = {'sample': sample, 'diagnostics': diagnostics, 'market': {},
              'scope': 'Current observed sampled CRC-checked top-ten depth only, not historical liquidity or a fill guarantee'}
    for market in MARKETS:
        selected = [r for r in sample if r['instrument'] == market]
        if len(selected) < 20: raise ValueError('Insufficient checked book observations for execution audit')
        result['market'][market] = {'observations': len(selected),
            'first_event_us': min(r['event_us'] for r in selected), 'last_event_us': max(r['event_us'] for r in selected),
            'latest_observation_age_seconds': max(0., (now_us() - max(r['received_us'] for r in selected)) / 1_000_000),
            'spread_median': percentile([r['spread'] for r in selected], .5),
            'spread_p95': percentile([r['spread'] for r in selected], .95),
            'additional_top10_impact_p95': percentile([max(r['extra_buy_impact'], r['extra_sell_impact']) for r in selected], .95)}
    result['checksum'] = digest(result)
    with (directory / 'execution-audit.json').open('x', encoding='utf-8') as f: json.dump(result, f, indent=2)
    return result


def run(directory):
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT / 'artifacts') or directory.exists():
        raise ValueError('Use a new research directory; never overwrite completed evidence')
    directory.mkdir(parents=True)
    manifest = checked(INPUTS / 'manifest.json'); products = {}; market_data = {}; funding = {}
    for market in MARKETS:
        symbol = market.split(':')[1]
        with gzip.open(INPUTS / (symbol + '-product.json.gz'), 'rt') as f: product = json.load(f)['response']['result']
        if product['symbol'] != symbol: raise ValueError('Product identity differs')
        products[market] = {'contract_value': float(product['contract_value']), 'tick': float(product['tick_size']),
                            'taker_rate': float(product['taker_commission_rate']),
                            'interval_hours': product['product_specs']['rate_exchange_interval'] / 3600,
                            'metadata_scope': 'Current frozen product settings, not a historical schedule'}
        market_data[market] = rows(INPUTS, manifest['markets'][market]['native']['1h'])
        funding[market] = rows(INPUTS, manifest['markets'][market]['references']['funding'])
    audit = execution_audit(directory, products)
    for market in MARKETS:
        products[market]['spread'] = audit['market'][market]['spread_p95']
        products[market]['slippage'] = max(products[market]['tick'], audit['market'][market]['additional_top10_impact_p95'])
    spec = {'version': VERSION, 'registered_us': now_us(), 'input_manifest_checksum': manifest['checksum'],
        'input_directory': str(INPUTS), 'start': START, 'end': END, 'settings': SETTINGS,
        'policies': POLICIES, 'primary': 'trend_daily', 'scenarios': SCENARIOS, 'products': products,
        'execution_audit_checksum': audit['checksum'],
        'code_sha256': {name: hashlib.sha256((ROOT / 'gold_observatory' / name).read_bytes()).hexdigest()
                       for name in ('persistent_portfolio.py', 'models.py')},
        'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'hypothesis': 'Persistent multi-speed exposure and volatility/correlation sizing can retain movement while lowering turnover, rather than repeatedly paying round-trip costs on small stops.',
        'funding': 'No funding credits. Candle-rate debit and adverse annual reserve are unverified sensitivities; current 4h/8h metadata is not historical interval evidence.',
        'carry_feasibility': {'tradable_spot_hedge_verified': False, 'historical_settled_cashflows_verified': False,
                              'hedged_carry_backtest_allowed': False, 'reason': 'Index is not an executable spot hedge and rate candles are not account payment receipts'},
        'scope': 'Exploratory previously inspected final-revision prices. No new untouched holdout or broker fills. Hourly close risk circuit; no invented intrabar stop.',
        'execution_enabled': False, 'promotion_allowed': False}
    spec['checksum'] = digest(spec)
    with (directory / 'protocol.json').open('x', encoding='utf-8') as f: json.dump(spec, f, indent=2)
    started = time.monotonic(); report = {'protocol_checksum': spec['checksum'], 'results': {},
        'execution_enabled': False, 'reliability_established': False, 'promotion_allowed': False}
    for policy in POLICIES:
        report['results'][policy] = {}
        for name, scenario in SCENARIOS.items():
            result = simulate(market_data, funding, products, policy, scenario, iso_us(START), iso_us(END))
            filename = policy + '-' + name + '.json.gz'
            with gzip.open(directory / filename, 'xt', encoding='utf-8') as f: f.write(canonical(result))
            report['results'][policy][name] = {'score': score(result, 28), 'file': filename, 'path_checksum': digest(result)}
            print(canonical({'policy': policy, 'scenario': name, 'net_return': report['results'][policy][name]['score']['net_return'],
                             'orders': len(result['orders']), 'elapsed_s': time.monotonic() - started}), flush=True)
    for policy in POLICIES:
        base = report['results'][policy]['rate_debit']['score']; reasons = []
        if base['gaps']: reasons.append('Unknown hourly price gaps')
        if base['net_return'] <= 0: reasons.append('Modeled after-cost return is not positive')
        if (base['approximate_adjusted_lower_daily_mean'] or 0) <= 0: reasons.append('Adjusted clustered daily lower bound is not positive')
        if base['max_intrahour_bound_drawdown'] > .10: reasons.append('Conservative intrahour drawdown bound exceeds 10%')
        if sum(v > 0 for v in base['monthly_returns'].values()) < 3: reasons.append('Fewer than three positive months')
        if any(report['results'][policy][s]['score']['net_return'] <= 0 for s in ('double_cost_delay', 'adverse_carry')):
            reasons.append('Execution/funding sensitivity is not positive')
        reasons.append('Only two assets/four test months; independent replication and historical funding/fill verification still required')
        report['results'][policy]['review'] = {'reliability_established': False, 'promotion_allowed': False, 'reasons': reasons}
    report['elapsed_s'] = time.monotonic() - started; report['completed_us'] = now_us(); report['checksum'] = digest(report)
    with (directory / 'report.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    print(canonical({'completed': True, 'checksum': report['checksum']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, default=DEST)
    run(parser.parse_args().destination)
