"""Bounded official-source calendar cache. Partial coverage is explicit."""
import asyncio
import calendar
import json
import logging
import math
import os
import re
import tempfile
import urllib.request
from datetime import datetime,timedelta,timezone
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

from .models import now_us,digest
from .signal_intelligence import parse_calendar

SOURCES={'bls':'https://www.bls.gov/schedule/news_release/bls.ics',
         'fomc':'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'}
DEFAULT_PATH='data/economic-calendar.json'


class FedParser(HTMLParser):
    def __init__(self):
        super().__init__();self.year=None;self.month=None;self.capture=None;self.text=[];self.depth=0;self.rows=[]

    def handle_starttag(self,tag,attrs):
        a=dict(attrs);classes=a.get('class','').split()
        if self.capture:self.depth+=1;return
        kind='year' if tag=='h4' else 'month' if 'fomc-meeting__month' in classes else 'date' if 'fomc-meeting__date' in classes else None
        if kind:self.capture=kind;self.text=[];self.depth=1

    def handle_data(self,data):
        if self.capture:self.text.append(data)

    def handle_endtag(self,tag):
        if not self.capture:return
        self.depth-=1
        if self.depth:return
        text=' '.join(' '.join(self.text).split());kind=self.capture;self.capture=None
        if kind=='year':
            match=re.search(r'(20\d\d) FOMC Meetings',text)
            if match:self.year=int(match[1])
        elif kind=='month':self.month=text
        elif self.year and self.month:self.rows.append((self.year,self.month,text))


def fomc_events(text,now):
    parser=FedParser();parser.feed(text);result=[]
    names={name.lower():i for i,name in enumerate(calendar.month_name) if name}
    names.update({name.lower():i for i,name in enumerate(calendar.month_abbr) if name})
    for year,months,days in parser.rows:
        parts=months.split('/');first=names.get(parts[0].strip().lower());last=names.get(parts[-1].strip().lower())
        match=re.fullmatch(r'(\d{1,2})(?:\s*-\s*(\d{1,2}))?\*?',days)
        if not first or not match:continue
        a=int(match[1]);b=int(match[2] or match[1])
        # A page gives meeting dates, not guaranteed announcement times. Block
        # the full New York calendar days instead of inventing 14:00 releases.
        if b<a and first==last:last=first%12+1
        start=datetime(year,first,a,tzinfo=ZoneInfo('America/New_York'))
        finish=datetime(year+(last<first),last,b,tzinfo=ZoneInfo('America/New_York'))+timedelta(days=1)
        begin,end=int(start.timestamp()*1e6),int(finish.timestamp()*1e6)
        if end>=now-86400e6 and begin<=now+90*86400e6:
            result.append({'title':'FOMC meeting · date-only protection','at_us':begin,'end_us':end,
                           'source':SOURCES['fomc'],'instruments':[],'precision':'calendar_days'})
    if not result:raise ValueError('No dated upcoming FOMC meetings parsed; calendar coverage unavailable')
    return result


def load(path=DEFAULT_PATH):
    try:
        p=Path(path)
        if p.stat().st_size>1_000_000:return {'sources':{},'events':[]}
        body=json.loads(p.read_text(encoding='utf-8'))
        if not isinstance(body,dict) or not isinstance(body.get('events'),list) or len(body['events'])>400:raise ValueError()
        numeric=lambda x:type(x) in (int,float) and math.isfinite(x) and 0<=x<1e18
        if 'updated_us' in body and not numeric(body['updated_us']):raise ValueError()
        if not isinstance(body.get('sources'),dict):raise ValueError()
        for key,source in body['sources'].items():
            if key not in SOURCES or not isinstance(source,dict) or source.get('status') not in ('current','stale','unavailable'):raise ValueError()
            if source['status']=='current' and not numeric(source.get('fetched_us')):raise ValueError()
        for event in body['events']:
            if not isinstance(event,dict) or not all(isinstance(event.get(k),str) for k in ('title','source')):raise ValueError()
            if not numeric(event.get('at_us')) or ('end_us' in event and (not numeric(event['end_us']) or event['end_us']<event['at_us'])):raise ValueError()
            if not isinstance(event.get('instruments'),list) or any(not isinstance(x,str) for x in event['instruments']):raise ValueError()
        return body
    except (OSError,ValueError):return {'sources':{},'events':[]}


def fetch(url):
    request=urllib.request.Request(url,headers={
        'User-Agent':'Mozilla/5.0 (compatible; Candlex/1.0; +https://app.candlex.world)',
        'Accept':'text/calendar,text/html,application/xml;q=0.9,*/*;q=0.8'})
    with urllib.request.urlopen(request,timeout=12) as response:
        if response.geturl().split('/')[2] not in ('www.bls.gov','www.federalreserve.gov'):
            raise ValueError('Unexpected calendar redirect')
        body=response.read(1_000_001)
        if len(body)>1_000_000:raise ValueError('Calendar response exceeds size budget')
        return body.decode('utf-8-sig')


def refresh(path=DEFAULT_PATH,fetcher=fetch,now=None):
    fixed_clock=now is not None
    now=now if fixed_clock else now_us();old=load(path);events=[];sources={}
    for name,url in SOURCES.items():
        try:
            text=fetcher(url)
            observed=now if fixed_clock else now_us()
            # BLS defines the non-IANA TZID US-Eastern with the current US
            # daylight/standard rules. Limit this alias to that fixed source;
            # user calendar imports still require an unambiguous IANA/UTC zone.
            parsed=parse_calendar(text,observed,timezone_aliases={'US-Eastern':'America/New_York'}) if name=='bls' else fomc_events(text,observed)
            for event in parsed:event.update(provider=name,source=url)
            sources[name]={'status':'current','fetched_us':observed,'url':url,'event_count':len(parsed),'content_hash':digest(text)}
            events.extend(parsed)
        except Exception as e:
            prior=old.get('sources',{}).get(name,{})
            sources[name]={'status':'unavailable','attempt_us':now if fixed_clock else now_us(),'url':url,'error':type(e).__name__,'http_status':getattr(e,'code',None),
                           'last_success_us':prior.get('fetched_us') or prior.get('last_success_us')}
            events.extend(e for e in old.get('events',[]) if e.get('provider')==name and e.get('end_us',e['at_us'])>=now-86400e6)
    result={'version':'official-calendar-v1','updated_us':now if fixed_clock else now_us(),'sources':sources,
            'events':sorted(events,key=lambda e:e['at_us'])[:400],
            'coverage':'Partial US scheduled releases only. No claim of a complete firm/currency calendar or unscheduled headline coverage.'}
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='calendar-',suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(result,f,allow_nan=False)
        Path(name).replace(path)
    finally:Path(name).unlink(missing_ok=True)
    return result


def view(path=DEFAULT_PATH,now=None):
    now=now or now_us();body=load(path)
    for source in body.get('sources',{}).values():
        if source.get('status')=='current' and not 0<=now-source.get('fetched_us',0)<=86400e6:source['status']='stale'
    body['events']=[e for e in body['events'] if e.get('end_us',e['at_us'])>=now-86400e6]
    body['healthy']=bool(body.get('sources')) and all(s.get('status')=='current' for s in body['sources'].values())
    return body


async def maintain(path=DEFAULT_PATH):
    while True:
        try:
            cached=load(path)
            if not 0<=now_us()-cached.get('updated_us',0)<6*3600e6:
                await asyncio.to_thread(refresh,path)
        except asyncio.CancelledError:raise
        except Exception:
            logging.getLogger(__name__).warning('Official calendar cache unavailable; retrying without changing capture')
        await asyncio.sleep(60)
