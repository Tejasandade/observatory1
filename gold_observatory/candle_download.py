"""Resumable public OHLC/total-volume downloads, separate from live research.

This compact cache and CSV export contain no inferred trades or buy/sell split.
Successful pages, including empty pages, commit with their checkpoint. Failed
pages never advance it. Rerunning the same range skips completed page requests.
"""
import asyncio
import csv
import hashlib
import json
import os
import sqlite3
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .instruments import INSTRUMENTS
from .models import FRAMES, canonical, now_us
from .providers import DELTA_REST, FeedError, Packet, get_json, normalize


def utc_seconds(value):
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    return int(date.timestamp())


def utc(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def write_csv(connection, path, instrument, frame, start, end):
    columns = ("source", "symbol", "timeframe", "start_utc", "end_utc", "open", "high", "low", "close", "volume", "volume_unit", "downloaded_utc")
    handle, name = tempfile.mkstemp(prefix=path.stem+"-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            rows = connection.execute("SELECT start_s,open,high,low,close,volume,received_us FROM candles WHERE instrument=? AND frame=? AND start_s>=? AND start_s<? ORDER BY start_s", (instrument, frame, start, end))
            for stamp, opening, high, low, close, volume, receipt in rows:
                writer.writerow(("Delta India", INSTRUMENTS[instrument]["symbol"], frame, utc(stamp), utc(stamp+FRAMES[frame]), opening, high, low, close, volume, "contracts" if volume is not None else "", utc(receipt/1_000_000)))
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


async def download_candles(destination, instrument, frames, start, end=None, *, client=None, progress=None, pause=2):
    if instrument not in INSTRUMENTS or INSTRUMENTS[instrument]["source"] != "delta":
        raise ValueError("Bulk candle download currently supports registered Delta markets only")
    if not frames or any(frame not in FRAMES for frame in frames):
        raise ValueError("Choose native candle intervals; seconds/ticks require recorded trades")
    if pause < 2:
        raise ValueError("Download requests must be spaced at least two seconds apart")
    latest = (now_us()-5_000_000)//1_000_000
    end = min(latest, end) if end is not None else latest
    if start <= 0 or start >= end:
        raise ValueError("Start must be a positive UTC timestamp earlier than the closed-data cutoff")
    directory = Path(destination)
    directory.mkdir(parents=True, exist_ok=True)
    database = directory/"history-cache.sqlite3"
    connection = sqlite3.connect(database, timeout=30)
    owned = client is None
    if owned:
        client = httpx.AsyncClient(timeout=30)
    report = {"instrument": instrument, "source": DELTA_REST, "start_utc": utc(start), "end_before_utc": utc(end), "database": str(database.resolve()), "frames": {}, "semantics": "Provider OHLC and total venue contracts; no historical aggressive buy/sell, footprints or synthetic gap fills."}
    next_request = 0.0
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables-{"candles", "pages"}:
            raise ValueError("Download cache must be separate from application/research databases")
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS candles (
                instrument TEXT, frame TEXT, start_s INTEGER, open REAL, high REAL,
                low REAL, close REAL, volume REAL, received_us INTEGER,
                PRIMARY KEY(instrument,frame,start_s));
            CREATE TABLE IF NOT EXISTS pages (
                instrument TEXT, frame TEXT, start_s INTEGER, end_s INTEGER,
                rows INTEGER, received_us INTEGER, sha256 TEXT,
                PRIMARY KEY(instrument,frame,start_s,end_s));
        """)
        for frame in dict.fromkeys(frames):
            duration = FRAMES[frame]
            first, stop = start//duration*duration, end//duration*duration
            downloaded, reused, empty = 0, 0, 0
            for cursor in range(first, stop, 2000*duration):
                if shutil.disk_usage(directory.resolve()).free<512*1024*1024:
                    raise OSError('History download paused: less than 512 MB free. Saved pages remain resumable.')
                page_end = min(stop, cursor+2000*duration)
                saved = connection.execute("SELECT rows FROM pages WHERE instrument=? AND frame=? AND start_s=? AND end_s=?", (instrument,frame,cursor,page_end)).fetchone()
                if saved:
                    reused += 1
                    empty += saved[0] == 0
                    continue
                for attempt in range(3):
                    await asyncio.sleep(max(0, next_request-asyncio.get_running_loop().time()))
                    next_request = asyncio.get_running_loop().time()+pause
                    try:
                        # Avoid an inclusive end producing 2,001 interval starts
                        # and losing the first candle to the provider's row cap.
                        body = await get_json(client, DELTA_REST+"/history/candles", {"symbol": INSTRUMENTS[instrument]["symbol"], "resolution": frame, "start": cursor, "end": page_end-1})
                        break
                    except (FeedError, httpx.HTTPError) as error:
                        if attempt == 2:
                            raise
                        delay = max(pause, getattr(error, "delay", 5)*(attempt+1))
                        next_request = asyncio.get_running_loop().time()+delay
                        if progress:
                            progress({"frame":frame,"status":"retry","start_utc":utc(cursor),"retry_in_seconds":delay})
                receipt = now_us()
                events = normalize(Packet("delta", "candles:"+frame, body, receipt, historical=True, instrument=instrument))
                candles = {e.payload.start_us//1_000_000:e.payload for e in events if cursor*1_000_000 <= e.payload.start_us < page_end*1_000_000}
                with connection:
                    connection.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?,?,?)", [(instrument, frame, stamp, c.open, c.high, c.low, c.close, c.volume, receipt) for stamp,c in candles.items()])
                    connection.execute("INSERT OR REPLACE INTO pages VALUES (?,?,?,?,?,?,?)", (instrument,frame,cursor,page_end,len(candles),receipt,hashlib.sha256(canonical(body).encode()).hexdigest()))
                downloaded += 1
                empty += not candles
                if progress:
                    progress({"frame":frame,"status":"saved","end_before_utc":utc(page_end),"rows":len(candles),"pages_downloaded":downloaded})
            csv_path = directory/(INSTRUMENTS[instrument]["symbol"]+"-"+frame+".csv")
            write_csv(connection,csv_path,instrument,frame,first,stop)
            count, earliest, last = connection.execute("SELECT COUNT(*),MIN(start_s),MAX(start_s) FROM candles WHERE instrument=? AND frame=? AND start_s>=? AND start_s<?", (instrument,frame,first,stop)).fetchone()
            report["frames"][frame] = {"rows":count,"first_utc":utc(earliest) if earliest is not None else None,"last_utc":utc(last) if last is not None else None,"requested_slots":(stop-first)//duration,"missing_slots":(stop-first)//duration-count,"pages_downloaded":downloaded,"pages_reused":reused,"empty_pages":empty,"csv":str(csv_path.resolve())}
        report["status"] = "requested_range_downloaded"
        report["coverage_note"] = "Missing slots can include pre-listing time, inactive intervals and provider gaps. Successful API requests do not establish a complete exchange trade tape. Cache serves read-only chart history and CSV exports; downloaded bars are never admitted to live decisions."
        name = directory/(INSTRUMENTS[instrument]["symbol"]+"-manifest.json")
        name.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
    finally:
        connection.close()
        if owned:
            await client.aclose()
