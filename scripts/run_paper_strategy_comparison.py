"""Run equal-capital Candlex paper accounts over a shared native candle window."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gold_observatory.strategy_lab import Expert, FAMILIES, SCENARIOS, contexts, simulate
from scripts.study_defensive_swing import checked, digest, sha, write
from scripts.study_extended_entries import read_frozen

INPUT = ROOT / 'artifacts/extended-entries-20261102'
COSTS = ROOT / 'artifacts/strategy-lab-20261102/specification.json'
MARKETS = ('delta:PAXGUSD', 'delta:BTCUSD')
FRAMES = ('15m', '4h')
CAPITAL = 5_000.
SLEEVE = CAPITAL / len(MARKETS)
RISK_FRACTION = .01


def sleeve(paths, market):
    equity = SLEEVE
    ledger = []
    for path in paths:
        if equity <= 0:
            break
        # Limit both the modeled stop exposure and the total entry notional.
        quantity = min(equity * RISK_FRACTION / path['denominator'], equity / path['entry'])
        known = path['net_r'] is not None
        pnl = quantity * path['denominator'] * path['conservative_r']
        equity += pnl
        ledger.append({**path, 'market': market, 'quantity': quantity,
                       'entry_notional_usd': quantity * path['entry'],
                       'pnl_usd': pnl, 'sleeve_equity_usd': equity, 'outcome_known': known})
    return ledger, equity


def account(paths_by_market):
    trades, markets = [], {}
    for market in MARKETS:
        records, equity = sleeve(paths_by_market[market], market)
        trades.extend(records)
        markets[market] = {'final_usd': equity, 'pnl_usd': equity - SLEEVE, 'trades': len(records)}

    # Group exits with the same timestamp to avoid ordering artifacts.
    changes = Counter()
    for trade in trades:
        changes[trade['exit_us']] += trade['pnl_usd']
    equity = peak = CAPITAL
    max_drawdown = 0.
    for _, change in sorted(changes.items()):
        equity += change
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, (peak - equity) / peak)
    known = [trade for trade in trades if trade['outcome_known']]
    summary = {'initial_usd': CAPITAL, 'final_usd': equity, 'pnl_usd': equity - CAPITAL,
               'return_pct': 100 * (equity / CAPITAL - 1),
               'realized_max_drawdown_pct': 100 * max_drawdown,
               'trades': len(trades), 'resolved': len(known), 'unknown': len(trades) - len(known),
               'resolved_wins': sum(t['pnl_usd'] > 0 for t in known),
               'resolved_pnl_usd': sum(t['pnl_usd'] for t in known),
               'outcomes': dict(Counter(t['outcome'] for t in trades)), 'markets': markets}
    return summary, sorted(trades, key=lambda t: (t['entry_us'], t['market']))


def utc(timestamp):
    return datetime.fromtimestamp(timestamp / 1_000_000, timezone.utc).isoformat()


def run(destination):
    manifest = json.loads((INPUT / 'inputs.json').read_text())
    inventory = manifest['inventory']
    if digest(inventory) != manifest['checksum']:
        raise ValueError('Candle inventory checksum changed')
    cost_spec = checked(COSTS)
    bars = {(market, frame): read_frozen(INPUT, inventory[market][frame])
            for market in MARKETS for frame in FRAMES}
    start = max(series[60]['start_us'] for series in bars.values())
    end = min(series[-1]['end_us'] for series in bars.values())
    if start >= end:
        raise ValueError('No shared trading window')
    spec = {'runner_sha256': sha(Path(__file__)), 'engine_sha256': sha(ROOT / 'gold_observatory/strategy_lab.py'),
            'candle_inventory_checksum': manifest['checksum'], 'cost_checksum': cost_spec['checksum'],
            'window_utc': [utc(start), utc(end)], 'markets': MARKETS, 'frames': FRAMES,
            'strategies': [Expert(f, 60, 12).id for f in FAMILIES],
            'initial_usd': CAPITAL, 'sleeve_usd': SLEEVE, 'risk_fraction_per_sleeve': RISK_FRACTION,
            'scenarios': SCENARIOS, 'unknown_trade_assumption_r': -1,
            'scope': 'Previously inspected native candles. Each strategy and timeframe gets a fresh independent account per scenario. Fractional exposure, notional capped at sleeve equity; no transfers. Drawdown uses realized equity only. Modeled costs, no broker fills.'}
    spec['checksum'] = digest(spec)
    destination.mkdir(parents=True, exist_ok=False)
    write(destination / 'protocol.json', spec)

    context = {key: contexts(series) for key, series in bars.items()}
    bounds = {key: (bisect_left([b['start_us'] for b in series], start),
                    bisect_right([b['end_us'] for b in series], end))
              for key, series in bars.items()}
    results = {}
    with gzip.open(destination / 'trades.jsonl.gz', 'xt', encoding='utf-8') as file:
        for frame in FRAMES:
            for name, scenario in SCENARIOS.items():
                rows = []
                for family in FAMILIES:
                    expert = Expert(family, 60, 12)
                    paths = {}
                    for market in MARKETS:
                        key = (market, frame)
                        paths[market], _ = simulate(bars[key], context[key], cost_spec['costs'][market],
                                                    scenario, lambda i, c: expert, *bounds[key])
                    summary, trades = account(paths)
                    rows.append({'strategy': expert.id, **summary})
                    for trade in trades:
                        file.write(json.dumps({'timeframe': frame, 'scenario': name, **trade}, allow_nan=False) + '\n')
                results[f'{frame}/{name}'] = sorted(rows, key=lambda row: -row['final_usd'])
    report = {'protocol_checksum': spec['checksum'], 'window_utc': spec['window_utc'],
              'cash_reference_usd': CAPITAL, 'results': results}
    report['checksum'] = digest(report)
    write(destination / 'report.json', report)
    for group, rows in results.items():
        print(group, [(r['strategy'], round(r['final_usd'], 2), r['trades'], r['unknown']) for r in rows])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
