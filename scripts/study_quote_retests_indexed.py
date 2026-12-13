"""Replay saved breakout watches on archived bid and ask snapshots."""
from bisect import bisect_left
from collections import Counter
from contextlib import closing
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.breakout_admission import FRAMES, HOLD, grid, portfolio, score
from scripts.study_defensive_swing import checked, digest, sha, stamp, write
from scripts.study_watch_conversion import SPLIT, END

START = stamp('2026-10-08T00:00:00Z')
DEST = ROOT / 'artifacts/quote-retest-study-20261103-indexed'
SECOND = 1_000_000


def replay(source, quotes, times, product, end, retest, stress):
    start = source['created_us']
    frame = source['timeframe']
    deadline = min(end, start + 6 * FRAMES[frame])
    stop, target = (source['plan'][k] for k in ('stop', 'target'))
    boundary = source['boundary']
    side = 1 if source['side'] == 'long' else -1
    tick = product['tick']
    multiplier = 2 if stress else 1
    slip = max(tick, product['slippage']) * multiplier
    previous = start
    last_event = start
    touched = False
    recovered = 0
    ready = None
    trade = None
    fee_rate = product['taker_rate'] * 1.18
    max_price = 0
    for i in range(bisect_left(times, start + 1), len(quotes)):
        received, event, bid, ask = quotes[i]
        if received >= end:
            break
        if trade is None and received >= deadline:
            return {'status': 'no_entry'}
        if received - previous > 15 * SECOND:
            if trade:
                return {**trade, 'status': 'unknown_path', 'exit_us': received}
            return {'status': 'missing_before_entry'}
        if not 0 < bid <= ask or event <= last_event:
            continue
        previous = received
        last_event = event
        if event <= start:
            continue
        exit_quote = bid if side > 0 else ask
        stop_hit = side * (exit_quote - stop) <= 0
        target_hit = side * (exit_quote - target) >= 0
        if trade is None:
            if stop_hit or target_hit:
                return {'status': 'level_observed_before_entry'}
            if retest:
                distance = side * (exit_quote - boundary)
                if distance <= 0:
                    touched = True
                    recovered = 0
                    ready = None
                elif touched and distance >= tick:
                    recovered += 1
                    if recovered >= 2 and ready is None:
                        ready = received
                else:
                    recovered = 0
                    ready = None
            elif ready is None:
                ready = received
            if ready is None or received - ready < (5 if stress else 1) * SECOND:
                continue
            fill = grid((ask if side > 0 else bid) + side * slip, tick, side > 0)
            risk = side * (fill - stop)
            reward = side * (target - fill)
            reserve = max(product['declared_cost'], fee_rate * (fill + max(stop, target))) * multiplier
            if risk < 3 * tick or ask - bid > .1 * risk or reward - reserve < 1.5 * (risk + reserve):
                continue
            hold_end = received + HOLD[frame] * FRAMES[frame]
            if hold_end >= end:
                return {'status': 'outside_fixed_window'}
            trade = {'entry_us': received, 'entry': fill, 'risk': risk, 'fee_reserve': reserve,
                     'hold_end': hold_end, 'market': source['instrument'], 'frame': frame,
                     'source_id': source['id'], 'side': side, 'stop': stop, 'target': target}
            max_price = ask
            continue
        max_price = max(max_price, ask)
        if stop_hit or target_hit or received >= trade['hold_end']:
            status = 'stop' if stop_hit else 'target' if target_hit else 'time_exit'
            exit_price = grid(exit_quote - side * slip, tick, side < 0)
            fee = max(product['declared_cost'], fee_rate * (trade['entry'] + exit_price)) * multiplier
            carry = max_price * .1095 * multiplier * (received - trade['entry_us']) / (365 * 86400 * SECOND)
            return {**trade, 'status': status, 'exit_us': received, 'exit': exit_price, 'fees': fee,
                    'carry': carry, 'net_r': (side * (exit_price - trade['entry']) - fee - carry) /
                    (trade['risk'] + trade['fee_reserve'])}
    if trade:
        return {**trade, 'status': 'unknown_path', 'exit_us': end}
    return {'status': 'archive_ended'}


