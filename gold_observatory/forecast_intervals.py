"""Bounded, on-demand forecasts for every clock/calendar chart interval.

Native model contracts stay unchanged. Derived intervals use their own model
version, complete source periods and real calendar boundaries. Missing history
is a readiness result, never a synthetic prediction.
"""
from __future__ import annotations

import asyncio
import copy
import logging
import math
import sqlite3
import time
from collections import OrderedDict
from pathlib import Path

from .models import FRAMES, digest
from .timeframes import VIEW_FRAMES, aggregate, bounds

log = logging.getLogger(__name__)
VERSION = 'multiscale-interval-v2'
MINIMUM_BARS = 165
MAXIMUM_BASE_ROWS = 60_000
DEFAULT_COMPARE = ('1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '12h', '1d', '1w', '1M')
HISTORY = (Path('data/candle-downloads/history-cache.sqlite3'),
           Path('data/forecast-minute-evaluation-20261021/history-cache.sqlite3'),
           Path('data/forecast-recent-intervals/history-cache.sqlite3'))


def period(frame, now):
    start, end = bounds(now, frame)
    next_start, next_end = bounds(end, frame)
    return dict(start_us=start, end_us=end, next_start_us=next_start, next_end_us=next_end)


def horizon(frame, start, count=6):
    result = []
    for _ in range(count):
        a, b = bounds(start, frame)
        if a != start:
            raise ValueError('Forecast origin is not an interval boundary')
        result.append((a, b)); start = b
    return result


def native_limit(frame):
    seconds, base = VIEW_FRAMES[frame]
    estimate = seconds or int(frame[:-1]) * 31 * 86400
    return min(MAXIMUM_BASE_ROWS, math.ceil(600 * estimate / FRAMES[base]) + 4)


def read_rows(paths, instrument, base, now, limit):
    """Indexed compact-cache reads only; never scan the event or raw tape DB."""
    result = {}
    duration = FRAMES[base] * 1_000_000
    for path in paths:
        path = Path(path)
        if not path.is_file():
            continue
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=2) as db:
            db.execute('PRAGMA query_only=ON')
            found = db.execute('''SELECT start_s,open,high,low,close,volume,received_us
                FROM candles WHERE instrument=? AND frame=? AND start_s<=? AND received_us<=?
                ORDER BY start_s DESC LIMIT ?''',
                (instrument, base, (now-duration)//1_000_000, now, limit)).fetchall()
        for stamp, o, hi, lo, c, volume, receipt in found:
            row = dict(timeframe=base, start_us=stamp*1_000_000,
                end_us=stamp*1_000_000+duration, open=o, high=hi, low=lo, close=c,
                volume=volume, volume_unit='contracts' if volume is not None else None,
                complete=True, price_basis='venue_trades', received_us=receipt)
            if receipt >= result.get(row['start_us'], {}).get('received_us', 0):
                result[row['start_us']] = row
    return result


def cache_stamp(paths):
    # A newly downloaded history page must wake an insufficient-history result
    # even when no new native candle has closed yet.
    return tuple((str(p),p.stat().st_mtime_ns,p.stat().st_size)
        for path in paths for p in (Path(path),Path(str(path)+'-wal')) if p.is_file())


def collect_rows(paths, events, instrument, frame, now):
    from .forecast import clean_bars
    base = VIEW_FRAMES[frame][1]
    limit = native_limit(frame)
    merged = read_rows(paths, instrument, base, now, limit)
    for event in events:
        row = {**event.payload.model_dump(), 'received_us': event.received_us,
               'event_id': event.identity()}
        if row['end_us'] <= now and row['received_us'] <= now and row['received_us'] >= merged.get(row['start_us'], {}).get('received_us', 0):
            merged[row['start_us']] = row
    valid = []
    duration = FRAMES[base]*1_000_000
    for row in sorted(merged.values(), key=lambda r:r['start_us'])[-limit:]:
        if (row.get('complete') and row['timeframe']==base and row['end_us']-row['start_us']==duration
            and row['start_us']%duration==0 and row['received_us']<=now
            and all(math.isfinite(row[k]) and row[k]>0 for k in ('open','high','low','close'))
            and row['low']<=min(row['open'],row['close'])<=max(row['open'],row['close'])<=row['high']):
            row['source_event_ids']=[row.get('event_id') or digest(row)]
            valid.append(row)
    rows, omitted = aggregate(valid, frame, base_override=base)
    compact = []
    for row in rows[-600:]:
        row = dict(row)
        row['event_id']=digest([VERSION,frame,row.pop('source_event_ids',[]),row['start_us'],row['end_us']])
        compact.append(row)
    return clean_bars(compact, now), dict(base_timeframe=base, native_rows=len(valid),
        omitted_incomplete_periods=omitted, read_limit=limit,
        basis='Complete native candles from compact downloaded caches and current received candles; latest available revisions, no gap filling.')


def forecast_interval(rows, instrument, frame, now, tick, provenance=None):
    from .forecast import MARKETS, PARAMETERS, clean_bars, projection, states
    common=dict(instrument=instrument,timeframe=frame,server_us=now,
                execution_eligible=False,model_version=VERSION)
    if instrument not in MARKETS or frame not in VIEW_FRAMES:
        return {**common,'status':'unsupported','message':'Choose a Delta PAXG/BTC clock or calendar interval.'}
    window=period(frame,now); common['period']=window
    clean=clean_bars([r for r in rows if r.get('timeframe')==frame
        and bounds(r['start_us'],frame)==(r['start_us'],r['end_us'])],now)
    common['readiness']=dict(available_bars=len(clean),minimum_bars=MINIMUM_BARS,
        basis='At least 24 separated six-bar examples, each with contiguous 21-bar context; gaps can require more history.')
    if not tick or not math.isfinite(tick) or tick<=0:
        return {**common,'status':'blocked','message':'Waiting for a verified venue tick size.'}
    if not clean or clean[-1]['end_us']!=window['start_us']:
        return {**common,'status':'warming_up' if not clean else 'input_stale',
            'message':f"Need a complete {frame} period ending at the current calendar boundary; {len(clean)} complete bars available."}
    from .multiscale_forecast import project
    projected=project(clean,states(clean),len(clean)-1,tick)
    if not projected:
        return {**common,'status':'insufficient_history',
            'message':f"{len(clean)} complete {frame} bars available. Need at least {MINIMUM_BARS} bars and 24 separated contiguous examples; more history is required."}
    intervals=horizon(frame,window['start_us'])
    for point,(a,b) in zip(projected['points'],intervals):
        point.update(start_us=a,end_us=b,unopened_at_issue=point['step']>=2)
    for scenario in projected['scenarios']:
        for point,(a,b) in zip(scenario['points'],intervals):
            point.update(start_us=a,end_us=b)
    body={**common,**projected,'status':'experimental','issued_us':now,
        'origin_end_us':window['start_us'],'valid_until_us':intervals[-1][1],
        'first_unopened_step':2,'reference_close':clean[-1]['close'],'tick_size':tick,
        'parameters':PARAMETERS,'input_hash':digest(clean),'input_count':len(clean),
        'input_first_us':clean[0]['start_us'],'input_last_received_us':max(r.get('received_us',0) for r in clean),
        'input_tail_event_ids':[r.get('event_id') for r in clean[-21:]],
        'price_basis':clean[-1]['price_basis'],'provenance':provenance or {},
        'validation_status':'experimental_not_calibrated','scored_steps':[2,3,6],
        'basis':'Calendar-aligned multiscale path estimates. Context selection uses earlier outcomes for this same asset and interval. No combined timeframe probability or validated trading advantage.'}
    body['id']=digest([VERSION,instrument,frame,window['start_us']])
    return body


def compact_record(record):
    keys=('id','status','message','instrument','timeframe','model_version','issued_us',
          'origin_end_us','valid_until_us','input_last_received_us','first_unopened_step',
          'reference_close','server_us','readiness','period','market_context','context_selection')
    result={k:record[k] for k in keys if k in record}
    result['points']=[{k:p[k] for k in ('step','start_us','end_us','unopened_at_issue',
        'candle_probabilities','candle_evidence','candle_research_gate_passed',
        'lower','upper','probabilities') if k in p} for p in record.get('points',[])
        if p['step'] in (record.get('first_unopened_step'),6)]
    return result


class IntervalForecasts:
    def __init__(self, owner, paths=HISTORY):
        self.owner=owner;self.paths=paths;self.requests=OrderedDict();self.cache=OrderedDict()
        self.seen={};self.retry={};self.contexts={};self.next_due={}
        self.history_health={'state':'starting'}

    def touch(self,instrument,frame):
        from .forecast import MARKETS
        if instrument not in MARKETS or frame not in VIEW_FRAMES or frame in FRAMES:return
        self.requests[(instrument,frame)]=time.monotonic();self.requests.move_to_end((instrument,frame))
        while len(self.requests)>24:self.requests.popitem(last=False)

    def snapshot(self,instrument,frame):
        now=self.owner.clock()
        value=copy.deepcopy(self.cache.get((instrument,frame),dict(status='queued',
            message='Preparing this interval in the background; live capture continues.',
            instrument=instrument,timeframe=frame,execution_eligible=False)))
        value['server_us']=now
        if value.get('origin_end_us') and value['origin_end_us']!=bounds(now,frame)[0]:
            value.update(status='input_stale',message='Waiting for the newly completed interval. Previous issue stays in the record.')
        return value

    async def run_once(self,runtime):
        active=[key for key,t in self.requests.items() if time.monotonic()-t<180]
        computed=0
        for instrument,frame in active:
            key=instrument,frame; now=self.owner.clock();base=VIEW_FRAMES[frame][1]
            events=list(runtime.engine.series.get((instrument,base),[]))
            tick=float(runtime.products.get(instrument,{}).get('tick_size') or 0)
            identity=(bounds(now,frame)[0],runtime.engine.series_versions.get((instrument,base),0),tick,cache_stamp(self.paths))
            if time.monotonic()<self.retry.get(key,0):continue
            if self.seen.get(key)==identity and now<self.next_due.get(key,float('inf')):continue
            try:
                rows,source=await asyncio.to_thread(collect_rows,self.paths,events,instrument,frame,now)
                value=await asyncio.to_thread(forecast_interval,rows,instrument,frame,now,tick,source)
                for old in self.owner.journal.pending(instrument,frame):
                    if old['model_version'] not in (VERSION,'analog-interval-v1'):continue
                    done=self.owner.journal.target_steps(old['id'])
                    mode='after_restart_reconstruction' if old['issued_us']<self.owner.started_us else 'later_recorded_closed_candles'
                    for point in old['points']:
                        if point['step'] in (2,3,6) and point['step'] not in done and now>=point['end_us']+30_000_000:
                            self.owner.journal.resolve_target(old,point,rows,now,mode)
                    if now>=old['valid_until_us']+30_000_000:
                        from .forecast import scores
                        self.owner.journal.resolve(old,{**scores(old,rows),'observation_mode':mode},now)
                if value.get('id'):
                    calculated_hash=value['input_hash']
                    value=self.owner.journal.save(value)
                    if not frame.endswith('M') and value['input_hash']==calculated_hash:
                        from .live_forecast import prepare
                        self.contexts[key]=await asyncio.to_thread(prepare,rows,value,now)
                    else:self.contexts.pop(key,None)
                self.cache[key]=value;self.cache.move_to_end(key);self.seen[key]=identity
                self.owner.target_quality[key]=self.owner.journal.target_summary(instrument,frame)
                due=[]
                for old in self.owner.journal.pending(instrument,frame):
                    done=self.owner.journal.target_steps(old['id'])
                    due.extend(p['end_us']+30_000_000 for p in old['points'] if p['step'] in (2,3,6)
                        and p['step'] not in done and p['end_us']+30_000_000>now)
                    if old['valid_until_us']+30_000_000>now:due.append(old['valid_until_us']+30_000_000)
                self.next_due[key]=min(due,default=float('inf'))
                self.retry[key]=time.monotonic()+10
                while len(self.cache)>32:
                    expired,_=self.cache.popitem(last=False)
                    self.contexts.pop(expired,None);self.seen.pop(expired,None)
            except asyncio.CancelledError:raise
            except Exception:
                log.exception('Derived forecast failed for %s %s; native capture continues',instrument,frame)
                self.cache[key]=dict(status='error',message='Interval forecast delayed; retrying automatically.',execution_eligible=False)
                self.retry[key]=time.monotonic()+30
            computed+=1
            if computed>=2:break

    def comparison(self,instrument,frames):
        now=self.owner.clock();items=[]
        for frame in frames:
            self.touch(instrument,frame)
            value=self.owner.snapshot(instrument,frame)
            entry=dict(timeframe=frame,period=period(frame,now),forecast=compact_record(value),
                research=compact_record(self.owner.research.snapshot(instrument,frame,now)),
                forward_quality=self.owner.forward_quality(instrument,frame))
            if frame=='5m':
                entry['minute_model']=self.owner.minute_model.snapshot(instrument,frame,now)
                entry['flow_model']=self.owner.flow_model.snapshot(instrument,frame,now)
                entry['joint_model']=self.owner.joint_model.snapshot(instrument,frame,now)
            items.append(entry)
        return dict(items=items,server_us=now,
            history_cache=copy.deepcopy(self.history_health),
            basis='Each row predicts its own next unopened candle. Rows share price data; alignment is descriptive, not an independent vote or combined probability.',
            catalog=[dict(timeframe=f,native=f in FRAMES,calendar=f.endswith('M') or f=='1w',
                state=self.owner.snapshot(instrument,f).get('status')) for f in VIEW_FRAMES],
            execution_eligible=False)
