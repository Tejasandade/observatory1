"""Small causal context diagnostics; correlations are not calibrated trade probabilities."""
import math
from datetime import datetime,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError


def correlations(engine, now, frame='1h', window=120):
    series={}
    duration={'5m':300,'1h':3600}[frame]*1_000_000
    for (market,timeframe),events in engine.series.items():
        if timeframe!=frame: continue
        eligible=sorted((e for e in events if e.payload.complete and e.payload.end_us<=now and e.received_us<=now),key=lambda e:e.payload.end_us)[-window-1:]
        returns={}
        for a,b in zip(eligible,eligible[1:]):
            if a.payload.end_us==b.payload.start_us and b.payload.end_us-b.payload.start_us==duration:
                returns[b.payload.end_us]=math.log(b.payload.close/a.payload.close)
        series[market]=returns
    result=[];markets=sorted(series)
    for i,left in enumerate(markets):
        for right in markets[i+1:]:
            times=sorted(set(series[left])&set(series[right]))[-window:]
            row={'left':left,'right':right,'timeframe':frame,'samples':len(times),'correlation':None,'status':'insufficient_data'}
            if len(times)>=30:
                xs=[series[left][t] for t in times];ys=[series[right][t] for t in times]
                x=sum(xs)/len(xs);y=sum(ys)/len(ys)
                den=math.sqrt(sum((v-x)**2 for v in xs)*sum((v-y)**2 for v in ys))
                if den>0:
                    rho=max(-1,min(1,sum((a-x)*(b-y) for a,b in zip(xs,ys))/den))
                    row.update(correlation=round(rho,3),status='stale' if now-times[-1]>duration*2 else 'measured',last_close_us=times[-1],
                               relationship='negative' if rho<-.3 else 'positive' if rho>.3 else 'weak')
            result.append(row)
    return {'pairs':result,'basis':'Pearson correlation of synchronized completed log returns. No price-level correlation, forward leakage, probability uplift or independent confirmation vote.'}


def entry_context(engine,instrument,frame,side,now):
    """Compact evidence captured at admission, without an untested score."""
    frames=[]
    for period in ('5m','15m','1h','4h','1d'):
        rows=engine.features.get((instrument,period),[])
        feature=next((f for f in reversed(rows) if f['available_us']<=now and f['event_us']<=now),None)
        if feature:
            from .models import FRAMES
            current=now-feature['event_us']<=FRAMES[period]*2_000_000
            frames.append({'timeframe':period,'state':feature['interpretation']['state'],
                           'event_us':feature['event_us'],'ready':feature['quality']['ready'] and current,
                           'status':'current' if current else 'stale'})
    source=engine.features.get((instrument,frame),[])
    primary=next((f for f in reversed(source) if f['available_us']<=now and f['event_us']<=now),None)
    observation=primary['observation'] if primary else {}
    from .economic_calendar import view as calendar_view
    calendar=calendar_view(now=now)
    if calendar.get('updated_us',0)>now:
        calendar={'healthy':False,'sources':{},'events':[]}
    calendar_inputs={'observed_us':now,'healthy':calendar.get('healthy',False),
        'sources':{k:{field:v.get(field) for field in ('status','fetched_us','last_success_us')} for k,v in calendar.get('sources',{}).items()},
        'events':[e for e in calendar.get('events',[]) if now-86400e6<=(e.get('end_us') or e['at_us']) and e['at_us']<=now+14*86400e6]}
    from .market_sessions import snapshot as sessions_snapshot
    from .market_news import view as news_view
    from .autonomous import HOLD_BARS
    from .models import FRAMES
    sessions=sessions_snapshot(now);headlines=news_view(now=now)
    higher={'1m':'5m','5m':'15m','15m':'1h','1h':'4h','4h':'1d'}.get(frame)
    context=next((f for f in frames if f['timeframe']==higher),None);notes=[]
    if higher and (not context or not context['ready']):notes.append({'status':'unavailable','text':'Closed '+higher+' direction is unavailable or stale'})
    elif context and context['state']==('directional_down' if side=='long' else 'directional_up'):
        notes.append({'status':'caution','text':'Entry opposes the closed '+higher+' directional context'})
    if not sessions['active']:notes.append({'status':'info','text':'Outside conventional weekday liquidity sessions; crypto can still trade'})
    if not calendar_inputs['healthy']:notes.append({'status':'unavailable','text':'Automatic news-calendar coverage is incomplete; review restricted releases'})
    deadline=now+HOLD_BARS.get(frame,12)*FRAMES.get(frame,300)*1_000_000
    news_windows=[e for e in calendar_inputs['events'] if e['at_us']-5*60e6<=deadline and (e.get('end_us') or e['at_us'])+5*60e6>=now]
    if news_windows:notes.append({'status':'caution','text':'Known scheduled release overlaps the possible holding window: '+news_windows[0]['title']})
    recent=[r for r in headlines['items'] if r['category'] in ('Monetary policy','Economic release')
            and r.get('observed_us',now+1)<=now and 0<=now-r['published_us']<=6*3600e6][:3]
    if recent:notes.append({'status':'caution','text':'Recent official economic/policy release; review its observed reaction and spread'})
    return {'captured_us':now,'frames':frames,'range_to_prior_atr':observation.get('range_to_prior_atr'),
            'body_ratio':observation.get('body_ratio'),'relative_volume':observation.get('relative_volume'),
            'correlations':correlations(engine,now,'1h')['pairs'],'calendar_inputs':calendar_inputs,
            'session_context':sessions,'news_headlines':recent,
            'trade_context':{'notes':notes,'upcoming_known_events':news_windows[:8],'news_source_status':headlines.get('status','unavailable'),
                             'role':'Context review; strategy and per-account news/risk gates remain authoritative. No success probability or automatic directional news trade.'},
            'basis':'Admission-time observations only. Context has no validated probability uplift and does not override strategy/account gates.'}


