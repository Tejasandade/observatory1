"""Bounded read-only chart pages. Never feeds imported bars into live decisions."""
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from .features import analyze
from .models import Event, Candle, FRAMES, now_us
from .instruments import INSTRUMENTS
from .timeframes import VIEW_FRAMES, bounds, broker_bounds, chart_view, aggregate, base_frame


def read_count(instrument, frame, limit):
    """Calendar charts need years of daily inputs, not 600 recent minutes."""
    base=base_frame(instrument,frame)
    seconds=VIEW_FRAMES[frame][0] or int(frame[:-1])*31*86400
    base_seconds=VIEW_FRAMES[base][0] or 31*86400
    return 2000 if frame.endswith('M') or frame=='1w' else min(740,limit*max(1,seconds//base_seconds)+21)


def calendar_candles(rows, frame, now):
    """Visual summaries of available inputs. Partial coverage is explicit.

    Kept outside chart_view/MarketEngine: a session gap or listing-year edge
    must not manufacture a confirmed analytical candle.
    """
    groups={}
    for e in rows:
        p=e.payload.model_dump()
        shift=p.get('clock_offset_s',0)*1_000_000 if p.get('interval_basis')=='broker_session_estimate' else 0
        start,end=bounds(p['start_us']+shift,frame)
        groups.setdefault((start-shift,end-shift),[]).append(p)
    result=[]
    for (start,end),items in sorted(groups.items()):
        items.sort(key=lambda x:x['start_us'])
        full=items[0]['start_us']==start and items[-1]['end_us']==end and all(a['end_us']==b['start_us'] for a,b in zip(items,items[1:]))
        result.append({**items[-1],'timeframe':frame,'start_us':start,'end_us':end,
            'open':items[0]['open'],'high':max(x['high'] for x in items),'low':min(x['low'] for x in items),
            'close':items[-1]['close'],'volume':sum(x['volume'] for x in items) if all(x.get('volume') is not None for x in items) else None,
            'complete':end<=now,'chart_preview':end>now,'coverage_complete':full,
            'coverage_start_us':items[0]['start_us'],'coverage_end_us':items[-1]['end_us'],
            'constituent_count':len(items),'chart_only':True,
            'coverage_note':'Available native candles only; incomplete periods/session gaps are not filled. Not admitted to research decisions.'})
    return result


def archive_page(database, instrument, base, before, count):
    path=Path(database)
    if not path.is_file():
        return []
    with sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro',uri=True,timeout=2) as db:
        db.execute('PRAGMA query_only=ON')
        # Latest stored revision, not the revision known at an old decision time.
        rows=db.execute("""SELECT e.body FROM events e WHERE e.instrument=?
            AND e.kind='candle' AND json_extract(e.body,'$.payload.timeframe')=? AND e.event_us<=?
            AND e.seq=(SELECT MAX(n.seq) FROM events n WHERE n.instrument=e.instrument
                AND n.kind='candle' AND n.event_us=e.event_us
                AND json_extract(n.body,'$.payload.timeframe')=?)
            ORDER BY e.event_us DESC LIMIT ?""",(instrument,base,before,base,count))
        return [Event.model_validate_json(row[0]) for row in rows]


def download_cache_page(database,instrument,base,before,count):
    """Read compact downloaded totals without admitting them to live decisions."""
    path=Path(database)
    if not path.is_file() or base not in FRAMES or not instrument.startswith('delta:'):
        return []
    duration=FRAMES[base]*1_000_000
    with sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro',uri=True,timeout=2) as db:
        db.execute('PRAGMA query_only=ON')
        rows=db.execute('SELECT start_s,open,high,low,close,volume,received_us FROM candles WHERE instrument=? AND frame=? AND start_s<=? ORDER BY start_s DESC LIMIT ?', (instrument,base,(before-duration)//1_000_000,count)).fetchall()
    return [Event(instrument=instrument,event_us=stamp*1_000_000+duration,received_us=receipt,
        channel='candles:'+base,historical=True,payload=Candle(timeframe=base,start_us=stamp*1_000_000,
        end_us=stamp*1_000_000+duration,open=o,high=h,low=l,close=c,volume=v,
        volume_unit='contracts' if v is not None else None,complete=True,price_basis='venue_trades'))
        for stamp,o,h,l,c,v,receipt in rows]


def history_page(databases,instrument,frame,before=0,around=0,limit=300,download_cache=None):
    base=base_frame(instrument,frame)
    now=now_us()
    cutoff=min(before or now,now)
    if around:
        shift=10_800_000_000 if instrument.startswith('mt5:') else 0
        period=(broker_bounds if shift else bounds)(around+shift,frame)
        cutoff=min(period[1]-shift,now)
    # Bound native reads even for annual/monthly aggregation. No full-DB replay.
    seconds=VIEW_FRAMES[frame][0] or int(frame[:-1])*31*86400
    base_seconds=VIEW_FRAMES[base][0] or 31*86400
    native_count=read_count(instrument,frame,limit)
    events,sources={},[]
    cached_keys=set()
    if download_cache:
        cached=download_cache_page(download_cache,instrument,base,cutoff,native_count)
        if cached:sources.append('downloaded candle cache')
        for e in cached:
            events[e.payload.start_us]=e
            cached_keys.add(e.payload.start_us)
    for label,path in databases:
        rows=archive_page(path,instrument,base,cutoff,native_count)
        if rows:sources.append(label)
        for e in rows:
            old=events.get(e.payload.start_us)
            if old is None or e.payload.start_us in cached_keys or (e.received_us,e.ingest_revision)>(old.received_us,old.ingest_revision):
                events[e.payload.start_us]=e
                cached_keys.discard(e.payload.start_us)
    rows=sorted(events.values(),key=lambda e:e.payload.start_us)[-native_count:]
    key=(instrument,base)
    projection=SimpleNamespace(series={key:rows},features={key:[analyze(rows[max(0,i-20):i+1]) for i in range(len(rows))]})
    bars,features,coverage=chart_view(projection,instrument,frame)
    bars,features=bars[-limit:],features[-limit:]
    candles=[e.payload.model_dump() for e in bars]
    if frame!=base and (frame.endswith('M') or frame=='1w'):
        candles=calendar_candles(rows,frame,now)[-limit:]
        # Visual summaries are not substitutes for confirmed feature revisions.
        features=[]
        coverage={**coverage,'partial_periods':sum(not c['coverage_complete'] for c in candles),'chart_only':True}
    oi=[]
    if bars and INSTRUMENTS[instrument]["capabilities"]["open_interest"]:
        path=Path(databases[0][1])
        if path.is_file():
            with sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro',uri=True,timeout=2) as db:
                import json
                columns={x[1] for x in db.execute('PRAGMA table_info(open_interest)')}
                market_col="instrument" if "instrument" in columns else "json_extract(body,'$.instrument')"
                # Indexed in migrated journals; old read-only archives need no rewrite.
                o_market="o.instrument" if market_col=="instrument" else "json_extract(o.body,'$.instrument')"
                n_market="n.instrument" if market_col=="instrument" else "json_extract(n.body,'$.instrument')"
                oi=[json.loads(x[0]) for x in db.execute(f"""SELECT o.body FROM open_interest o WHERE {o_market}=? AND o.timeframe=? AND o.start_us>=? AND o.start_us<?
                    AND o.seq=(SELECT MAX(n.seq) FROM open_interest n WHERE {n_market}={o_market} AND n.timeframe=o.timeframe AND n.start_us=o.start_us)
                    ORDER BY o.start_us LIMIT 740""",(instrument,base,bars[0].payload.start_us,bars[-1].payload.end_us))]
            oi,_=aggregate(oi,frame)
    return {'instrument':instrument,'timeframe':frame,'candles':candles,
            'features':features,'open_interest':oi,'next_before':candles[0]['start_us'] if candles else rows[0].payload.start_us if rows else None,
            'sources':sources,'view':coverage,'native_rows_read':len(rows),
            'page_limit':limit,'browser_window_limit':10000,
            'history_basis':'Latest stored revisions. Historical browsing is not point-in-time replay. Missing intervals are not filled.'}
