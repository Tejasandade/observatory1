"""Small official-headline cache. No inferred sentiment or surprise probabilities."""
import asyncio,json,logging,math,os,tempfile,urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

from .models import now_us,digest

PATH=Path('data/market-news.json')
SOURCE='https://www.federalreserve.gov/feeds/press_all.xml'
VERSION='official-releases-v2'
SOURCES={
    'fed':{'url':SOURCE,'name':'Federal Reserve','hosts':('www.federalreserve.gov',)},
    'bea':{'url':'https://apps.bea.gov/rss/rss.xml','name':'Bureau of Economic Analysis','hosts':('www.bea.gov','apps.bea.gov')},
    'bls':{'url':'https://www.bls.gov/feed/bls_latest.rss','name':'Bureau of Labor Statistics','hosts':('www.bls.gov',)},
}


def parse(text,now,provider='fed'):
    source=SOURCES[provider]
    if len(text.encode('utf-8'))>500_000 or '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():raise ValueError('Unsupported or oversized RSS')
    root=ElementTree.fromstring(text);rows=[]
    if root.tag!='rss' or root.find('channel') is None:raise ValueError('Expected an official RSS feed')
    for item in root.findall('./channel/item'):
        title=(item.findtext('title') or '').strip()[:240];url=(item.findtext('link') or '').strip()
        date=parsedate_to_datetime(item.findtext('pubDate'))
        if date.tzinfo is None:raise ValueError('News publication time has no timezone')
        stamp=int(date.timestamp()*1e6)
        link=urlparse(url)
        if not title or link.scheme!='https' or link.hostname not in source['hosts'] or link.username or link.password or link.port not in (None,443):continue
        if not now-14*86400e6<=stamp<=now:continue
        policy=provider=='fed' and any(word in title.lower() for word in ('fomc','monetary policy','interest rate','federal funds'))
        rows.append({'id':digest([url,stamp]),'title':title,'url':url,'published_us':stamp,'observed_us':now,
                     'provider':source['name'],'provider_id':provider,
                     'category':'Monetary policy' if policy else 'Economic release' if provider in ('bea','bls') else 'Official release',
                     'impact':'unrated','direction':None})
    return sorted({r['id']:r for r in rows}.values(),key=lambda r:r['published_us'],reverse=True)[:80]


def load(path=PATH):
    try:
        path=Path(path)
        if path.stat().st_size>300_000:raise ValueError()
        body=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(body,dict) or not isinstance(body.get('items'),list) or len(body['items'])>240:raise ValueError()
        numeric=lambda x:type(x) in (int,float) and math.isfinite(x) and 0<=x<1e18
        for row in body['items']:
            if not isinstance(row,dict) or not all(isinstance(row.get(k),str) for k in ('id','title','url','provider','category')):raise ValueError()
            if not all(numeric(row.get(k)) for k in ('published_us','observed_us')):raise ValueError()
            provider=row.get('provider_id','fed');url=urlparse(row['url'])
            if provider not in SOURCES or url.scheme!='https' or url.hostname not in SOURCES[provider]['hosts']:raise ValueError()
        for key in ('checked_us','fetched_us'):
            if key in body and not numeric(body[key]):raise ValueError()
        if 'sources' in body:
            if not isinstance(body['sources'],dict):raise ValueError()
            for key,source in body['sources'].items():
                if key not in SOURCES or not isinstance(source,dict) or source.get('status') not in ('current','partial','stale','unavailable'):raise ValueError()
                if 'fetched_us' in source and not numeric(source['fetched_us']):raise ValueError()
        return body
    except (OSError,ValueError,TypeError):return {'status':'unavailable','items':[]}


def fetch(provider='fed'):
    source=SOURCES[provider]
    request=urllib.request.Request(source['url'],headers={
        'User-Agent':'Mozilla/5.0 (compatible; Candlex/1.0; +https://app.candlex.world)',
        'Accept':'application/rss+xml,application/xml;q=0.9,*/*;q=0.8'})
    with urllib.request.urlopen(request,timeout=10) as response:
        if urlparse(response.geturl()).hostname not in source['hosts']:raise ValueError('Unexpected news redirect')
        body=response.read(500_001)
    if len(body)>500_000:raise ValueError('News feed exceeds size budget')
    return body.decode('utf-8-sig')