def main():
    DEST.mkdir(exist_ok=True)
    parent = checked(ROOT / 'artifacts/breakout-admission-20261102-v1_1/protocol.json')
    spec = {'runner_sha256': sha(Path(__file__)), 'cost_protocol': parent['checksum'],
            'periods_utc_us': [START, SPLIT, END], 'execution_enabled': False,
            'rule': 'All saved Delta 5m, 15m and 1h breakout watches. First eligible quote versus observed boundary touch and two subsequent favorable snapshots. Same stop and target. One position per market. Actual archived spread, modeled slippage, fees and adverse carry.',
            'scope': 'Previously inspected dates, sampled quotes with gaps. Report first observed stop or target and classify gaps beyond fifteen seconds as unknown. Intraframe ordering and broker fills remain unverified.'}
    spec['checksum'] = digest(spec)
    write(DEST / 'protocol.json', spec)
    groups = {}
    coverage = {}
    uri = (ROOT / 'data/observatory.sqlite3').as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA cache_size=-4096')
        db.execute('BEGIN')
        seen = set()
        watches = []
        for identifier, raw in db.execute('SELECT id,body FROM autonomous_updates ORDER BY seq'):
            if identifier in seen:
                continue
            seen.add(identifier)
            source = json.loads(raw)
            if (source['family'] == 'break_retest' and source['timeframe'] in FRAMES
                    and source['instrument'] in parent['products'] and START <= source['created_us'] < END):
                watches.append(source)
        for market, product in parent['products'].items():
            # Load only timestamps from the covering index. Decode a book only
            # when a watch reaches it, sharing those reads across replay variants.
            meta = sorted((received, event) for event, received in db.execute(
                'SELECT event_us,received_us FROM compressed_depth WHERE instrument=? '
                'AND event_us>=? AND event_us<? AND received_us-event_us BETWEEN 0 AND ?',
                (market, START, END, 5 * SECOND)))

            class Books:
                def __len__(self):
                    return len(meta)

                @lru_cache(maxsize=32768)
                def __getitem__(self, i):
                    received, event = meta[i]
                    blob, = db.execute(
                        'SELECT body FROM compressed_depth WHERE instrument=? AND event_us=? AND received_us=? ORDER BY seq LIMIT 1',
                        (market, event, received)).fetchone()
                    payload = json.loads(gzip.decompress(blob))['event']['payload']
                    bid, ask = payload['bids'][0]['price'], payload['asks'][0]['price']
                    return received, event, bid, ask

            quotes = Books()
            times = [q[0] for q in meta]
            coverage[market] = {'timestamp_eligible_snapshots': len(times),
                                'timestamp_gaps_over_15s': sum(b-a>15*SECOND for a,b in zip(times,times[1:]))}
            print(json.dumps({market: coverage[market]}), flush=True)
            for source in watches:
                if source['instrument'] != market:
                    continue
                period, end = ('first', SPLIT) if source['created_us'] < SPLIT else ('later', END)
                for retest in (False, True):
                    for stress in (False, True):
                        key = (period, 'retest' if retest else 'first_quote', 'stress' if stress else 'base')
                        groups.setdefault(key, []).append(replay(source, quotes, times, product, end, retest, stress))
            quotes.__getitem__.cache_clear()
    results = {}
    for key, rows in groups.items():
        lo, hi = (START, SPLIT) if key[0] == 'first' else (SPLIT, END)
        admitted, overlaps = portfolio([r for r in rows if 'entry_us' in r])
        results['_'.join(key)] = {'score': score(admitted, lo, hi), 'watch_outcomes': Counter(r['status'] for r in rows),
                                  'admitted_outcomes': Counter(r['status'] for r in admitted), 'overlap_skips': overlaps, 'trades': admitted}
    report = {'protocol_checksum': spec['checksum'], 'watches': len(watches), 'coverage': coverage,
              'results': results, 'execution_enabled': False}
    report['checksum'] = digest(report)
    write(DEST / 'report.json', report)
    print(json.dumps({'watches': len(watches), 'results': {k: [v['admitted_outcomes'], v['score']['sum_net_r']] for k, v in results.items()}}))


if __name__ == '__main__':
    main()
