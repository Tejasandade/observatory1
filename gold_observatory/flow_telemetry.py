"""Compact research summaries of validated *published* book changes.

Ten-second receipt-time bins preserve signed top-of-book changes between the
five-second chart snapshots. They are not individual exchange order events,
identified cancellations, a complete trade tape, or forecast evidence. The
existing capture and active model remain independent of this optional recorder.
"""
import asyncio
from collections import deque
import gzip
import hashlib
import io
import json
import logging
import math
from pathlib import Path
import shutil
import sqlite3
import time
from uuid import uuid4

from .models import now_us

log = logging.getLogger(__name__)
VERSION = 'published-flow-10s-v1'
BIN_US = 10_000_000
MAX_QUEUE = 256
MAX_BYTES = 256*1024**2
LOOKBACK_SECONDS = (30, 60, 180)
FEATURE_NAMES = [f'{name}_{seconds}s' for seconds in LOOKBACK_SECONDS for name in
    ('ofi_net_per_second', 'ofi_absolute_per_second', 'publication_mean_imbalance',
     'received_trade_size_imbalance', 'log_received_trade_size')]


def top_of_book_flow(previous, current):
    """Cont-style L1 net queue change, in displayed contracts, per publication.

Input: (best bid price, bid size, best ask price, ask size). Attribution to
submissions, cancellations or executions is not identifiable from this formula.
"""
    bp, bs, ap, ass = current
    old_bp, old_bs, old_ap, old_as = previous
    return ((bs if bp >= old_bp else 0) - (old_bs if bp <= old_bp else 0)
            - (ass if ap <= old_ap else 0) + (old_as if ap >= old_ap else 0))


def observe(recorder, method, *args):
    """Telemetry exceptions must never interrupt a public feed or its retry."""
    if recorder is None or recorder.disabled:
        return
    try:
        getattr(recorder, method)(*args)
    except Exception:
        recorder.disable('observer_error')
        log.exception('Optional flow telemetry disabled; main capture continues')


def create_recorder(directory, instrument):
    try:
        return FlowTelemetry(directory, instrument)
    except Exception:
        log.exception('Optional flow telemetry initialization failed; main capture continues')
        return None


