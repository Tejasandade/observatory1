"""Bounded, label-free audit of the recorded Delta flow inputs.

This reads the existing journal without instantiating a collector or touching
forecast issues. Sampled sequence skips are not evidence of feed packet loss.
No future candle labels, model fitting, or promotion is part of this audit.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import time

from .microstructure import checked_top

SECOND = 1_000_000
MINUTE = 60 * SECOND
DAY = 1440 * MINUTE
VERSION = 'candlex-flow-capture-audit-v1'
LIMITS = {'books': 512, 'trades_per_table': 20_000, 'gaps': 100}


def utc(value):
    return datetime.fromtimestamp(value / SECOND, timezone.utc).isoformat()


def distribution(values):
    values = sorted(values)
    if not values:
        return {'n': 0, 'min': None, 'median': None, 'p95': None, 'max': None}
    def quantile(q):
        i = (len(values)-1)*q
        lo = int(i)
        return values[lo]+(values[min(lo+1, len(values)-1)]-values[lo])*(i-lo)
    return {'n': len(values), 'min': values[0], 'median': quantile(.5),
            'p95': quantile(.95), 'max': values[-1]}


def grid_windows(start, end, step=360*MINUTE, width=15*MINUTE):
    """Fixed calendar grid, including empty/offline periods; never cherry pick."""
    if start >= end or start % MINUTE or end % MINUTE or width <= 0 or step < width:
        raise ValueError('Invalid audit grid')
    return [(s, s+width) for s in range(start, end, step) if s+width <= end]


def summarize(books, trades, gaps, start, end, *, invalid_books=0,
              truncated=False, venue_volume=None):
    """Both timestamps are checked; this does not certify tape completeness."""
    if not start < end:
        raise ValueError('Invalid audit interval')
    books = sorted((b for b in books if start <= b['event_us'] < end
                    and start <= b['received_us'] < end),
                   key=lambda b: (b['received_us'], b['sequence']))
    trades = sorted((t for t in trades if start <= t['event_us'] < end
                     and start <= t['received_us'] < end),
                    key=lambda t: (t['received_us'], t['id']))
    gaps = [g for g in gaps if start <= g['received_us'] < end]
    pairs = list(zip(books, books[1:]))
    same_segment = [(a, b) for a, b in pairs
                    if b['sequence'] > a['sequence'] and b['event_us'] >= a['event_us']]
    jumps = [b['sequence']-a['sequence'] for a, b in same_segment]
    receipt_gaps = [(b['received_us']-a['received_us']) / SECOND for a, b in pairs]
    # At most 8 seconds of a stored state is counted. This is a sampled-state
    # availability estimate, not a claim that every market event was recorded.
    spans = []
    for b in books:
        lo = b['received_us']
        hi = min(end, b['event_us']+8*SECOND, lo+8*SECOND)
        if hi > lo:
            if spans and lo <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], hi)
            else:
                spans.append([lo, hi])
    coverage = sum(hi-lo for lo, hi in spans) / (end-start)
    bad_trades = sum(not all(isinstance(t.get(k), (int, float))
                            and math.isfinite(t[k]) and t[k] > 0
                            for k in ('price', 'size')) for t in trades)
    usable = [t for t in trades if all(isinstance(t.get(k), (int, float))
                                     and math.isfinite(t[k]) and t[k] > 0
                                     for k in ('price', 'size'))]
    fingerprints = Counter((t['event_us'], t['price'], t['size'], t['side']) for t in usable)
    repeated = sum(n-1 for n in fingerprints.values())
    volume = sum(t['size'] for t in usable)
    unknown = sum(t['size'] for t in usable if t['side'] not in ('buy', 'sell'))
    delays = [(t['received_us']-t['event_us']) / SECOND for t in usable]
    clocks = sum(t['received_us'] < t['event_us'] for t in usable)
    duplicate_ids = len(trades)-len({t['id'] for t in trades})
    reasons = []
    if truncated: reasons.append('read_budget_or_row_limit')
    if invalid_books: reasons.append('invalid_checked_depth')
    if coverage < .8: reasons.append('sparse_sampled_depth')
    if gaps: reasons.append('recorded_stream_interruptions')
    if repeated: reasons.append('identical_trade_fingerprint_ambiguity')
    if unknown or bad_trades: reasons.append('invalid_or_unknown_trade_side')
    if clocks or any(d > 5 for d in delays): reasons.append('trade_clock_or_latency')
    if duplicate_ids: reasons.append('overlapping_trade_id_sources')
    ratio = volume / venue_volume if venue_volume and venue_volume > 0 else None
    return {'start_us': start, 'end_us': end, 'start_utc': utc(start), 'end_utc': utc(end),
            'books': len(books), 'invalid_books': invalid_books,
            'sampled_depth_coverage': coverage,
            'book_receipt_gap_seconds': distribution(receipt_gaps),
            'book_delay_seconds': distribution([(b['received_us']-b['event_us']) / SECOND for b in books]),
            'published_sequence_steps_between_saved_states': sum(jumps),
            'saved_adjacent_transitions': len(same_segment),
            'published_updates_absent_between_saved_states': sum(j-1 for j in jumps),
            'book_sequence_reset_or_nonmonotonic_time': len(pairs)-len(same_segment),
            'trade_receipts': len(trades), 'trade_volume': volume,
            'identical_trade_fingerprint_excess': repeated,
            'fingerprint_ambiguity_fraction': repeated/len(usable) if usable else None,
            'duplicate_trade_ids': duplicate_ids, 'invalid_trades': bad_trades,
            'unknown_side_volume': unknown, 'trade_delay_seconds': distribution(delays),
            'trade_ahead_of_receipt': clocks, 'known_gap_markers': len(gaps),
            'venue_volume_final_revision': venue_volume, 'captured_to_venue_ratio': ratio,
            'truncated': truncated, 'quality_flags': reasons,
            'full_published_book_path_available': False,
            'trade_identity_verified': False}


def read_window(database, start, end, instrument='delta:PAXGUSD', *,
                budget_seconds=3, venue_volume=None):
    if end-start > 15*MINUTE:
        raise ValueError('Audit window exceeds 15 minute bound')
    began = time.monotonic()
    db = sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro', uri=True, timeout=1)
    db.row_factory = sqlite3.Row
    db.set_progress_handler(lambda: time.monotonic()-began > budget_seconds, 1000)
    digest = hashlib.sha256()
    books, trades, gaps = [], [], []
    invalid = 0
    truncated = False
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        for r in db.execute('SELECT event_us,received_us,body FROM compressed_depth '
                'WHERE instrument=? AND event_us>=? AND event_us<? AND received_us>=? '
                'AND received_us<? ORDER BY event_us LIMIT ?',
                (instrument, start, end, start, end, LIMITS['books']+1)):
            if len(books)+invalid >= LIMITS['books']:
                truncated = True
                break
            if time.monotonic()-began > budget_seconds:
                raise TimeoutError('Flow audit read budget')
            digest.update(r['body'])
            try:
                books.append(checked_top(r['body'], instrument, r['event_us'], r['received_us']))
            except (ValueError, KeyError, TypeError, OSError, EOFError):
                invalid += 1
        for table in ('chart_trade_receipts', 'chart_archived_trade_receipts'):
            for i, r in enumerate(db.execute('SELECT id,event_us,received_us,price,size,side '
                    f'FROM {table} WHERE instrument=? AND event_us>=? AND event_us<? '
                    'AND received_us>=? AND received_us<? ORDER BY event_us,id LIMIT ?',
                    (instrument, start, end, start, end, LIMITS['trades_per_table']+1))):
                if i >= LIMITS['trades_per_table']:
                    truncated = True
                    break
                item = dict(r)
                digest.update(json.dumps(item, sort_keys=True).encode())
                trades.append(item)
        for i, r in enumerate(db.execute('SELECT received_us,reason FROM chart_flow_gaps '
                'WHERE instrument=? AND received_us>=? AND received_us<? '
                'ORDER BY received_us,reason LIMIT ?', (instrument, start, end, LIMITS['gaps']+1))):
            if i >= LIMITS['gaps']:
                truncated = True
                break
            item = dict(r)
            digest.update(json.dumps(item, sort_keys=True).encode())
            gaps.append(item)
    except (sqlite3.OperationalError, TimeoutError):
        truncated = True
    finally:
        db.close()  # Release the live WAL snapshot after each short window.
    result = summarize(books, trades, gaps, start, end, invalid_books=invalid,
                       truncated=truncated, venue_volume=venue_volume)
    result.update(source_rows_sha256=digest.hexdigest(), read_ms=round((time.monotonic()-began)*1000, 3))
    return result


def venue_volume(caches, start, end, instrument):
    """Only total volume; reject overlapping/missing final-revision minutes."""
    values = {}
    for path in caches:
        db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True, timeout=1)
        try:
            db.execute('PRAGMA query_only=ON')
            for t, volume in db.execute('SELECT start_s,volume FROM candles '
                    "WHERE instrument=? AND frame='1m' AND start_s>=? AND start_s<? ORDER BY start_s",
                    (instrument, start//SECOND, end//SECOND)):
                if t in values:
                    raise ValueError('Overlapping final-volume caches')
                if volume is None or not math.isfinite(volume) or volume < 0:
                    return None
                values[t] = volume
        finally:
            db.close()
    expected = list(range(start//SECOND, end//SECOND, 60))
    return sum(values.values()) if sorted(values) == expected else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default='data/observatory.sqlite3')
    parser.add_argument('--cache', action='append', default=[])
    parser.add_argument('--start', required=True, help='Inclusive UTC ISO date/time')
    parser.add_argument('--end', required=True, help='Exclusive UTC ISO date/time')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    def parse(value):
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if stamp.utcoffset() is None:
            raise ValueError('Explicit UTC offset required')
        return int(stamp.timestamp()*SECOND)
    start, end = parse(args.start), parse(args.end)
    windows = grid_windows(start, end)
    if not windows or len(windows) > 64 or end > time.time_ns()//1000:
        raise ValueError('Audit needs 1-64 completed grid windows')
    output = Path(args.output)
    if output.exists():
        raise ValueError('Audit output already exists; preserve prior evidence')
    began = time.monotonic()
    rows = []
    for a, b in windows:
        if time.monotonic()-began > 45:
            raise TimeoutError('Whole audit budget exceeded; no incomplete success report')
        volume = venue_volume(args.cache, a, b, 'delta:PAXGUSD')
        rows.append(read_window(args.database, a, b, venue_volume=volume))
    total = lambda k: sum(r[k] for r in rows)
    steps = total('published_sequence_steps_between_saved_states')
    report = {'schema': VERSION, 'created_us': time.time_ns()//1000,
        'instrument': 'delta:PAXGUSD', 'selection': '15 minute windows every six hours, including empty periods',
        'start_us': start, 'end_us': end, 'window_count': len(rows),
        'minutes_examined': len(rows)*15, 'source_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'summary': {'windows_with_any_books': sum(bool(r['books']) for r in rows),
            'windows_with_80pct_sampled_depth': sum(r['sampled_depth_coverage'] >= .8 for r in rows),
            'truncated_windows': sum(r['truncated'] for r in rows),
            'mean_sampled_depth_coverage': sum(r['sampled_depth_coverage'] for r in rows)/len(rows),
            'saved_books': total('books'),
            'published_updates_absent_between_saved_states': total('published_updates_absent_between_saved_states'),
            'saved_transition_fraction_of_published_steps': total('saved_adjacent_transitions')/steps if steps else None,
            'trade_receipts': total('trade_receipts'),
            'identical_trade_fingerprint_excess': total('identical_trade_fingerprint_excess'),
            'known_gap_markers': total('known_gap_markers'),
            'quality_flag_windows': dict(Counter(k for r in rows for k in r['quality_flags']))},
        'inference': {'full_published_book_path_available': False, 'trade_identity_verified': False,
            'training_or_prediction_performed': False, 'forecast_accuracy_established': False},
        'limitations': ['Grid sample is not a census of all captured time.',
            'Sequence skips between archived states normally reflect intentional sampling, not proven transport loss.',
            'Duplicate fingerprints can be distinct genuine trades; observations are never silently deduplicated.',
            'Final-revision venue volume checks quantities only; it cannot certify identity or receipt-time availability.',
            'Each short window uses its own read-only snapshot; this is not a single whole-archive transaction.'],
        'rows': rows, 'elapsed_seconds': round(time.monotonic()-began, 3)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as target:
        json.dump(report, target, sort_keys=True, indent=2, allow_nan=False)
    print(json.dumps({k: v for k, v in report.items() if k not in ('rows', 'limitations')}))


if __name__ == '__main__':
    main()
