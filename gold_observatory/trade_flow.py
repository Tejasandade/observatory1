"""Chart-only views of captured, unsequenced Delta websocket trade receipts.

These quantities never replace provider candle volume or enter research features.
Ordinal tick groups are persistent across restarts. A closed bucket does not mean
that the underlying trade stream was complete. REST samples are excluded.
"""
from collections import defaultdict
from math import ceil, floor, isfinite
import time

from .models import Trade, now_us
from .timeframes import bounds

VERSION = 'received-flow-v1'
TRADE_FRAMES = {**{f'{n}s': n for n in (1, 5, 10, 15, 30, 45)},
                **{f'{n}t': n for n in (1, 10, 100, 1000)}}
MAX_RECEIPTS = 50_000
_SUMMARY_CACHE = {}


def read_snapshot(path,instrument,frame,tick_size,before=0,limit=120,now=None,details=True):
    """Run expensive chart aggregation on an independent read-only WAL snapshot.

    Construct no collector: its initializer recovers archives and records gaps.
    The caller runs this function off the capture event loop.
    """
    import sqlite3
    from pathlib import Path
    cache_key=(str(Path(path).resolve()),instrument,frame,tick_size,before,limit)
    cacheable=not details and now is None
    ttl=60 if before else 30 if frame.endswith('M') else 3
    cached=_SUMMARY_CACHE.get(cache_key) if cacheable else None
    if cached and time.monotonic()-cached[0]<ttl:return cached[1]
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
    db.row_factory=sqlite3.Row
    started=time.monotonic()
    # Calendar summaries may cover millions of prints; keep them off-loop,
    # bounded, cached, and inside the corresponding browser deadline.
    budget=20 if not details and frame.endswith('M') else 6 if not details else 4
    db.set_progress_handler(lambda:time.monotonic()-started>budget,10000)
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        reader=TradeFlow.__new__(TradeFlow);reader.db=db;reader.cache={}
        result=reader.snapshot(instrument,frame,tick_size,before,limit,now,details=details)
        if cacheable:
            if len(_SUMMARY_CACHE)>=32:_SUMMARY_CACHE.pop(next(iter(_SUMMARY_CACHE)))
            _SUMMARY_CACHE[cache_key]=(time.monotonic(),result)
        return result
    finally:
        db.close()


