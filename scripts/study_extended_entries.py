"""Bounded sequential entry-rule development on already exposed native history.

No network, live journal/settings writes, model promotion or order execution.
Current declared costs apply throughout; historical quotes/funding are unknown.
"""
import argparse
from collections import Counter
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import Candle, FRAMES, canonical, digest, now_us
from gold_observatory.replay import simulate_replay
from gold_observatory.entry_research import HIGHER, split_rows
from gold_observatory.entry_variants import POLICIES, PARAMETERS, policy_for
from gold_observatory.performance import metrics

VERSION = 'extended-entry-diagnostic-v1'
SOURCES = (
    'data/candle-downloads/history-cache.sqlite3',
    'data/forecast-native-distribution/e6f272b89ecb9549ce38/native/history-cache.sqlite3',
    'data/forecast-recent-intervals/history-cache.sqlite3',
)


def atomic(path, value):
    pending = path.with_suffix(path.suffix + '.tmp')
    pending.write_text(json.dumps(value, indent=2), encoding='utf-8')
    pending.replace(path)


def load_bars(sources, market, frame, cutoff, limit):
    # Bound each source before materializing Python objects. One cohort at a time.
    rows = {}
    for source in sources:
        path = ROOT / source
        if not path.is_file():
            continue
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=3)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA cache_size=-2048')
            query = db.execute('''SELECT start_s,open,high,low,close,volume,received_us
                FROM candles WHERE instrument=? AND frame=? AND start_s<=? AND received_us<=?
                ORDER BY start_s DESC LIMIT ?''',
                (market, frame, cutoff // 1_000_000 - FRAMES[frame], cutoff, limit))
            for row in query:
                old = rows.get(row[0])
                if old is None or (row[6], source) > (old[0][6], old[1]):
                    rows[row[0]] = (row, source)
    selected = sorted(rows)[-limit:]
    result, provenance = [], Counter()
    for stamp in selected:
        row, source = rows[stamp]
        candle = Candle(timeframe=frame, start_us=stamp * 1_000_000,
                        end_us=(stamp + FRAMES[frame]) * 1_000_000,
                        open=row[1], high=row[2], low=row[3], close=row[4], volume=row[5],
                        volume_unit='contracts', price_basis='venue_trades', complete=True)
        result.append(candle.model_dump() | {'download_received_us': row[6], 'source_cache': source})
        provenance[source] += 1
    return result, dict(provenance)


def freeze(directory, market, frame, bars, provenance):
    path = directory / (market.split(':')[1] + '-' + frame + '.jsonl.gz')
    hash_ = hashlib.sha256()
    with gzip.open(path, 'xb') as stream:
        for bar in bars:
            line = (canonical(bar) + '\n').encode('utf-8')
            hash_.update(line)
            stream.write(line)
    return {'path': path.name, 'bars': len(bars), 'sha256_json_lines': hash_.hexdigest(),
            'provenance_counts': provenance, 'first_us': bars[0]['start_us'] if bars else None,
            'last_us': bars[-1]['end_us'] if bars else None,
            'gaps': sum(a['end_us'] != b['start_us'] for a, b in zip(bars, bars[1:]))}


def read_frozen(directory, row):
    hash_ = hashlib.sha256()
    bars = []
    with gzip.open(directory / row['path'], 'rb') as stream:
        for line in stream:
            hash_.update(line)
            bars.append(json.loads(line))
    if hash_.hexdigest() != row['sha256_json_lines'] or len(bars) != row['bars']:
        raise ValueError('Frozen input changed')
    return bars


def run(market, frame, bars, higher, scenario):
    if len(bars) < 100:
        return {'instrument': market, 'timeframe': frame, 'bars': len(bars), 'status': 'insufficient_history'}
    settings = SimpleNamespace(instrument=market, timeframe=frame, before=bars[-1]['end_us'],
        limit=600, minimum_rr=1.5, thesis=None, costs=scenario['costs'], spread=scenario['spread'],
        slippage=scenario['slippage'], tick_size=scenario['tick'])
    first, second = bars[int(.6 * len(bars))]['start_us'], bars[int(.8 * len(bars))]['start_us']
    bounds = {'development': (bars[0]['start_us'], first, 0),
              'later_validation': (first, second, FRAMES[frame] * 1_000_000),
              'latest_diagnostic': (second, bars[-1]['end_us'] + 1, FRAMES[frame] * 1_000_000)}
    results = {}
    for policy in POLICIES:
        replay = simulate_replay(bars, settings, retain_details=False,
            admission_policy=None if policy == 'baseline' else policy_for(policy, bars, higher, settings))
        trades = replay['trades']
        stress = [{**r, 'net_r': ((r['exit'] - r['entry']) * (1 if r['side'] == 'long' else -1)
                  - 2 * settings.costs - 2 * settings.slippage) / (r['risk'] + 2 * settings.costs)}
                  for r in trades if r.get('net_r') is not None]
        families = {f: metrics([t for t in trades if t['family'] == f]) for f in sorted({t['family'] for t in trades})}
        result = {'summary': metrics(trades), 'families': families,
            'splits': {k: metrics(split_rows(trades, *b)) for k, b in bounds.items()},
            'double_cost_sensitivity': metrics(stress), 'diagnostics': replay['diagnostics'],
            'mean_cost_to_price_risk': sum(settings.costs / t['risk'] for t in trades) / len(trades) if trades else None,
            'trade_paths': trades}
        results[policy] = result
        print(json.dumps({'market': market, 'frame': frame, 'policy': policy,
                          'bars': len(bars), 'resolved': result['summary']['resolved'],
                          'mean_net_r': result['summary']['mean_net_r']}), flush=True)
    eligible = [p for p in POLICIES[1:] if results[p]['splits']['development']['resolved'] >= 30]
    selected = max(eligible, key=lambda p: results[p]['splits']['development']['mean_net_r']) if eligible else None
    reasons = ['Previously exposed history; no new independent holdout, historical news or verified broker fills',
               'No automatic strategy promotion; current costs are scenarios and exclude historical funding']
    if selected:
        for split in ('later_validation', 'latest_diagnostic'):
            row, baseline = results[selected]['splits'][split], results['baseline']['splits'][split]
            if row['resolved'] < 30: reasons.append(split + ': fewer than 30 resolved selected-policy trades')
            if row['mean_net_r'] is None or row['mean_net_r'] <= max(0, baseline['mean_net_r'] or 0):
                reasons.append(split + ': no positive improvement over baseline')
    else:
        reasons.append('No policy has 30 resolved development trades')
    return {'instrument': market, 'timeframe': frame, 'bars': len(bars), 'scenario': scenario,
            'split_boundaries': {'development_end_us': first, 'later_validation_end_us': second},
            'policies': results, 'selected_on_development': selected,
            'promotion_allowed': False, 'limitations': reasons}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', default='artifacts/extended-entries-20261102')
    parser.add_argument('--max-bars', type=int, default=75000)
    parser.add_argument('--minute-bars', type=int, default=25000)
    args = parser.parse_args()
    if not 100 <= args.minute_bars <= args.max_bars <= 100000:
        raise ValueError('Keep research within the declared memory budget')
    out = (ROOT / args.destination).resolve()
    if not out.is_relative_to(ROOT / 'artifacts') or out.exists():
        raise ValueError('Use a new artifacts directory; existing evidence is immutable')
    out.mkdir(parents=True)
    with gzip.open(ROOT / 'artifacts/entry-study-20261101/frozen-inputs.json.gz', 'rt', encoding='utf-8') as f:
        prior = json.load(f)
    if digest({k: v for k, v in prior.items() if k != 'checksum'}) != prior['checksum']:
        raise ValueError('Declared cost source checksum mismatch')
    codes = ['autonomous.py', 'features.py', 'replay.py', 'entry_variants.py', 'entry_research.py', 'models.py']
    spec = {'version': VERSION, 'registered_us': now_us(), 'cutoff_us': now_us() - 10_000_000,
            'sources': list(SOURCES), 'max_bars': args.max_bars, 'minute_bars': args.minute_bars,
            'policies': list(POLICIES), 'parameters': PARAMETERS, 'prior_cost_source': prior['checksum'],
            'scenarios': {m: prior['scenarios'][m] for m in ('delta:PAXGUSD', 'delta:BTCUSD')},
            'code_hashes': {n: digest((ROOT / 'gold_observatory' / n).read_text(encoding='utf-8')) for n in codes},
            'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'scope': 'Exploratory development on already inspected periods, not untouched validation',
            'execution_enabled': False, 'promotion_allowed': False}
    spec['checksum'] = digest(spec)
    atomic(out / 'specification.json', spec)
    inventory = {}
    for market in spec['scenarios']:
        inventory[market] = {}
        for frame in FRAMES:
            rows, provenance = load_bars(SOURCES, market, frame, spec['cutoff_us'], args.minute_bars if frame == '1m' else args.max_bars)
            inventory[market][frame] = freeze(out, market, frame, rows, provenance)
            del rows
    atomic(out / 'inputs.json', {'specification_checksum': spec['checksum'], 'inventory': inventory, 'checksum': digest(inventory)})
    report = {'version': VERSION, 'specification_checksum': spec['checksum'], 'inputs_checksum': digest(inventory),
              'cohorts': [], 'promotion_allowed': False, 'started_us': now_us()}
    started = time.monotonic()
    for market in spec['scenarios']:
        for frame in FRAMES:
            bars = read_frozen(out, inventory[market][frame])
            higher = read_frozen(out, inventory[market][HIGHER[frame]]) if HIGHER[frame] else []
            row = run(market, frame, bars, higher, spec['scenarios'][market])
            del bars, higher
            report['cohorts'].append(row)
            atomic(out / 'progress.json', report)
    report.update(completed_us=now_us(), elapsed_s=time.monotonic() - started)
    report['checksum'] = digest(report)
    atomic(out / 'study.json', report)
    print(json.dumps({'completed': len(report['cohorts']), 'report': str(out / 'study.json'), 'checksum': report['checksum']}), flush=True)


if __name__ == '__main__':
    main()
