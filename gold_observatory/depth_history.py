"""Read recorded displayed depth for charts, without inventing missing books.

One actual snapshot per time bucket bounds transfer/render cost. A sampled book
is never held for longer than five seconds. This is not a full-book replay.
"""
import json
import gzip
import math
import sqlite3
from pathlib import Path

from .models import Book


def depth_history(database, instrument, start, end, limit=1200, price_min=0, price_max=0):
    step = max(1_000_000, math.ceil((end-start)/limit/1_000_000)*1_000_000)
    result = {'instrument': instrument, 'start_us': start, 'end_us': end,
              'sampling_us': step, 'samples': [], 'recent_samples': [],
              'first_available_us': None, 'last_available_us': None,
              'coverage': 'recorded_displayed_depth', 'max_hold_us': 5_000_000,
              'note': 'Saved Delta displayed orders. Full books have sequence/CRC32 checks; older top-15/REST snapshots retain their limited coverage. History samples checked states, not every book update. Gaps stay empty. No hidden stop-loss orders.'}
    path = Path(database)
    if not path.is_file():
        return result
    with sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True, timeout=5) as db:
        db.execute('PRAGMA query_only=ON')
        valid = "instrument=? AND kind='book' AND event_us>=946684800000000 AND ABS(event_us-received_us)<=60000000"
        first = db.execute(f'SELECT event_us FROM events WHERE {valid} ORDER BY event_us LIMIT 1', (instrument,)).fetchone()
        last = db.execute(f'SELECT event_us FROM events WHERE {valid} ORDER BY event_us DESC LIMIT 1', (instrument,)).fetchone()
        has_full = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='compressed_depth'").fetchone()
        if has_full:
            lo=db.execute('SELECT MIN(event_us),MAX(event_us) FROM compressed_depth WHERE instrument=?',(instrument,)).fetchone()
            if lo[0] is not None:
                first=(min(first[0],lo[0]) if first else lo[0],)
                last=(max(last[0],lo[1]) if last else lo[1],)
        result['first_available_us'] = first[0] if first else None
        result['last_available_us'] = last[0] if last else None

        def read(lo, hi, interval, count):
            # Select IDs using the time index, then decode only the bounded set.
            rows = db.execute(f'''SELECT body FROM events WHERE seq IN (
                SELECT MAX(seq) FROM events WHERE {valid} AND event_us>=? AND event_us<?
                GROUP BY CAST((event_us-?) / ? AS INTEGER) ORDER BY event_us DESC LIMIT ?)
                ORDER BY event_us''', (instrument, lo, hi, lo, interval, count))
            samples = []
            for (body,) in rows:
                try:
                    event = json.loads(body)
                    book = Book.model_validate(event['payload'])
                except (ValueError, KeyError, TypeError):
                    continue
                samples.append({'event_us': event['event_us'], 'received_us': event['received_us'],
                                **book.model_dump(exclude={'kind'})})
            if has_full:
                full=db.execute('''SELECT body FROM compressed_depth WHERE seq IN (
                    SELECT MAX(seq) FROM compressed_depth WHERE instrument=? AND event_us>=? AND event_us<?
                    GROUP BY CAST((event_us-?) / ? AS INTEGER) ORDER BY event_us DESC LIMIT ?)''',
                    (instrument,lo,hi,lo,interval,count))
                for (body,) in full:
                    try:
                        e=json.loads(gzip.decompress(body))['event']
                        book=Book.model_validate(e['payload'])
                        samples.append({'event_us':e['event_us'],'received_us':e['received_us'],**book.model_dump(exclude={'kind'})})
                    except (ValueError, KeyError, TypeError, OSError): continue
            # Prefer synchronized full depth within each display bucket; use
            # legacy/fallback observations where no checked book was collected.
            chosen={}
            for b in samples:
                key=(b['event_us']-lo)//interval
                old=chosen.get(key)
                if old is None or (b['coverage']=='full_book_checked',b['event_us']) > (old['coverage']=='full_book_checked',old['event_us']):chosen[key]=b
            output=sorted(chosen.values(),key=lambda b:b['event_us'])[-count:]
            if price_min and price_max:
                for b in output:
                    b.update(display_price_min=price_min,display_price_max=price_max)
                    for side in ('bids','asks'):
                        b[side]=[l for l in b[side] if price_min<=l['price']<=price_max]
            return output

        result['samples'] = read(start, end, step, limit)
        if last:
            result['recent_samples'] = read(last[0]-600_000_000, last[0]+1, 5_000_000, 121)
    return result