class TradeFlow:
    def __init__(self, store):
        self.db = store.db
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS chart_trade_receipts(
                id TEXT PRIMARY KEY, instrument TEXT NOT NULL, ordinal INTEGER NOT NULL,
                event_us INTEGER NOT NULL, received_us INTEGER NOT NULL,
                price REAL NOT NULL, size REAL NOT NULL, side TEXT NOT NULL, chart_us INTEGER NOT NULL,
                UNIQUE(instrument,ordinal));
            CREATE INDEX IF NOT EXISTS chart_receipt_time ON chart_trade_receipts(instrument,event_us);
            CREATE TABLE IF NOT EXISTS chart_flow_gaps(
                instrument TEXT NOT NULL, received_us INTEGER NOT NULL, reason TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS chart_gap_time ON chart_flow_gaps(instrument,received_us);
            CREATE TABLE IF NOT EXISTS chart_archived_trade_receipts(
                id TEXT PRIMARY KEY,instrument TEXT NOT NULL,event_us INTEGER NOT NULL,
                received_us INTEGER NOT NULL,price REAL NOT NULL,size REAL NOT NULL,
                side TEXT NOT NULL,ordinal INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS archived_receipt_time ON chart_archived_trade_receipts(instrument,event_us);
            CREATE TABLE IF NOT EXISTS chart_receipt_recovery(
                instrument TEXT PRIMARY KEY, through_seq INTEGER NOT NULL);
            CREATE VIEW IF NOT EXISTS chart_time_receipts AS
                SELECT id,instrument,event_us,received_us,price,size,side,ordinal
                FROM chart_trade_receipts
                UNION ALL
                SELECT e.id,e.instrument,e.event_us,e.received_us,e.price,e.size,e.side,e.ordinal
                FROM chart_archived_trade_receipts e;
        ''')
        self.recover_archive()
        self.next = {r['instrument']: r['n']+1 for r in self.db.execute(
            'SELECT instrument,MAX(ordinal) AS n FROM chart_trade_receipts GROUP BY instrument')}
        self.axis_time = {r['instrument']: r['n'] for r in self.db.execute(
            'SELECT instrument,MAX(chart_us) AS n FROM chart_trade_receipts GROUP BY instrument')}
        # Startup is a known continuity break, even if the last receipt is recent.
        for market in self.next:
            self.gap(market, 'Collector restart')
        self.cache = {}
        self.version = 0

    def recover_archive(self):
        """Index genuine older executions once; never derive trades from candles.

        This small chart cache avoids decoding the full event journal on live
        refreshes. Existing tick receipt ordinals and the research journal stay intact.
        """
        from .instruments import INSTRUMENTS
        with self.db:
            maximum=self.db.execute('SELECT COALESCE(MAX(seq),0) FROM events').fetchone()[0]
            for instrument in INSTRUMENTS:
                if not instrument.startswith('delta:'):
                    continue
                marker=self.db.execute('SELECT through_seq FROM chart_receipt_recovery WHERE instrument=?',(instrument,)).fetchone()
                after=marker[0] if marker and marker[0]<=maximum else 0
                source='events e NOT INDEXED' if after else 'events e INDEXED BY event_projection'
                self.db.execute(f'''INSERT OR IGNORE INTO chart_archived_trade_receipts
                SELECT e.id,e.instrument,e.event_us,e.received_us,
                    CAST(json_extract(e.body,'$.payload.price') AS REAL),
                    CAST(json_extract(e.body,'$.payload.size') AS REAL),
                    json_extract(e.body,'$.payload.side'),e.seq
                FROM {source} WHERE e.instrument=? AND e.kind='trade' AND e.seq>?
                    AND NOT EXISTS(SELECT 1 FROM chart_trade_receipts t WHERE t.id=e.id)
                    AND NOT EXISTS(SELECT 1 FROM chart_archived_trade_receipts a WHERE a.id=e.id)
                    AND json_extract(e.body,'$.channel')='trades'
                    AND e.event_us>=946684800000000 AND ABS(e.event_us-e.received_us)<=60000000''',(instrument,after))
                self.db.execute('INSERT OR REPLACE INTO chart_receipt_recovery VALUES(?,?)',(instrument,maximum))

    def gap(self, instrument, reason, received_us=None):
        if not instrument or not instrument.startswith('delta:'):
            return
        with self.db:
            self.db.execute('INSERT INTO chart_flow_gaps VALUES(?,?,?)',
                            (instrument, received_us or now_us(), reason))

    def record(self, event):
        if not event.instrument.startswith('delta:') or event.channel != 'trades' or not isinstance(event.payload, Trade):
            return
        p = event.payload
        ordinal = self.next.get(event.instrument, 0)
        with self.db:
            chart_us=max(event.event_us,self.axis_time.get(event.instrument,0)+1)
            cur = self.db.execute('INSERT OR IGNORE INTO chart_trade_receipts VALUES(?,?,?,?,?,?,?,?,?)',
                (event.identity(), event.instrument, ordinal, event.event_us, event.received_us,
                 p.price, p.size, p.side,chart_us))
            if cur.rowcount:
                # Move recovered executions atomically on redelivery. Time-view
                # sources stay disjoint; existing tick ordinals stay untouched.
                self.db.execute('DELETE FROM chart_archived_trade_receipts WHERE id=?',(event.identity(),))
        if cur.rowcount:
            self.next[event.instrument] = ordinal+1
            self.axis_time[event.instrument] = chart_us
            self.version += 1
            self.cache.clear()

    def snapshot(self, instrument, frame='1m', tick_size=.01, before=0, limit=120, now=None, details=True):
        now = now or now_us()
        limit = min(600, max(1, limit))
        # Delta product metadata carries decimal tick sizes as JSON strings.
        try:
            tick_size = float(tick_size)
        except (TypeError, ValueError):
            tick_size = .01
        if not isfinite(tick_size) or tick_size <= 0:
            tick_size = .01
        key = (instrument, frame, tick_size, before, limit, now//1_000_000, details)
        cached = self.cache.get(key)
        if cached and time.monotonic()-cached[0] < .8:
            return cached[1]
        from .timeframes import VIEW_FRAMES
        live_tail=not before and limit<=8
        if not frame.endswith('t') and frame in {*VIEW_FRAMES,*TRADE_FRAMES}:
            body=self.wide_snapshot(instrument,frame,tick_size,before,limit,now,live_tail,details=details)
            if len(self.cache)>24:self.cache.clear()
            self.cache[key]=(time.monotonic(),body)
            return body
        column='chart_us' if frame.endswith('t') else 'event_us'
        rows = [dict(r) for r in self.db.execute(f'''SELECT * FROM chart_trade_receipts
            WHERE instrument=? AND {column}<? ORDER BY ordinal DESC LIMIT ?''',
            (instrument, before or now+5_000_000, MAX_RECEIPTS+1))]
        truncated = len(rows) > MAX_RECEIPTS
        rows = rows[:MAX_RECEIPTS][::-1]
        groups = defaultdict(list)
        for r in rows:
            if frame.endswith('t'):
                bucket = r['ordinal']//TRADE_FRAMES[frame]
            elif frame.endswith('s'):
                length = TRADE_FRAMES[frame]*1_000_000
                bucket = r['event_us']//length*length
            else:
                bucket = bounds(r['event_us'], frame)[0]
            groups[bucket].append(r)
        # Time views use event order; tick views explicitly use receipt order.
        buckets = sorted(groups)[-limit:]
        result = []
        oldest_event = min((r['event_us'] for r in rows), default=now)
        for bucket in buckets:
            items = groups[bucket]
            if not frame.endswith('t'):
                items.sort(key=lambda r: (r['event_us'], r['ordinal']))
            first, last = items[0], items[-1]
            prices = [r['price'] for r in items]
            hi, lo = max(prices), min(prices)
            step = max(tick_size, ceil((hi-lo)/24/tick_size)*tick_size)
            cells = defaultdict(lambda: {'buy': 0., 'sell': 0., 'unknown': 0.})
            fingerprints = set()
            ambiguous = 0
            for r in items:
                cell = floor((r['price']+step*1e-8)/step)
                cells[cell][r['side']] += r['size']
                fp = (r['event_us'], r['price'], r['size'], r['side'])
                ambiguous += fp in fingerprints
                fingerprints.add(fp)
            buy = sum(r['size'] for r in items if r['side']=='buy')
            sell = sum(r['size'] for r in items if r['side']=='sell')
            unknown = sum(r['size'] for r in items if r['side']=='unknown')
            if frame.endswith('t'):
                expected = TRADE_FRAMES[frame]
                start = first['chart_us']
                ended = last['ordinal'] % expected == expected-1
                end = max(start+1, last['chart_us']+1) if ended else now+60_000_000
                clipped = first['ordinal'] % expected != 0
            else:
                start = bucket
                end = start+TRADE_FRAMES[frame]*1_000_000 if frame.endswith('s') else bounds(start, frame)[1]
                ended = end <= now
                clipped = bool(rows and oldest_event >= start and bucket==min(groups))
            gap_count=self.db.execute('SELECT COUNT(*) FROM chart_flow_gaps WHERE instrument=? AND received_us>=? AND received_us<?',(instrument,start,end)).fetchone()[0]
            result.append({'start_us': start, 'end_us': end, 'open': first['price'], 'high': hi,
                'low': lo, 'close': last['price'], 'volume': buy+sell+unknown,
                'volume_unit': 'contracts', 'volume_basis': 'Captured Delta websocket receipts only · coverage unverified',
                'price_basis': 'captured_trade_receipts', 'complete': ended, 'timeframe': frame,
                'buy': buy, 'sell': sell, 'unknown': unknown, 'delta': buy-sell,
                'prints': len(items), 'prints_remaining': max(0, TRADE_FRAMES[frame]-len(items)) if frame.endswith('t') else None,
                'clipped': clipped, 'ambiguous_identical_receipts': ambiguous,
                'gap_count':gap_count,'coverage_status':'partial' if clipped or gap_count else 'unverified',
                'bin_step': step, 'cells': [{'price': round(k*step, 8), **v} for k,v in sorted(cells.items(), reverse=True)]})
        gaps = [dict(r) for r in self.db.execute('''SELECT received_us,reason FROM chart_flow_gaps
            WHERE instrument=? AND received_us>=? ORDER BY received_us DESC LIMIT 20''',
            (instrument, min((r['received_us'] for r in rows), default=now)))]
        body = {'version': VERSION, 'instrument': instrument, 'timeframe': frame, 'server_us': now,
            'status': 'partial' if rows else 'waiting', 'coverage': 'unverified', 'bars': result,
            'truncated': truncated, 'receipt_budget': MAX_RECEIPTS, 'gaps': gaps,
            'last_receipt_us': rows[-1]['received_us'] if rows else None,
            'capture_start_us': self.db.execute('SELECT MIN(event_us) FROM chart_trade_receipts WHERE instrument=?', (instrument,)).fetchone()[0],
            'note': 'Received Delta trades, not a guaranteed complete tape. Unknown side stays separate. Identical unsequenced prints may be distinct trades or duplicate deliveries. REST samples are excluded.',
            'tick_basis': 'Persistent groups of N received trades in receipt order; not quote ticks or guaranteed exchange ordering.'}
        if len(self.cache)>24:
            self.cache.clear()
        self.cache[key] = (time.monotonic(), body)
        return body

    def wide_snapshot(self,instrument,frame,tick_size,before,limit,now,live_tail=False,start_us=0,details=True):
        """Aggregate all saved receipts in selected long buckets in SQL.

        This avoids clipping an hourly/daily footprint to the latest 50k prints.
        Only tiny grouped results reach Python; capture remains unverified.
        """
        from datetime import datetime,timezone
        from .timeframes import VIEW_FRAMES
        seconds=TRADE_FRAMES[frame] if frame.endswith('s') else VIEW_FRAMES[frame][0]
        duration=seconds*1_000_000 if seconds else None
        months=int(frame[:-1]) if frame.endswith('M') else None
        cutoff=before or now+5_000_000
        # Refresh only recent intervals, using the time index instead of parsing
        # 50k old receipts on every UI poll. A seed/history request supplies older bars.
        offset=4*86400_000_000 if frame=='1w' else 0
        lower=((now-offset)//duration-limit+1)*duration+offset if live_tail and duration else 0
        if not live_tail or not duration:
            # Seek backwards by nonempty bucket on each indexed source. GROUP
            # BY ... LIMIT cannot stop a scan of the entire retained tape.
            # Keep sparse older buckets accessible without decoding old trades.
            tables=('chart_trade_receipts','chart_archived_trade_receipts')
            heads={table:self.db.execute(f'SELECT event_us FROM {table} WHERE instrument=? AND event_us<? ORDER BY event_us DESC LIMIT 1',
                                        (instrument,cutoff)).fetchone() for table in tables}
            lower=cutoff
            for _ in range(limit):
                latest=max((r[0] for r in heads.values() if r),default=None)
                if latest is None:break
                lower=(latest-offset)//duration*duration+offset if duration else bounds(latest,frame)[0]
                for table,row in heads.items():
                    if row and row[0]>=lower:
                        heads[table]=self.db.execute(f'SELECT event_us FROM {table} WHERE instrument=? AND event_us<? ORDER BY event_us DESC LIMIT 1',
                                                    (instrument,lower)).fetchone()
        lower=max(lower,start_us)
        if months:
            bucket=f"CAST(((CAST(strftime('%Y',event_us/1000000,'unixepoch') AS INTEGER)-1970)*12+CAST(strftime('%m',event_us/1000000,'unixepoch') AS INTEGER)-1)/{months} AS INTEGER)*{months}"
        else:
            bucket=f'CAST((event_us-{offset})/{duration} AS INTEGER)*{duration}+{offset}'
        # A single selected interval needs no per-receipt calendar conversion
        # or temporary GROUP BY tree (especially expensive for monthly tapes).
        grouping='GROUP BY bucket ORDER BY bucket DESC LIMIT ?'
        group_args=(instrument,lower,cutoff,limit)
        if limit==1:
            if months:
                date=datetime.fromtimestamp(lower/1e6,timezone.utc)
                single=(date.year-1970)*12+date.month-1
            else:single=lower
            bucket=str(single)
            grouping='HAVING COUNT(*)>0'
            group_args=(instrument,lower,cutoff)
        groups=self.db.execute(f'''SELECT {bucket} AS bucket,
            MIN(price) AS lo,MAX(price) AS hi,COUNT(*) AS prints,MAX(received_us) AS receipt,
            SUM(CASE WHEN side='buy' THEN size ELSE 0 END) AS buy,
            SUM(CASE WHEN side='sell' THEN size ELSE 0 END) AS sell,
            SUM(CASE WHEN side='unknown' THEN size ELSE 0 END) AS unknown
            FROM chart_time_receipts WHERE instrument=? AND event_us>=? AND event_us<?
            {grouping}''',group_args).fetchall()
        starts=[self.db.execute(f'SELECT event_us FROM {table} WHERE instrument=? ORDER BY event_us LIMIT 1',(instrument,)).fetchone() for table in ('chart_trade_receipts','chart_archived_trade_receipts')]
        capture=min((r[0] for r in starts if r),default=None)
        result=[]
        for group in reversed(groups):
            start=int(datetime(1970+group['bucket']//12,group['bucket']%12+1,1,tzinfo=timezone.utc).timestamp()*1e6) if months else group['bucket']
            end=start+duration if duration else bounds(start,frame)[1]
            args=(instrument,start,min(end,cutoff))
            step=max(tick_size,ceil((group['hi']-group['lo'])/24/tick_size)*tick_size)
            if not details:
                totals={side:group[side] for side in ('buy','sell','unknown')}
                gaps=self.db.execute('SELECT COUNT(*) FROM chart_flow_gaps WHERE instrument=? AND received_us>=? AND received_us<?',(instrument,start,end)).fetchone()[0]
                clipped=capture is not None and start<=capture<end
                result.append({'start_us':start,'end_us':end,'timeframe':frame,**totals,
                    'volume':sum(totals.values()),'delta':totals['buy']-totals['sell'],
                    'prints':group['prints'],'complete':end<=now,'cells':[],
                    'details_available':False,'clipped':clipped,'gap_count':gaps,
                    'coverage_status':'partial' if clipped or gaps else 'unverified',
                    'volume_unit':'contracts','price_basis':'captured_trade_receipts'})
                continue
            cells={}
            for cell in self.db.execute('''SELECT CAST((price+?*1e-8)/? AS INTEGER) AS bin,side,SUM(size) AS amount
                FROM chart_time_receipts WHERE instrument=? AND event_us>=? AND event_us<? GROUP BY bin,side''',(step,step,*args)):
                values=cells.setdefault(cell['bin'],{'buy':0.,'sell':0.,'unknown':0.})
                values[cell['side']]=cell['amount']
            totals={side:sum(c[side] for c in cells.values()) for side in ('buy','sell','unknown')}
            first=self.db.execute('SELECT price FROM chart_time_receipts WHERE instrument=? AND event_us>=? AND event_us<? ORDER BY event_us,ordinal LIMIT 1',args).fetchone()[0]
            last=self.db.execute('SELECT price FROM chart_time_receipts WHERE instrument=? AND event_us>=? AND event_us<? ORDER BY event_us DESC,ordinal DESC LIMIT 1',args).fetchone()[0]
            gaps=self.db.execute('SELECT COUNT(*) FROM chart_flow_gaps WHERE instrument=? AND received_us>=? AND received_us<?',(instrument,start,end)).fetchone()[0]
            ambiguous=self.db.execute('''SELECT COALESCE(SUM(n-1),0) FROM (
                SELECT COUNT(*) n FROM chart_time_receipts WHERE instrument=? AND event_us>=? AND event_us<?
                GROUP BY event_us,price,size,side HAVING COUNT(*)>1)''',args).fetchone()[0]
            clipped=capture is not None and start<=capture<end
            result.append({'start_us':start,'end_us':end,'timeframe':frame,'open':first,'high':group['hi'],
                'low':group['lo'],'close':last,'volume':sum(totals.values()),'volume_unit':'contracts',
                'volume_basis':'Saved Delta websocket executions from receipt table and event journal · coverage unverified',
                'price_basis':'captured_trade_receipts','complete':end<=now,**totals,
                'delta':totals['buy']-totals['sell'],'prints':group['prints'],'prints_remaining':None,
                'clipped':clipped,'gap_count':gaps,'coverage_status':'partial' if clipped or gaps else 'unverified',
                'ambiguous_identical_receipts':ambiguous,'bin_step':step,
                'cells':[{'price':round(k*step,8),**v} for k,v in sorted(cells.items(),reverse=True)]})
        gaps=[dict(r) for r in self.db.execute('SELECT received_us,reason FROM chart_flow_gaps WHERE instrument=? AND received_us>=? ORDER BY received_us DESC LIMIT 20',(instrument,result[0]['start_us'] if result else now))]
        return {'version':VERSION,'instrument':instrument,'timeframe':frame,'server_us':now,
            'status':'partial' if result else 'waiting','coverage':'unverified','bars':result,'truncated':False,
            'receipt_budget':None,'aggregation_basis':'Saved websocket executions from receipt table plus event journal, deduplicated by event identity',
            'gaps':gaps,'last_receipt_us':max((g['receipt'] for g in groups),default=None),'capture_start_us':capture,
            'note':'All saved receipts in selected intervals; missing collection is not recovered. Unknown side stays separate. Unsequenced duplicate delivery remains unverified. REST samples excluded.',
            'tick_basis':'Not a tick view.'}
