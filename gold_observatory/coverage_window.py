"""Bounded read-only coverage timeline. Recorded presence never proves completeness."""
import math
import sqlite3
import time
from pathlib import Path

from .models import FRAMES
from .chart_history import history_page


def coverage_window(database, research, cache, instrument, frame, start, end, bins=48):
    duration = FRAMES[frame]*1_000_000
    if start <= 0 or end <= start or end-start > 600*duration or not 1 <= bins <= 96:
        raise ValueError('Choose at most 600 native candles and 96 coverage bins')
    count = min(bins, max(1, math.ceil((end-start)/duration)))
    width = math.ceil((end-start)/count/duration)*duration
    cells = [dict(start_us=lo, end_us=min(end,lo+width), candles=0, totals=0,
                  executions=0, unknown_sides=0, depth_samples=0, interruptions=0)
             for lo in range(start,end,width)]
    def cell(t): return cells[min(len(cells)-1,(t-start)//width)]
    page = history_page([('live archive',database),('research archive',research)], instrument,frame,end,0,600,cache)
    for row in page['candles']:
        if start <= row['start_us'] < end and row['end_us'] <= end and row.get('complete',True):
            c=cell(row['start_us']);c['candles']+=1;c['totals']+=int(row.get('volume') is not None)
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
        deadline=time.monotonic()+5
        db.set_progress_handler(lambda: int(time.monotonic()>deadline),16000)
        db.execute('BEGIN')
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
        if 'chart_time_receipts' in tables:
            rows=db.execute("""SELECT CAST((event_us-?)/? AS INTEGER),COUNT(*),
                SUM(CASE WHEN side NOT IN ('buy','sell') THEN 1 ELSE 0 END)
                FROM chart_time_receipts WHERE instrument=? AND event_us>=? AND event_us<? GROUP BY 1""",(start,width,instrument,start,end))
            for i,n,unknown in rows: cells[i].update(executions=n,unknown_sides=unknown)
        if 'chart_flow_gaps' in tables:
            for i,n in db.execute('SELECT CAST((received_us-?)/? AS INTEGER),COUNT(*) FROM chart_flow_gaps WHERE instrument=? AND received_us>=? AND received_us<? GROUP BY 1',(start,width,instrument,start,end)):
                cells[i]['interruptions']=n
        if 'events' in tables:
            for i,n in db.execute("SELECT CAST((event_us-?)/? AS INTEGER),COUNT(*) FROM events WHERE instrument=? AND kind='book' AND event_us>=? AND event_us<? AND ABS(event_us-received_us)<=60000000 GROUP BY 1",(start,width,instrument,start,end)):
                cells[i]['depth_samples']+=n
        if 'compressed_depth' in tables:
            for i,n in db.execute('SELECT CAST((event_us-?)/? AS INTEGER),COUNT(*) FROM compressed_depth WHERE instrument=? AND event_us>=? AND event_us<? GROUP BY 1',(start,width,instrument,start,end)):
                cells[i]['depth_samples']+=n
    return dict(instrument=instrument,timeframe=frame,start_us=start,end_us=end,cells=cells,
        execution_status='captured_unverified',depth_status='recorded_samples',
        note='Presence in each time bin only. Missing executions are unavailable, not zero volume. Captured receipts and sampled depth do not establish a complete exchange history. Candle availability uses locally saved final revisions; no history is downloaded by this check.')
