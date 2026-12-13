"""Compare an early recovery trigger with immediate entry on saved Delta watches."""
from bisect import bisect_left
from collections import Counter
from contextlib import closing
import json
import sqlite3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.breakout_admission import FRAMES, HOLD, grid, portfolio, score
from scripts.study_defensive_swing import checked, digest, sha, write
from scripts.study_watch_conversion import START, SPLIT, END

MINUTE = 60_000_000
DEST = ROOT / 'artifacts/watch-recovery-study-20261103'


def simulate(source, indexed, product, end, route, stress):
    created = source['created_us']
    duration = FRAMES[source['timeframe']]
    first = ((created + MINUTE - 1) // MINUTE) * MINUTE
    deadline = min(created + 6 * duration, end)
    stop, target = (source['plan'][k] for k in ('stop', 'target'))
    direction = 1 if source['side'] == 'long' else -1
    half, tick = product['spread'] / 2, product['tick']
    multiplier = 2 if stress else 1
    friction = multiplier * (half + product['slippage'])
    previous = None
    pending = None
    entry = None
    max_price = 0

    for stamp in range(first, end, MINUTE):
        if entry is None and stamp >= deadline:
            return {'status': 'no_entry'}
        bar = indexed.get(stamp)
        if bar is None:
            if entry is None:
                return {'status': 'missing_before_entry'}
            return {**entry, 'status': 'unknown_path', 'exit_us': stamp + MINUTE}
        adverse = bar['low'] - half if direction > 0 else bar['high'] + half
        favorable = bar['high'] - half if direction > 0 else bar['low'] + half
        stop_hit = direction * (adverse - stop) <= 0
        target_hit = direction * (favorable - target) >= 0
        if entry is None:
            if stamp == pending:
                fill = grid(bar['open'] + direction * friction, tick, direction > 0)
                risk = direction * (fill - stop)
                fee = max(product['declared_cost'], product['taker_rate'] * 1.18 * (fill + max(stop, target))) * multiplier
                reward = direction * (target - fill)
                if risk >= 3 * tick and 2 * half <= .1 * risk and reward - fee >= 1.5 * (risk + fee):
                    hold_end = stamp + HOLD[source['timeframe']] * duration
                    if hold_end > end:
                        return {'status': 'outside_fixed_window'}
                    entry = {'entry_us': stamp, 'entry': fill, 'stop': stop, 'target': target,
                             'risk': risk, 'fee_reserve': fee, 'hold_end': hold_end,
                             'market': source['instrument'], 'frame': source['timeframe'],
                             'source_id': source['id']}
                pending = None
            if entry is None:
                if stop_hit or target_hit:
                    return {'status': 'levels_consumed_before_entry'}
                if route == 'immediate' and stamp == first:
                    pending = stamp + (3 if stress else 2) * MINUTE
                elif route == 'recovery' and previous is not None and pending is None:
                    extreme = previous['high'] if direction > 0 else previous['low']
                    counter_move = direction * (previous['close'] - previous['open']) < 0
                    recovery = direction * (bar['close'] - extreme) > 0
                    boundary = source.get('boundary')
                    holds_break = (source['family'] != 'break_retest' or
                                   boundary is not None and direction * (bar['close'] - boundary) > 0)
                    if counter_move and recovery and holds_break:
                        pending = stamp + (3 if stress else 2) * MINUTE
                previous = bar
                continue
        max_price = max(max_price, bar['high'])
        if stop_hit:
            opening = bar['open'] - direction * half
            raw = adverse if stress else (min(stop, opening) if direction > 0 else max(stop, opening))
            status = 'stop'
        elif target_hit:
            raw, status = target, 'target'
        elif stamp + MINUTE >= entry['hold_end']:
            raw, status = bar['close'] - direction * half, 'time_exit'
        else:
            continue
        exit_price = grid(raw - direction * multiplier * product['slippage'], tick, direction < 0)
        fees = max(product['declared_cost'], product['taker_rate'] * 1.18 * (entry['entry'] + exit_price)) * multiplier
        carry = max_price * .1095 * multiplier * (stamp + MINUTE - entry['entry_us']) / (365 * 1440 * MINUTE)
        net = direction * (exit_price - entry['entry']) - fees - carry
        return {**entry, 'status': status, 'exit_us': stamp + MINUTE, 'exit': exit_price,
                'net_r': net / (entry['risk'] + entry['fee_reserve']), 'fees': fees, 'carry': carry,
                'dual_barrier_stop_first': stop_hit and target_hit}
    return {'status': 'outside_fixed_window'}


def main():
    DEST.mkdir(exist_ok=True)
    parent = checked(ROOT / 'artifacts/breakout-admission-20261102-v1_1/protocol.json')
    plan = {'source_sha256': sha(Path(__file__)), 'cost_source': parent['checksum'],
            'periods': [START, SPLIT, END], 'minimum_net_rr': 1.5,
            'routes': ['immediate', 'recovery'],
            'rule': 'Recovery uses a counter-direction minute followed by a close through its extreme. Breakouts must also hold the broken boundary. Enter after a complete extra minute, two under stress. No changes to the original stop or target.',
            'scope': 'All available Delta 5m/15m/1h saved watch plans. Previously inspected candle history. Modeled quotes. Ignore partial creation minute. Any missing bar before entry blocks the route.',
            'execution_enabled': False}
    plan['checksum'] = digest(plan)
    write(DEST / 'protocol.json', plan)
    uri = (ROOT / 'data/observatory.sqlite3').as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA cache_size=-4096')
        db.execute('BEGIN')
        sources = {}
        for identifier, raw in db.execute('SELECT id,body FROM autonomous_updates ORDER BY seq'):
            if identifier not in sources:
                sources[identifier] = json.loads(raw)
        outcomes = {}
        for market, product in parent['products'].items():
            indexed = {}
            for raw, in db.execute("""SELECT body FROM events INDEXED BY candle_history
                WHERE instrument=? AND kind='candle' AND json_extract(body,'$.payload.timeframe')='1m'
                AND event_us BETWEEN ? AND ? ORDER BY event_us,seq""", (market, START, END)):
                bar = json.loads(raw)['payload']
                if bar['complete'] and bar['end_us'] - bar['start_us'] == MINUTE:
                    indexed[bar['start_us']] = bar
            for source in sources.values():
                created = source['created_us']
                if source['instrument'] != market or source['timeframe'] not in FRAMES or not START <= created < END:
                    continue
                period, end = ('first', SPLIT) if created < SPLIT else ('later', END)
                for route in plan['routes']:
                    for stress in (False, True):
                        key = (period, route, 'stress' if stress else 'base')
                        result = simulate(source, indexed, product, end, route, stress)
                        outcomes.setdefault(key, []).append({'source_id': source['id'], **result})
    results = {}
    for key, rows in outcomes.items():
        lo, hi = (START, SPLIT) if key[0] == 'first' else (SPLIT, END)
        admitted, overlaps = portfolio([row for row in rows if 'entry_us' in row])
        results['_'.join(key)] = {'watch_count': len(rows), 'score': score(admitted, lo, hi),
                                  'outcomes': Counter(row['status'] for row in admitted),
                                  'candidate_outcomes': Counter(row['status'] for row in rows),
                                  'overlaps': overlaps, 'trades': admitted}
    report = {'protocol_checksum': plan['checksum'], 'results': results, 'execution_enabled': False}
    report['checksum'] = digest(report)
    write(DEST / 'report.json', report)
    print(json.dumps({name: {'watches': row['watch_count'], 'outcomes': row['outcomes'],
                           'net_r': row['score']['sum_net_r'], 'lower': row['score']['daily_sum_net_r_lower_97_5']}
                      for name, row in results.items()}))


if __name__ == '__main__':
    main()
