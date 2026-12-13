"""Causal, bounded features from saved *sampled* books and trade receipts.

No cumulative delta, inferred order cancellations, or full-event OFI is claimed.
Both event time and receipt time must precede the feature cutoff.
"""
import gzip
import hashlib
import io
import json
import math
import sqlite3
import time
import zlib
from pathlib import Path

VERSION = 'sampled-flow-v1'
HOLD_US = 8_000_000
FEATURE_NAMES = ['book_imbalance1', 'book_imbalance5', 'book_imbalance10',
    'microprice_fraction', 'spread_bps', 'last_imbalance5', 'imbalance5_change',
    'mid_return_bps', 'log_depth10', 'book_coverage', 'book_age_seconds',
    'book_max_gap_seconds', 'log_book_samples', 'trade_size_imbalance',
    'trade_count_imbalance', 'log_trade_count', 'log_captured_volume',
    'unknown_side_fraction', 'duplicate_fraction', 'trade_delay_seconds',
    'trade_max_gap_seconds', 'volume_ratio', 'stream_gap_count', 'identity_unverified']


def checked_top(raw_body, instrument, event_us, received_us):
    if isinstance(raw_body, bytes):
        with gzip.GzipFile(fileobj=io.BytesIO(raw_body)) as source:
            text = source.read(2*1024*1024+1)
        if len(text)>2*1024*1024: raise ValueError('Depth expansion budget')
        body = json.loads(text)
    else: body = raw_body
    e = body['event']; p = e['payload']; r = body['raw']
    if (e['instrument']!=instrument or e['channel']!='book_full' or e.get('historical')
            or e['event_us']!=event_us or e['received_us']!=received_us
            or p['coverage']!='full_book_checked' or r.get('type')!='book_full' or r['sy']!=instrument.split(':')[1]
            or r['ts']!=event_us or r['seq']!=p['sequence'] or r['cs']!=p['checksum']):
        raise ValueError('Depth provenance mismatch')
    a = r['a'][:10]; b = r['b'][:10]
    spelling = lambda rows: ','.join(':'.join(pair) for pair in rows)
    if zlib.crc32((spelling(a)+'|'+spelling(b)).encode()) & 0xffffffff != r['cs']:
        raise ValueError('Depth checksum mismatch')
    values = {}
    for name, pairs in (('bids', b), ('asks', a)):
        if not pairs: raise ValueError('Empty depth')
        levels = [(float(price), float(size)) for price, size in pairs]
        if any(not math.isfinite(v) or v<=0 for level in levels for v in level): raise ValueError('Invalid depth value')
        prices = [v[0] for v in levels]
        if prices!=sorted(set(prices), reverse=name=='bids'): raise ValueError('Invalid depth order')
        if len(p[name])<len(levels) or any((v['price'], v['size'])!=pair for v, pair in zip(p[name], levels)):
            raise ValueError('Normalized depth differs from checked inputs')
        values[name] = levels
    bp, bs = values['bids'][0]; ap, ass = values['asks'][0]
    if bp>=ap: raise ValueError('Crossed depth')
    mid = (bp+ap)/2; spread = ap-bp
    imbalance = lambda n: ((sum(s for _, s in values['bids'][:n])-sum(s for _, s in values['asks'][:n]))
        /(sum(s for _, s in values['bids'][:n])+sum(s for _, s in values['asks'][:n])))
    return {'received_us': received_us, 'event_us': event_us, 'sequence': r['seq'], 'mid': mid,
        'values': [imbalance(1), imbalance(5), imbalance(10),
            ((ap*bs+bp*ass)/(bs+ass)-mid)/spread, spread/mid*10000,
            math.log1p(sum(s for side in values.values() for _, s in side))]}


