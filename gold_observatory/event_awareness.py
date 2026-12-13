"""Official scheduled-event awareness; no surprise model or inferred release."""
import asyncio
import calendar
from datetime import datetime,timezone
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import tempfile
import urllib.request
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .models import digest,now_us
from .economic_calendar import view as official_view
from .signal_intelligence import parse_calendar

VERSION='event-awareness-v1'
PATH=Path(__file__).resolve().parents[1]/'data/event-awareness.json'
SOURCES={'bea':'https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics',
         'ism':'https://www.ismworld.org/supply-management-news-and-reports/reports/rob-report-calendar'}
ALLOWED=('www.bea.gov','www.ismworld.org','www.bls.gov','www.federalreserve.gov')


class Tables(HTMLParser):
    def __init__(self):
        super().__init__();self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row=[]
        if tag in ('td','th') and self.row is not None:self.cell=[]
    def handle_data(self,text):
        if self.cell is not None:self.cell.append(text)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(' '.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None:
            self.rows.append(self.row);self.row=None


def ism_events(text,now):
    parser=Tables();parser.feed(text);events=[]
    for row in parser.rows:
        if len(row)!=3:continue
        match=re.fullmatch(r'([A-Za-z]+) (20\d\d)',row[0])
        if not match:continue
        month=next((i for i,n in enumerate(calendar.month_name) if n.lower()==match[1].lower()),None)
        if not month:continue
        for title,value in zip(('ISM Manufacturing PMI · scheduled release','ISM Services PMI · scheduled release'),row[1:]):
            day=re.fullmatch(r'(\d{1,2})(?:\s*\*+)?',value)
            if not day:continue
            stamp=int(datetime(int(match[2]),month,int(day[1]),10,tzinfo=ZoneInfo('America/New_York')).timestamp()*1e6)
            if now-86400e6<=stamp<=now+90*86400e6:
                events.append({'title':title,'at_us':stamp,'source':SOURCES['ism'],'provider':'ism','instruments':[],
                               'precision':'scheduled_time','time_basis':'Publisher 10:00 Eastern release convention; no holiday/date extrapolation.'})
    if not events:raise ValueError('No explicit current ISM dates parsed')
    return events


def load(path=PATH):
    try:
        path=Path(path)
        if path.stat().st_size>200000:raise ValueError()
        body=json.loads(path.read_text(encoding='utf-8'))
        numeric=lambda x:type(x) in (int,float) and math.isfinite(x) and 0<=x<1e18
        if not isinstance(body,dict) or body.get('version')!=VERSION or not isinstance(body.get('events'),list) or len(body['events'])>250:raise ValueError()
        if not numeric(body.get('updated_us')) or not isinstance(body.get('sources'),dict):raise ValueError()
        for key,source in body['sources'].items():
            if key not in SOURCES or not isinstance(source,dict) or source.get('status') not in ('current','stale','unavailable'):raise ValueError()
            if source['status']=='current' and not numeric(source.get('fetched_us')):raise ValueError()
        for row in body['events']:
            if not isinstance(row,dict):raise ValueError()
            if row.get('provider') not in SOURCES or row.get('source')!=SOURCES[row['provider']]:raise ValueError()
            if not numeric(row.get('at_us')) or ('end_us' in row and (not numeric(row['end_us']) or row['end_us']<row['at_us'])):raise ValueError()
            if not isinstance(row.get('title'),str) or len(row['title'])>400:raise ValueError()
        return body
    except (OSError,ValueError,TypeError,KeyError):return {'sources':{},'events':[]}


def fetch(url):
    request=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; CandlexCalendar/1.0)','Accept':'text/calendar,text/html'})
    with urllib.request.urlopen(request,timeout=12) as response:
        if urlsplit(response.geturl()).hostname not in ALLOWED:raise ValueError('Unexpected publisher redirect')
        raw=response.read(1000001)
        if len(raw)>1000000:raise ValueError('Publisher response exceeds size budget')
        return raw.decode('utf-8-sig')


