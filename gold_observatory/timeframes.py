"""Calendar-aware chart intervals, separate from the six native capture feeds."""
from datetime import datetime, timedelta, timezone

VERSION = "resample-v2"
BROKER_CALENDAR_FRAMES = ('1w', '1M')


def base_frame(instrument, frame):
    if instrument.startswith('mt5:'):
        if frame in BROKER_CALENDAR_FRAMES:
            return frame
        if frame.endswith('M'):
            return '1M'
    return VIEW_FRAMES[frame][1]
VIEW_FRAMES = {
    "1m": (60,"1m"), "2m": (120,"1m"), "3m": (180,"1m"), "5m": (300,"5m"),
    "10m": (600,"5m"), "15m": (900,"15m"), "30m": (1800,"15m"), "45m": (2700,"15m"),
    "1h": (3600,"1h"), "2h": (7200,"1h"), "3h": (10800,"1h"), "4h": (14400,"4h"),
    "6h": (21600,"1h"), "8h": (28800,"4h"), "12h": (43200,"4h"),
    "1d": (86400,"1d"), "2d": (172800,"1d"), "3d": (259200,"1d"),
    "1w": (604800,"1d"), "1M": (None,"1d"), "3M": (None,"1d"),
    "6M": (None,"1d"), "12M": (None,"1d"),
}
# Chart-only intervals. Capture and entry rules retain their native timeframes.
for minute in range(1,60):
    seconds=minute*60
    VIEW_FRAMES.setdefault(f'{minute}m',(seconds,next(f for f in ('15m','5m','1m') if seconds%{'15m':900,'5m':300,'1m':60}[f]==0)))
for hour in range(1,24):
    VIEW_FRAMES.setdefault(f'{hour}h',(hour*3600,'4h' if hour%4==0 else '1h'))
for day in range(1,7):
    VIEW_FRAMES.setdefault(f'{day}d',(day*86400,'1d'))
for month in range(1,13):
    VIEW_FRAMES.setdefault(f'{month}M',(None,'1d'))


def bounds(timestamp_us, frame):
    seconds, _ = VIEW_FRAMES[frame]
    if frame == "1w":
        dt = datetime.fromtimestamp(timestamp_us/1e6, timezone.utc)
        start = dt.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=dt.weekday())
        return int(start.timestamp())*1_000_000, int((start+timedelta(days=7)).timestamp())*1_000_000
    if seconds is not None:
        length = seconds*1_000_000
        start = timestamp_us//length*length
        return start, start+length
    months = int(frame[:-1])
    dt = datetime.fromtimestamp(timestamp_us/1e6, timezone.utc)
    # Keep non-divisor intervals (e.g. 5M) contiguous across year boundaries.
    index=(dt.year-1970)*12+dt.month-1
    first=index//months*months
    start = datetime(1970+first//12,first%12+1,1,tzinfo=timezone.utc)
    last=first+months
    end = datetime(1970+last//12,last%12+1,1,tzinfo=timezone.utc)
    return int(start.timestamp())*1_000_000, int(end.timestamp())*1_000_000


def broker_bounds(timestamp_us, frame):
    """Pinned XM calendar: observed W1 starts Sunday in raw broker time.

    This is not a general MT5 timezone/session assertion. Other broker adapters
    must verify their own native calendars before adopting this mapping.
    """
    if frame=='1w':
        day=86_400_000_000
        start,end=bounds(timestamp_us+day,frame)
        return start-day,end-day
    return bounds(timestamp_us,frame)


def aggregate(rows, frame, base_override=None):
    """Aggregate validated bars only when the entire target interval is present.

    Works for price candles and provider OI bars. Missing data is never filled.
    Volume is additive; open interest is a stock and uses OHLC, never a sum.
    """
    base = base_override or VIEW_FRAMES[frame][1]
    if frame == base:
        return rows, 0
    groups = {}
    for row in rows:
        shift = row.get('clock_offset_s',0)*1_000_000 if row.get('interval_basis')=='broker_session_estimate' else 0
        start,end = bounds(row["start_us"]+shift,frame)
        start,end = start-shift,end-shift
        groups.setdefault((start,end),[]).append(row)
    result, omitted = [], 0
    for (start,end), items in sorted(groups.items()):
        items.sort(key=lambda x:x["start_us"])
        if items[0]["start_us"]!=start or items[-1]["end_us"]!=end or any(a["end_us"]!=b["start_us"] for a,b in zip(items,items[1:])):
            omitted += 1
            continue
        volume = sum(x["volume"] for x in items) if all(x.get("volume") is not None for x in items) else None
        combined = {**items[-1], "timeframe":frame,"start_us":start,"end_us":end,
                       "open":items[0]["open"],"high":max(x["high"] for x in items),
                       "low":min(x["low"] for x in items),"close":items[-1]["close"],
                       "volume":volume,"received_us":max(x.get("received_us",0) for x in items),
                       "source_event_ids":[i for x in items for i in x.get("source_event_ids",[])],
                       "historical":any(x.get("historical",False) for x in items)}
        if "id" in combined:
            from .models import digest
            combined["source_event_ids"] = [x["id"] for x in items]
            combined["id"] = digest({k:v for k,v in combined.items() if k not in ("id","received_us","historical")})
        result.append(combined)
    return result, omitted


def chart_view(engine, instrument, frame):
    from .features import analyze
    from .models import Candle, Event, digest
    base = base_frame(instrument,frame)
    events = engine.series.get((instrument,base),[])
    if frame == base:
        return events, engine.features.get((instrument,base),[]), {"derived":False,"base":base,"omitted_intervals":0,"version":VERSION}
    rows = [{**e.payload.model_dump(),"received_us":e.received_us,"source_event_ids":[e.identity()],"historical":e.historical} for e in events]
    rows,omitted = aggregate(rows,frame,base_override=base)
    view_events, features = [], []
    for row in rows:
        # Internal view objects are derived from already validated native candles;
        # provider admission remains restricted to the native capture intervals.
        body = {k:v for k,v in row.items() if k in Candle.model_fields}
        candle = Candle.model_construct(**body)
        event = Event.model_construct(instrument=instrument,event_us=candle.end_us,received_us=row["received_us"],channel=f"view:{frame}",historical=row["historical"],payload=candle)
        view_events.append(event)
        feature = analyze(view_events[-21:])
        feature["view_provenance"] = {"version":VERSION,"base_timeframe":base,
                                      "source_event_ids":[i for r in rows[max(0,len(view_events)-21):len(view_events)] for i in r["source_event_ids"]]}
        feature.pop("id")
        feature["id"] = digest(feature)
        features.append(feature)
    return view_events,features,{"derived":True,"base":base,"omitted_intervals":omitted,"version":VERSION}