def summarize(books, trades, gaps, start, cutoff, venue_volume, invalid_books=0, truncated=False):
    """Inputs are explicit observations; future receipts cannot alter a prefix."""
    if not start<cutoff or cutoff-start>300_000_000: raise ValueError('Invalid flow window')
    books = sorted([b for b in books if b['event_us']<cutoff and b['received_us']<=cutoff
        and b['event_us']>=start-HOLD_US-5_000_000], key=lambda b: b['received_us'])
    trades = sorted([t for t in trades if start<=t['event_us']<cutoff and t['received_us']<=cutoff],
        key=lambda t: (t['event_us'], t['received_us'], t['id']))
    gaps = [g for g in gaps if start<=g['received_us']<=cutoff]
    duration = cutoff-start; weighted = [0.]*6; covered = 0; used = []
    for i, b in enumerate(books):
        until = min(cutoff, b['event_us']+HOLD_US, b['received_us']+HOLD_US,
            books[i+1]['received_us'] if i+1<len(books) else cutoff)
        width = max(0, until-max(start, b['received_us']))
        if width:
            covered += width; used.append(b)
            for k, v in enumerate(b['values']): weighted[k] += width*v
    means = [v/covered if covered else 0. for v in weighted]
    first = used[0] if used else None; last = used[-1] if used else None
    times = [start]+[max(start, b['received_us']) for b in used]+[cutoff]
    max_gap = max((b-a for a, b in zip(times, times[1:])), default=duration)/1e6
    age = (cutoff-last['event_us'])/1e6 if last else duration/1e6
    resets = sum(b['sequence']<a['sequence'] for a, b in zip(used, used[1:]))
    buy = sum(t['size'] for t in trades if t['side']=='buy'); sell = sum(t['size'] for t in trades if t['side']=='sell')
    total = sum(t['size'] for t in trades); unknown = total-buy-sell
    n = len(trades); buy_n = sum(t['side']=='buy' for t in trades); sell_n = sum(t['side']=='sell' for t in trades)
    fingerprints = {(t['event_us'], t['price'], t['size'], t['side']) for t in trades}
    duplicates = (n-len(fingerprints))/n if n else 0.
    trade_times = [start]+sorted(max(start, t['received_us']) for t in trades)+[cutoff]
    trade_gap = max((b-a for a, b in zip(trade_times, trade_times[1:])), default=duration)/1e6
    lag = max((max(0, t['received_us']-t['event_us'])/1e6 for t in trades), default=0.)
    ratio = total/venue_volume if venue_volume and venue_volume>0 else 0.
    coverage = covered/duration
    values = means[:5]+[last['values'][1] if last else 0.,
        last['values'][1]-first['values'][1] if last else 0.,
        (last['mid']/first['mid']-1)*10000 if last else 0., means[5], coverage, min(300., max(0., age)),
        min(300., max_gap), math.log1p(len(used)), (buy-sell)/(buy+sell) if buy+sell else 0.,
        (buy_n-sell_n)/(buy_n+sell_n) if buy_n+sell_n else 0., math.log1p(n), math.log1p(total),
        unknown/total if total else 1., duplicates, min(300., lag), min(300., trade_gap), min(3., ratio),
        float(len(gaps)+resets), 1.]
    reasons = []
    if invalid_books: reasons.append('invalid_checked_book')
    if truncated: reasons.append('read_budget_exceeded')
    if coverage<.8 or age>8 or max_gap>20 or len(used)<6: reasons.append('insufficient_fresh_depth')
    if len(gaps) or resets: reasons.append('known_stream_interruption')
    if n<3 or not .8<=ratio<=1.1: reasons.append('captured_volume_not_reconciled')
    if total<=0 or unknown/total>.02 or duplicates>.01 or lag>5: reasons.append('ambiguous_trade_receipts')
    return {'schema': VERSION, 'values': values, 'eligible': not reasons, 'reasons': reasons,
        'cutoff_us': cutoff, 'start_us': start, 'book_samples': len(used), 'book_coverage': coverage,
        'invalid_books': invalid_books, 'trade_receipts': n, 'captured_volume': total,
        'venue_volume': venue_volume, 'volume_ratio': ratio, 'duplicate_fraction': duplicates,
        'known_gaps': len(gaps), 'identity_verified': False,
        'basis': 'CRC-checked sampled depth and unsequenced trade receipts known by cutoff; reconciliation is not proof of a complete tape.'}


def read_flow(path, start, cutoff, venue_volume, instrument='delta:PAXGUSD', budget_seconds=5):
    """Independent bounded WAL reader; never run on the capture event loop."""
    db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True, timeout=2)
    db.row_factory = sqlite3.Row; began = time.monotonic(); hasher = hashlib.sha256()
    db.set_progress_handler(lambda: time.monotonic()-began>budget_seconds, 1000)
    try:
        db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
        books = []; invalid = 0; truncated = False
        rows = db.execute('SELECT event_us,received_us,body FROM compressed_depth WHERE instrument=? AND event_us>=? AND event_us<? AND received_us<=? ORDER BY event_us LIMIT 130',
            (instrument, start-HOLD_US-5_000_000, cutoff, cutoff))
        for i, r in enumerate(rows):
            if i>=128: truncated = True; break
            if time.monotonic()-began>budget_seconds: raise TimeoutError('Flow read exceeded budget')
            hasher.update(r['body'])
            try: books.append(checked_top(r['body'], instrument, r['event_us'], r['received_us']))
            except (ValueError, KeyError, TypeError, OSError, EOFError, zlib.error): invalid += 1
        trades = []
        for table in ('chart_trade_receipts', 'chart_archived_trade_receipts'):
            rows = db.execute(f'SELECT id,event_us,received_us,price,size,side FROM {table} WHERE instrument=? AND event_us>=? AND event_us<? AND received_us<=? ORDER BY event_us LIMIT 10001',
                (instrument, start, cutoff, cutoff))
            for r in rows:
                if len(trades)>=10000: truncated = True; break
                t = dict(r)
                if (not all(math.isfinite(t[k]) and t[k]>0 for k in ('price','size')) or t['side'] not in ('buy','sell','unknown')):
                    truncated = True; continue
                trades.append(t); hasher.update(json.dumps(t, sort_keys=True).encode())
        # Migration/recovery maintains disjoint sources. Fail closed if that invariant breaks.
        if len({t['id'] for t in trades})!=len(trades): truncated = True
        gaps = [dict(r) for r in db.execute('SELECT received_us,reason FROM chart_flow_gaps WHERE instrument=? AND received_us>=? AND received_us<=? ORDER BY received_us LIMIT 100',
            (instrument, start, cutoff))]
        result = summarize(books, trades, gaps, start, cutoff, venue_volume, invalid, truncated)
        result.update(source_hash=hasher.hexdigest(), read_ms=(time.monotonic()-began)*1000)
        return result
    finally: db.close()