def parse_calendar(text, now, *, timezone_aliases=None):
    """Import explicit ICS events only; never invent recurring or ambiguous times."""
    if len(text.encode('utf-8'))>700_000: raise ValueError('Calendar exceeds 700 KB')
    text=text.replace('\r\n ','').replace('\r\n\t','')
    rows=[]; event=None
    for line in text.splitlines():
        if line=='BEGIN:VEVENT':event={};continue
        if line=='END:VEVENT' and event is not None:
            if 'RRULE' in event: raise ValueError('Recurring calendars require expanded dated events')
            start=next((k for k in event if k.startswith('DTSTART')),None)
            if not start or 'SUMMARY' not in event: raise ValueError('Calendar event has no explicit time or title')
            value=event[start]
            if value.endswith('Z'):
                date=datetime.strptime(value,'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
            else:
                params=dict(p.split('=',1) for p in start.split(';')[1:] if '=' in p)
                zone=params.get('TZID','').strip('"')
                if not zone or params.get('VALUE')=='DATE':raise ValueError('All-day/floating event times are unsupported; use a timezone or UTC')
                zone=(timezone_aliases or {}).get(zone,zone)
                naive=datetime.strptime(value,'%Y%m%dT%H%M%S')
                try:date=naive.replace(tzinfo=ZoneInfo(zone))
                except ZoneInfoNotFoundError as error:raise ValueError('Unsupported calendar timezone; use an IANA zone or UTC') from error
                if date.utcoffset()!=date.replace(fold=1).utcoffset():raise ValueError('Ambiguous DST event; supply UTC')
                if date.astimezone(timezone.utc).astimezone(ZoneInfo(zone)).replace(tzinfo=None)!=naive:raise ValueError('Nonexistent local event time')
            stamp=int(date.timestamp()*1e6)
            if now-86400e6<=stamp<=now+90*86400e6:
                rows.append({'title':event['SUMMARY'].replace('\\,',',').replace('\\n',' ')[:160],'at_us':stamp,
                             'source':event.get('URL','Imported ICS; verify against the firm calendar')[:500],'instruments':[]})
            event=None;continue
        if event is not None and ':' in line:
            key,value=line.split(':',1);event[key]=value
    if not rows:raise ValueError('No explicitly timed events within the next 90 days')
    if len(rows)>200:raise ValueError('More than 200 events; import a shorter calendar')
    return sorted(rows,key=lambda r:r['at_us'])