class FlowTelemetry:
    def __init__(self, directory, instrument='delta:PAXGUSD'):
        self.directory = Path(directory)
        self.instrument = instrument
        self.session = uuid4().hex
        self.ready = deque()
        self.current = None
        self.previous = None
        self.disabled = False
        self.closed = False
        self.error = None
        self.saved = 0
        self.events = 0
        self.last_saved_us = None
        self.last_receipt_us = 0
        self.book_segment = self.trade_segment = None
        self.enqueue(dict(schema=VERSION, kind='session', session=self.session,
            instrument=self.instrument, received_us=now_us(), bin_us=BIN_US,
            sources={name: hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
                     for name in ('flow_telemetry.py', 'providers.py', 'delta_depth.py', 'clock.py')},
            semantics='Published net queue changes, not individual order events; trades have no verified exchange identities.'))

    def disable(self, reason):
        self.disabled = True
        self.error = reason
        self.previous = None

    def enqueue(self, item):
        if len(self.ready) >= MAX_QUEUE:
            self.disable('buffer_limit')
            return
        self.ready.append(item)

    def seal(self, received):
        if self.current is None:
            return
        row = self.current
        self.current = None
        row.pop('_fingerprints')
        row['sealed_us'] = received
        row['partial_bin'] = received < row['end_us']
        self.enqueue(row)

    def tick(self, received):
        if self.current is not None and received >= self.current['end_us']:
            self.seal(received)

    def bin(self, received):
        if self.disabled:
            return None
        if received < self.last_receipt_us:
            self.disable('receipt_clock_regressed')
            return None
        self.last_receipt_us = received
        self.tick(received)
        if self.current is None:
            start = received//BIN_US*BIN_US
            self.current = dict(schema=VERSION, kind='bin', session=self.session,
                instrument=self.instrument, start_us=start, end_us=start+BIN_US,
                first_received_us=received, last_received_us=received,
                book_segment=self.book_segment, trade_segment=self.trade_segment,
                book_updates=0, book_transitions=0, trade_receipts=0,
                ofi_contracts=0., ofi_normalized=0., ofi_normalized_abs=0.,
                imbalance_sum=0., spread_bps_sum=0., mid_first=None, mid_last=None,
                first_book_seq=None, last_book_seq=None, book_event_min_us=None,
                book_event_max_us=None, trade_event_min_us=None, trade_event_max_us=None,
                book_delay_max_us=None, book_receipt_gap_max_us=0,
                trade_delay_max_us=None, buy_size=0., sell_size=0., unknown_size=0.,
                repeated_fingerprints=0, quality_flags=[], _fingerprints=set())
            from .clock import CLOCK
            status = CLOCK.status()
            calibration = status['calibration'] or {}
            self.current['clock'] = dict(status=status['status'], age_s=status['age_s'],
                calibration_id=calibration.get('id'), uncertainty_s=calibration.get('uncertainty_s'))
            if status['status'] != 'checked':
                self.flag(self.current, 'utc_clock_unverified')
        self.current['last_received_us'] = received
        return self.current

    @staticmethod
    def flag(row, flag):
        if flag not in row['quality_flags']:
            row['quality_flags'].append(flag)

    @staticmethod
    def event_range(row, channel, event):
        low, high = channel+'_event_min_us', channel+'_event_max_us'
        row[low] = min(row[low], event) if row[low] is not None else event
        row[high] = max(row[high], event) if row[high] is not None else event

    def book(self, body, checked_book, received):
        """Called only after the provider's sequence/CRC and clock checks pass."""
        if body['action'] == 'snapshot':
            self.gap('book', 'new_checked_snapshot', received)
            self.book_segment = uuid4().hex
        row = self.bin(received)
        if row is None:
            return
        bp = max(checked_book.bids)
        ap = min(checked_book.asks)
        top = (float(bp), float(checked_book.bids[bp][1]),
               float(ap), float(checked_book.asks[ap][1]))
        if not all(math.isfinite(v) and v > 0 for v in top) or top[0] >= top[2]:
            raise ValueError('Invalid checked top')
        event = checked_book.timestamp
        sequence = checked_book.sequence
        if self.previous is not None:
            old_top, old_seq, old_received, old_event = self.previous
            if sequence != old_seq+1 or event < old_event:
                self.flag(row, 'noncontiguous_book_publications')
                self.book_segment = uuid4().hex
            else:
                flow = top_of_book_flow(old_top, top)
                normalizer = (old_top[1]+old_top[3]+top[1]+top[3])/2
                row['book_transitions'] += 1
                row['ofi_contracts'] += flow
                row['ofi_normalized'] += flow/normalizer
                row['ofi_normalized_abs'] += abs(flow/normalizer)
                row['book_receipt_gap_max_us'] = max(row['book_receipt_gap_max_us'], received-old_received)
                if received-old_received > 10_000_000:
                    self.flag(row, 'quiet_or_delayed_book_publication')
        self.previous = (top, sequence, received, event)
        row['book_segment'] = self.book_segment
        row['book_updates'] += 1
        row['first_book_seq'] = sequence if row['first_book_seq'] is None else row['first_book_seq']
        row['last_book_seq'] = sequence
        self.event_range(row, 'book', event)
        delay = received-event
        row['book_delay_max_us'] = max(row['book_delay_max_us'], delay) if row['book_delay_max_us'] is not None else delay
        if delay < 0 or delay > 5_000_000:
            self.flag(row, 'book_clock_or_latency')
        mid = (top[0]+top[2])/2
        row['mid_first'] = mid if row['mid_first'] is None else row['mid_first']
        row['mid_last'] = mid
        row['imbalance_sum'] += (top[1]-top[3])/(top[1]+top[3])
        row['spread_bps_sum'] += (top[2]-top[0])/mid*10000
        self.events += 1

    def trade(self, body, received):
        if body.get('sy') != self.instrument.split(':', 1)[1]:
            raise ValueError('Unexpected telemetry symbol')
        if self.trade_segment is None:
            self.gap('trades', 'first_trade_in_session', received)
            self.trade_segment = uuid4().hex
        event = int(body['t'])
        price, size = float(body['p']), float(body['s'])
        if event <= 0 or not all(math.isfinite(v) and v > 0 for v in (price, size)):
            raise ValueError('Invalid trade telemetry')
        row = self.bin(received)
        if row is None:
            return
        row['trade_segment'] = self.trade_segment
        fingerprint = (event, price, size, body.get('r'))
        if fingerprint in row['_fingerprints']:
            row['repeated_fingerprints'] += 1
            self.flag(row, 'unsequenced_identical_trade_ambiguity')
        if len(row['_fingerprints']) >= 10_000:
            self.flag(row, 'fingerprint_memory_limit')
        else:
            row['_fingerprints'].add(fingerprint)
        side = {'t': 'buy_size', 'm': 'sell_size'}.get(body.get('r'), 'unknown_size')
        row[side] += size  # Never deduplicate genuine/unidentified equal trades.
        if side == 'unknown_size':
            self.flag(row, 'unknown_trade_side')
        row['trade_receipts'] += 1
        self.event_range(row, 'trade', event)
        delay = received-event
        row['trade_delay_max_us'] = max(row['trade_delay_max_us'], delay) if row['trade_delay_max_us'] is not None else delay
        if delay < 0 or delay > 5_000_000:
            self.flag(row, 'trade_clock_or_latency')
        self.events += 1

    def gap(self, channel, reason, received):
        if self.disabled:
            return
        self.enqueue(dict(schema=VERSION, kind='gap', instrument=self.instrument,
            session=self.session, channel=channel, reason=reason, received_us=received))
        if self.current is not None:
            self.flag(self.current, channel+'_continuity_break')
        if channel == 'book':
            self.previous = None
            self.book_segment = None
        else:
            self.trade_segment = None

    def drain(self):
        rows = list(self.ready)
        self.ready.clear()
        return rows

    def write_batch(self, rows, *, maximum_bytes=MAX_BYTES):
        """Independent small DB; disk errors and its cap cannot block capture."""
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory/'observations.sqlite3'
        if shutil.disk_usage(self.directory).free < 512*1024**2:
            raise OSError('Telemetry disk headroom')
        if path.exists() and path.stat().st_size >= maximum_bytes:
            raise OSError('Telemetry size cap')
        db = sqlite3.connect(path, timeout=.2)
        try:
            db.execute('PRAGMA journal_mode=DELETE')
            page_size = db.execute('PRAGMA page_size').fetchone()[0]
            db.execute('PRAGMA max_page_count='+str(maximum_bytes//page_size))
            db.executescript('''CREATE TABLE IF NOT EXISTS observations(
                id TEXT PRIMARY KEY,session TEXT NOT NULL,kind TEXT NOT NULL,
                start_us INTEGER NOT NULL,end_us INTEGER NOT NULL,
                sealed_us INTEGER NOT NULL,persisted_us INTEGER NOT NULL,
                body BLOB NOT NULL,sha256 TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS observation_time ON observations(kind,start_us,end_us,persisted_us);''')
            inserted = []
            with db:
                for row in rows:
                    payload = json.dumps(row, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
                    digest = hashlib.sha256(payload).hexdigest()
                    start = row.get('start_us', row.get('received_us'))
                    end = row.get('end_us', start)
                    sealed = row.get('sealed_us', start)
                    cursor = db.execute('INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?,?,?,?,?)',
                        (digest, row['session'], row['kind'], start, end, sealed,
                         0, gzip.compress(payload, compresslevel=1, mtime=0), digest))
                    if cursor.rowcount:
                        inserted.append(digest)
            # Stamp only after the payload transaction has actually committed.
            # A crash before this second commit leaves persisted_us=0, which
            # research readers reject rather than reconstructing availability.
            committed = now_us()
            with db:
                db.executemany('UPDATE observations SET persisted_us=? WHERE id=? AND persisted_us=0',
                               [(committed, key) for key in inserted])
            return len(inserted)
        finally:
            db.close()

    def save_status(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        row = dict(schema=VERSION, session=self.session, instrument=self.instrument,
            state='disabled' if self.disabled else 'stopped' if self.closed else 'collecting', error=self.error,
            saved_records=self.saved, observed_public_messages=self.events,
            queued_records=len(self.ready), last_saved_us=self.last_saved_us,
            updated_us=now_us(), maximum_database_bytes=MAX_BYTES,
            active_forecast_changed=False, accuracy_established=False,
            basis='Ten-second published-flow summaries; no full order tape or identified cancellations.')
        temporary = self.directory/'status.tmp'
        temporary.write_text(json.dumps(row, sort_keys=True, indent=2), encoding='utf-8')
        temporary.replace(self.directory/'status.json')

    async def run(self):
        try:
            while not self.disabled:
                self.tick(now_us())
                rows = self.drain()
                self.saved += await asyncio.to_thread(self.write_batch, rows)
                if rows:
                    self.last_saved_us = now_us()
                await asyncio.to_thread(self.save_status)
                await asyncio.sleep(5)
        except asyncio.CancelledError:
            self.seal(now_us())
            try:
                rows = self.drain()
                self.saved += await asyncio.to_thread(self.write_batch, rows)
            except Exception:
                self.disable('shutdown_write_error')
            raise
        except Exception:
            self.disable('writer_error_or_size_limit')
            log.exception('Optional flow research writer stopped; main capture continues')
        finally:
            self.closed = True
            try:
                await asyncio.to_thread(self.save_status)
            except Exception:
                log.warning('Optional flow telemetry status unavailable')


def read_prefix(path, start, cutoff, budget_seconds=2):
    """Four-minute checkpoint, ten-second data lag; no forward-issued evidence.

Only the first 23 complete ten-second bins are used. The lag lets the last bin
commit before the checkpoint; delayed persistence cannot be backdated into it.
"""
    if cutoff-start != 240_000_000 or start % 300_000_000:
        raise ValueError('Only the fixed four-minute prefix is registered')
    began = time.monotonic()
    db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True, timeout=.2)
    db.row_factory = sqlite3.Row
    db.set_progress_handler(lambda: time.monotonic()-began > budget_seconds, 1000)
    rows, gaps, reasons = [], [], []
    fingerprint = hashlib.sha256()
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        data_end = cutoff-BIN_US
        stored = db.execute("SELECT * FROM observations WHERE kind IN ('bin','gap') "
            "AND start_us>=? AND start_us<? AND (kind='gap' OR end_us<=?) AND sealed_us<=? "
            'AND persisted_us>0 AND persisted_us<=? ORDER BY start_us,id LIMIT 129',
            (start, cutoff, data_end, cutoff, cutoff))
        for i, record in enumerate(stored):
            if i >= 128:
                reasons.append('read_row_limit')
                break
            if time.monotonic()-began > budget_seconds:
                raise TimeoutError('Published-flow prefix read budget')
            with gzip.GzipFile(fileobj=io.BytesIO(record['body'])) as stream:
                raw = stream.read(16_385)
            if len(raw) > 16_384 or hashlib.sha256(raw).hexdigest() != record['sha256']:
                raise ValueError('Telemetry integrity mismatch')
            row = json.loads(raw)
            if row['schema'] != VERSION or row['instrument'] != 'delta:PAXGUSD':
                raise ValueError('Telemetry provenance mismatch')
            if (row.get('start_us', row.get('received_us')) != record['start_us']
                    or row.get('end_us', record['start_us']) != record['end_us']
                    or row.get('sealed_us', record['start_us']) != record['sealed_us']):
                raise ValueError('Telemetry timestamp mismatch')
            fingerprint.update(raw)
            if row['kind'] == 'gap':
                gaps.append(row)
                continue
            if any(row[k] is not None and row[k] >= cutoff
                   for k in ('book_event_max_us', 'trade_event_max_us')):
                reasons.append('future_event_clock')
                continue
            if row['quality_flags'] or row['partial_bin']:
                reasons.extend(row['quality_flags'] or ['partial_bin'])
            rows.append(row)
    finally:
        db.close()
    expected = set(range(start, cutoff-BIN_US, BIN_US))
    if len(rows) != 23 or {r['start_us'] for r in rows} != expected:
        reasons.append('missing_or_overlapping_bins')
    if any(r['end_us']-r['start_us'] != BIN_US for r in rows):
        reasons.append('invalid_bin_width')
    if any(r['book_updates'] <= 0 for r in rows):
        reasons.append('missing_published_depth_in_bin')
    if len({r['session'] for r in rows}) != 1:
        reasons.append('session_continuity_break')
    if any(len({r[k] for r in rows}) != 1 or any(r[k] is None for r in rows)
           for k in ('book_segment', 'trade_segment')):
        reasons.append('stream_continuity_break')
    if gaps:
        reasons.append('recorded_stream_gap')
    return dict(schema=VERSION, start_us=start, cutoff_us=cutoff, data_end_us=cutoff-BIN_US,
        eligible=not reasons, reasons=sorted(set(reasons)), rows=rows,
        source_sha256=fingerprint.hexdigest(), trade_identity_verified=False,
        forward_prediction_evidence=False)


def feature_values(prefix):
    """The single fixed research hypothesis; no estimator or confidence here."""
    if prefix['schema'] != VERSION or not prefix['eligible']:
        raise ValueError('Published-flow prefix did not pass input checks')
    end = prefix['data_end_us']
    values = []
    for seconds in LOOKBACK_SECONDS:
        rows = [r for r in prefix['rows'] if end-seconds*1_000_000 <= r['start_us'] < end]
        if len(rows) != seconds//10:
            raise ValueError('Incomplete fixed feature window')
        total = lambda name: sum(row[name] for row in rows)
        buy, sell = total('buy_size'), total('sell_size')
        values.extend((total('ofi_normalized')/seconds, total('ofi_normalized_abs')/seconds,
            total('imbalance_sum')/total('book_updates'),
            (buy-sell)/(buy+sell) if buy+sell else 0., math.log1p(buy+sell)))
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Nonfinite flow features')
    return values
