"""Compact rolling native-candle cache for derived forecasts, separate from trials."""
import asyncio
import logging
import sqlite3
import time
from pathlib import Path

from .models import FRAMES

log=logging.getLogger(__name__)
RECENT_FRAMES=('1m','5m','15m')


def gaps(path,now):
    path=Path(path);ranges=[]
    for instrument in ('delta:PAXGUSD','delta:BTCUSD'):
        for frame in RECENT_FRAMES:
            last=None
            if path.is_file():
                with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
                    last=db.execute('SELECT MAX(start_s) FROM candles WHERE instrument=? AND frame=?',(instrument,frame)).fetchone()[0]
            end=(last+FRAMES[frame])*1_000_000 if last is not None else 0
            # The live engine retains 600 native candles. Gaps larger than that
            # cannot be restored by writing its current projection alone.
            if not end or now-end>600*FRAMES[frame]*1_000_000:
                start=max(now//1_000_000-14*86400,end//1_000_000-FRAMES[frame])
                ranges.append((instrument,frame,start,now//1_000_000))
    return ranges


def persist(path,groups,now):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    values=[]
    for instrument,frame,events in groups:
        for e in events:
            c=e.payload
            if not c.complete or c.timeframe!=frame or c.end_us>now or e.received_us>now:continue
            days=45 if frame in RECENT_FRAMES else 400
            if frame!='1d' and c.start_us<now-days*86400_000_000:continue
            values.append((instrument,frame,c.start_us//1_000_000,c.open,c.high,c.low,c.close,c.volume,e.received_us))
    if not values:return dict(state='recording',rows_changed=0)
    with sqlite3.connect(path,timeout=2) as db:
        db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA busy_timeout=2000')
        size=db.execute('PRAGMA page_size').fetchone()[0]
        db.execute('PRAGMA max_page_count='+str(96*1024*1024//size))
        db.execute('PRAGMA journal_size_limit=4194304')
        db.execute('''CREATE TABLE IF NOT EXISTS candles(instrument TEXT,frame TEXT,start_s INTEGER,
            open REAL,high REAL,low REAL,close REAL,volume REAL,received_us INTEGER,
            PRIMARY KEY(instrument,frame,start_s))''')
        for instrument,frame,_ in groups:
            if frame=='1d':continue
            days=45 if frame in RECENT_FRAMES else 400
            db.execute('DELETE FROM candles WHERE instrument=? AND frame=? AND start_s<?',
                (instrument,frame,now//1_000_000-days*86400))
        db.executemany('''INSERT INTO candles VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(instrument,frame,start_s) DO UPDATE SET open=excluded.open,high=excluded.high,
            low=excluded.low,close=excluded.close,volume=excluded.volume,received_us=excluded.received_us
            WHERE excluded.received_us>candles.received_us''',values)
        changed=db.total_changes
    return dict(state='recording',rows_changed=changed,updated_us=now,
        maximum_database_bytes=96*1024*1024,basis='Received complete native candles; no tape or buy/sell reconstruction')


async def maintain(service,runtime):
    """One bounded startup gap fill, then persist changed native projections."""
    if runtime.db_path==':memory:':return
    path=Path(runtime.db_path).parent/'forecast-recent-intervals/history-cache.sqlite3'
    service.paths=(*service.paths[:2],path)
    try:
        ranges=await asyncio.to_thread(gaps,path,service.owner.clock())
    except Exception:
        log.exception('Recent forecast history readiness unavailable; native capture continues')
        ranges=[]
    seen={};await asyncio.sleep(20)
    retry_after=0
    while True:
        if not runtime.offline and not runtime.fatal and not runtime.clock_block():
            if ranges and time.monotonic()>=retry_after:
                from .candle_download import download_candles
                for item in list(ranges):
                    instrument,frame,start,end=item
                    if not runtime.products.get(instrument,{}).get('tick_size'):continue
                    try:
                        await download_candles(path.parent,instrument,[frame],start,end,client=runtime.client,pause=2)
                        ranges.remove(item)
                    except asyncio.CancelledError:raise
                    except Exception:
                        retry_after=time.monotonic()+60
                        log.exception('Recent forecast gap fill delayed; available history remains usable')
                        break
            groups=[];versions={}
            for instrument in ('delta:PAXGUSD','delta:BTCUSD'):
                for frame in FRAMES:
                    key=instrument,frame;version=runtime.engine.series_versions.get(key,0)
                    if version==seen.get(key):continue
                    events=list(runtime.engine.series.get(key,[]))
                    if events:groups.append((instrument,frame,events));versions[key]=version
            if groups:
                try:
                    service.history_health=await asyncio.to_thread(persist,path,groups,service.owner.clock())
                    seen.update(versions)
                except asyncio.CancelledError:raise
                except Exception:
                    service.history_health=dict(state='paused',message='Recent history cache write delayed; existing capture continues.')
                    log.exception('Recent interval history cache paused; native capture continues')
        await asyncio.sleep(30)