def refresh(path=PATH,fetcher=fetch,now=None):
    fixed=now is not None;stamp=now if fixed else now_us();old=load(path);sources={};events=[]
    for key,url in SOURCES.items():
        try:
            text=fetcher(url);observed=stamp if fixed else now_us()
            unfolded=text.replace('\r\n','\n').replace('\n ','').replace('\n\t','')
            rows=parse_calendar(unfolded,observed) if key=='bea' else ism_events(text,observed)
            for row in rows:row.update(provider=key,source=url,observed_us=observed)
            sources[key]={'status':'current','fetched_us':observed,'url':url,'content_hash':digest(text)};events.extend(rows)
        except Exception as error:
            sources[key]={'status':'unavailable','attempt_us':stamp,'url':url,'error':type(error).__name__}
            events.extend(r for r in old.get('events',[]) if r.get('provider')==key and r.get('at_us',0)>=stamp-86400e6)
    body={'version':VERSION,'updated_us':stamp if fixed else now_us(),'sources':sources,'events':sorted(events,key=lambda e:e['at_us'])[:250]}
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);fd,name=tempfile.mkstemp(dir=path.parent,prefix='awareness-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(body,stream,allow_nan=False)
        Path(name).replace(path)
    finally:Path(name).unlink(missing_ok=True)
    return body


def calendar_view(now=None,path=PATH,base=None):
    now=now if now is not None else now_us();body=official_view(now=now) if base is None else base
    extra=load(path);sources=dict(body.get('sources',{}))
    for key in SOURCES:
        row=dict(extra.get('sources',{}).get(key,{'status':'unavailable','url':SOURCES[key]}))
        if row['status']=='current' and not 0<=now-row.get('fetched_us',0)<=86400e6:row['status']='stale'
        sources[key]=row
    events=body.get('events',[])+extra.get('events',[])
    events=[dict(r) for r in events if now-86400e6<=(r.get('end_us') or r['at_us']) and r['at_us']<=now+90*86400e6]
    for event in events:
        event['schedule_current']=sources.get(event.get('provider'),{}).get('status')=='current'
        event['id']=digest([event.get('provider'),event['title'],event['at_us'],event.get('end_us')])
    return {**body,'sources':sources,'events':sorted(events,key=lambda e:e['at_us']),
            'healthy':bool(sources) and all(s.get('status')=='current' for s in sources.values()),
            'coverage':'Partial schedules: BLS, FOMC dates, BEA and explicit ISM dates. Not a complete impact-rated calendar or real-time actual/consensus feed.'}


def awareness(now,calendar,headlines):
    notices=[];upcoming=[]
    for event in calendar.get('events',[]):
        if not event.get('schedule_current',False):continue
        if not re.search(r'Consumer Price|Producer Price|Employment Situation|Job Openings|JOLTS|Productivity|Gross Domestic Product|Personal Income|International Trade|FOMC|ISM ',event['title'],re.I):continue
        at=event['at_us'];end=event.get('end_us') or at
        identity=event.get('id') or digest([event.get('provider'),event['title'],at,end])
        base={'event_id':identity,'title':event['title'],'at_us':at,'source_url':event['source'],'kind':'scheduled',
              'observed_us':event.get('observed_us'),'precision':event.get('precision','scheduled_time')}
        if end>at:
            if at<=now<=end:notices.append({**base,'phase':'date_window','valid_until_us':end})
        elif at-600_000_000<=now<=at+300_000_000:
            notices.append({**base,'phase':'upcoming' if now<at else 'scheduled_now','valid_until_us':at if now<at else at+300_000_000})
        if at>=now or end>=now:upcoming.append({**base,'end_us':event.get('end_us')})
    if headlines.get('status') not in ('stale','unavailable'):
        for item in headlines.get('items',[]):
            published=item.get('published_us',0);observed=item.get('observed_us',now+1)
            if (item.get('category') in ('Monetary policy','Economic release') and published<=observed<=now
                    and 0<=now-observed<=900_000_000 and 0<=now-published<=3600_000_000):
                notices.append({'event_id':item['id'],'title':item['title'],'at_us':published,'observed_us':observed,
                    'source_url':item['url'],'kind':'published','phase':'published','valid_until_us':observed+900_000_000})
    notices=[r for r in notices if urlsplit(r['source_url']).scheme=='https' and urlsplit(r['source_url']).hostname in ALLOWED]
    return {'notices':notices[:30],'upcoming':upcoming[:20],'asof_us':now,'coverage':calendar.get('coverage'),
            'schedule_healthy':calendar.get('healthy',False),'scope':'Scheduled now is a clock reminder, not confirmation that actual figures were released. Published notices use first observation time.'}


async def maintain():
    while True:
        try:
            cached=load()
            if not 0<=now_us()-cached.get('updated_us',0)<6*3600e6:await asyncio.to_thread(refresh)
        except asyncio.CancelledError:raise
        except Exception:pass
        await asyncio.sleep(60)
