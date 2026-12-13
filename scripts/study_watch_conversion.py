"""Replay earlier entry on every archived Delta watch in the supported frames."""
from bisect import bisect_left
from collections import Counter
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.breakout_admission import FRAMES, SCENARIOS, grid, path, portfolio, score
from scripts.study_defensive_swing import checked, digest, sha, stamp, write

DEST = ROOT / 'artifacts/watch-conversion-study-20261103-v2'
START = stamp('2026-10-05T00:00:00Z')
SPLIT = stamp('2026-10-19T00:00:00Z')
END = stamp('2026-11-03T00:00:00Z')


def main():
    DEST.mkdir(exist_ok=True)
    parent = checked(ROOT / 'artifacts/breakout-admission-20261102-v1_1/protocol.json')
    spec = {'source_sha256': sha(Path(__file__)), 'parent_protocol': parent['checksum'],
            'rule': 'All saved Delta 5m, 15m and 1h initial watch plans. Enter after one full native interval beyond the first eligible boundary after watch creation, two in stress. Frozen stop and target, minimum modeled 1.5 net R:R, original costs, adverse stops and one position per market. No selection based on eventual target touch.',
            'periods': [START, SPLIT, END], 'execution_enabled': False}
    spec['checksum'] = digest(spec)
    write(DEST / 'protocol.json', spec)
    uri = (ROOT / 'data/observatory.sqlite3').as_uri() + '?mode=ro'
    with sqlite3.connect(uri, uri=True, timeout=3) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA cache_size=-4096')
        db.execute('BEGIN')
        first = {}
        for identifier, raw in db.execute('SELECT id,body FROM autonomous_updates ORDER BY seq'):
            if identifier not in first:
                first[identifier] = json.loads(raw)
        cohorts = {}
        for source in first.values():
            market, frame, created = (source[k] for k in ('instrument', 'timeframe', 'created_us'))
            if market in parent['products'] and frame in FRAMES and START <= created < END:
                cohorts.setdefault((market, frame), []).append(source)
        periods = {'first': (START, SPLIT), 'later': (SPLIT, END)}
        candidates = {(period, scene): [] for period in periods for scene in SCENARIOS}
        counts = {key: Counter() for key in candidates}
        for (market, frame), sources in cohorts.items():
            product = parent['products'][market]
            indexed = {}
            for raw, in db.execute("""SELECT body FROM events INDEXED BY candle_history
                WHERE instrument=? AND kind='candle' AND json_extract(body,'$.payload.timeframe')=?
                AND event_us BETWEEN ? AND ? ORDER BY event_us,seq""", (market, frame, START, END)):
                bar = json.loads(raw)['payload']
                if bar['complete'] and bar['end_us'] - bar['start_us'] == FRAMES[frame]:
                    indexed[bar['start_us']] = bar
            times = sorted(indexed)
            bars = [indexed[t] for t in times]
            for source in sources:
                created = source['created_us']
                period = 'first' if created < SPLIT else 'later'
                lo, hi = periods[period]
                duration = FRAMES[frame]
                boundary = ((created + duration - 1) // duration) * duration
                index = bisect_left(times, boundary)
                levels = source['plan']
                side = 1 if source['side'] == 'long' else -1
                proposal = {'index': index, 'frame': frame, 'origin_us': created,
                            'side': side, 'stop': levels['stop'], 'target': levels['target']}
                for scene, scenario in SCENARIOS.items():
                    key = (period, scene)
                    # The reused simulator consumes its initial bar and lag bars before entry.
                    parameters = {**scenario, 'lag_bars': scenario['lag_bars'] - 1}
                    entry_index = index + scenario['lag_bars']
                    if entry_index >= len(bars) or any(
                        times[j] != boundary + (j - index) * duration
                        for j in range(index, entry_index + 1)
                    ):
                        counts[key]['missing_entry_bars'] += 1
                        continue
                    entry = grid(bars[entry_index]['open'] + side * (product['spread']/2 + product['tick']), product['tick'], side > 0)
                    risk = side * (entry - levels['stop'])
                    cost = max(product['declared_cost'], product['taker_rate'] * 1.18 * (entry + max(levels['stop'], levels['target']))) * scenario['cost_multiplier']
                    reward = side * (levels['target'] - entry)
                    if risk <= 0 or reward - cost < 1.5 * (risk + cost):
                        counts[key]['net_reward_risk_blocked'] += 1
                        continue
                    first_bar = bars[index]
                    exit_side_low = first_bar['low'] - product['spread'] / 2
                    exit_side_high = first_bar['high'] + product['spread'] / 2
                    invalidated = (exit_side_low <= levels['stop'] if side > 0
                                   else exit_side_high >= levels['stop'])
                    if invalidated:
                        counts[key]['invalidated_before_entry'] += 1
                        continue
                    trade = path(bars, proposal, product, parameters, lo, hi)
                    counts[key][trade['status']] += 1
                    if trade.get('entry_us') is not None:
                        candidates[key].append({**trade, 'market': market, 'source_id': source['id']})
    results = {}
    for (period, scene), rows in candidates.items():
        admitted, skipped = portfolio(rows)
        lo, hi = periods[period]
        results[period + '_' + scene] = {'score': score(admitted, lo, hi),
             'admitted_outcomes': dict(Counter(r['status'] for r in admitted)),
             'overlap_skips': skipped, 'all_candidate_outcomes': dict(counts[(period, scene)]),
             'trades': admitted}
    report = {'protocol_checksum': spec['checksum'], 'source_setups': sum(map(len, cohorts.values())),
              'results': results, 'execution_enabled': False,
              'scope': 'Previously inspected historical candles. Modeled fills and original watch geometry. Between creation and first complete candle the quote path is unobserved.'}
    report['checksum'] = digest(report)
    write(DEST / 'report.json', report)
    print(json.dumps({'source_setups': report['source_setups'], 'results': {
        k: {**v['admitted_outcomes'], 'net_r': v['score']['sum_net_r'],
            'lower': v['score']['daily_sum_net_r_lower_97_5']} for k, v in results.items()}}))


if __name__ == '__main__':
    main()