def refresh(path=PATH,fetcher=None,now=None,*,providers=None):
    fixed_clock=now is not None
    now=now if fixed_clock else now_us();old=load(path)
    # Preserve the original single-Fed callback contract for existing offline
    # callers. Production defaults to all fixed official sources.
    keys=tuple(providers) if providers is not None else tuple(SOURCES) if fetcher is None else ('fed',)
    if not keys or any(k not in SOURCES for k in keys):raise ValueError('Choose fixed official news sources')
    items=[];sources={};prior={r['id']:r for r in old.get('items',[])}
    for key in keys:
        source=SOURCES[key]
        try:
            text=fetch(key) if fetcher is None else fetcher(key) if providers is not None else fetcher()
            observed=now if fixed_clock else now_us()
            rows=parse(text,observed,key)
            for row in rows:
                previous=prior.get(row['id'])
                if previous:row['observed_us']=previous['observed_us']
            items.extend(rows)
            sources[key]={'name':source['name'],'url':source['url'],'status':'current','fetched_us':observed,'items':len(rows),'content_hash':digest(text)}
        except Exception as error:
            previous=old.get('sources',{}).get(key,{})
            sources[key]={'name':source['name'],'url':source['url'],'status':'unavailable','checked_us':now if fixed_clock else now_us(),
                          'error':type(error).__name__,'http_status':getattr(error,'code',None),
                          'last_success_us':previous.get('fetched_us') or previous.get('last_success_us')}
            items.extend(r for r in old.get('items',[]) if r.get('provider_id','fed')==key)
    current=sum(v['status']=='current' for v in sources.values())
    body={'version':VERSION,'status':'current' if current==len(keys) else 'partial' if current else 'unavailable',
          'fetched_us':max(v['fetched_us'] for v in sources.values() if v['status']=='current') if current else old.get('fetched_us',0),
          'checked_us':now if fixed_clock else now_us(),'sources':sources,
          'items':sorted({r['id']:r for r in items}.values(),key=lambda r:r['published_us'],reverse=True)[:120],
          'source':SOURCE,'coverage':'Official Fed, BEA and BLS releases where reachable; partial US coverage, polled every 15 minutes. Not a breaking-news wire or a consensus/actual surprise feed. Impact and trade direction are not inferred.'}
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    handle,name=tempfile.mkstemp(dir=path.parent,prefix='news-',suffix='.tmp')
    try:
        with os.fdopen(handle,'w',encoding='utf-8') as stream:json.dump(body,stream,allow_nan=False)
        Path(name).replace(path)
    finally:Path(name).unlink(missing_ok=True)
    return body


def view(path=PATH,now=None):
    now=now or now_us();body=load(path)
    if body.get('status')=='current' and not 0<=now-body.get('fetched_us',0)<=1800e6:body['status']='stale'
    if body.get('sources'):
        for source in body['sources'].values():
            if source['status']=='current' and not 0<=now-source.get('fetched_us',0)<=1800e6:source['status']='stale'
        statuses=[s['status'] for s in body['sources'].values()]
        body['status']='current' if all(s=='current' for s in statuses) else 'partial' if 'current' in statuses else 'stale' if 'stale' in statuses else 'unavailable'
    body['items']=[r for r in body['items'] if r.get('observed_us',now+1)<=now and now-14*86400e6<=r['published_us']<=now]
    return body


async def maintain(path=PATH):
    while True:
        try:
            cached=load(path)
            if cached.get('version')!=VERSION or not 0<=now_us()-cached.get('checked_us',0)<900e6:await asyncio.to_thread(refresh,path)
        except asyncio.CancelledError:raise
        except Exception:logging.getLogger(__name__).warning('Official news cache unavailable; capture continues')
        await asyncio.sleep(60)
