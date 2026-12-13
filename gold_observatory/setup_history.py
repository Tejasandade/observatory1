"""Read-only latest-state history. Setups, paper admissions and unknowns differ."""
import json
import math
import sqlite3
import time
from pathlib import Path

TERMINAL = ('expired','invalidated','cancelled','suspended','stopped','target_reached','time_exit')
RESOLVED = ('stopped','target_reached','time_exit')


def page_path(path,instrument,before=0,scope='all'):
    """Own bounded read-only connection; never stall the market actor's journal."""
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=2)
    started=time.monotonic()
    try:
        db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-2048')
        db.set_progress_handler(lambda:int(time.monotonic()-started>3),10000)
        db.execute('BEGIN')
        return page(db,instrument,before,scope)
    finally:db.close()


def page(db, instrument, before=0, scope='all', limit=40):
    if scope not in ('all','paper') or type(before) is not int or before < 0:
        raise ValueError('Invalid independent history request')
    limit = min(100,max(1,limit))
    # Deduplicate before status/scope/cursor filters. A later terminal state must
    # never reveal an obsolete active revision when the user loads older pages.
    latest = '''SELECT a.seq,a.stage,a.body FROM autonomous_updates a JOIN
        (SELECT id,MAX(seq) seq FROM autonomous_updates WHERE instrument=? GROUP BY id) b ON a.seq=b.seq'''
    paper = "json_type(a.body,'$.paper')='object' AND json_type(a.body,'$.paper.entry') IN ('integer','real') AND json_extract(a.body,'$.paper.entry')>0"
    terminal = 'a.stage IN ('+','.join('?' for _ in TERMINAL)+')'
    where = paper if scope=='paper' else terminal
    args = [instrument] + ([] if scope=='paper' else list(TERMINAL))
    query = latest+' WHERE '+where
    if before:query+=' AND a.seq<?';args.append(before)
    records = db.execute(query+' ORDER BY a.seq DESC LIMIT ?',args+[limit+1]).fetchall()
    items = [{**json.loads(raw),'cursor':seq} for seq,stage,raw in records[:limit]]
    for item in items:
        if item.get('paper'):
            net=item['paper'].get('net_r')
            valid=type(net) in (int,float) and math.isfinite(net)
            item['history_outcome']='resolved' if item['stage'] in RESOLVED and valid else 'open' if item['stage']=='paper_active' else 'unknown'
    summary = {'paper_trades':0,'resolved':0,'unknown':0,'open':0}
    for stage, net_type, count in db.execute("SELECT a.stage,json_type(a.body,'$.paper.net_r'),COUNT(*) FROM ("+latest+') a WHERE '+paper+" GROUP BY a.stage,json_type(a.body,'$.paper.net_r')",(instrument,)):
        summary['paper_trades']+=count
        if stage in RESOLVED and net_type in ('integer','real'):summary['resolved']+=count
        elif stage=='paper_active':summary['open']+=count
        else:summary['unknown']+=count
    return {'items':items,'next_cursor':records[limit-1][0] if len(records)>limit else None,
            'instrument':instrument,'scope':scope,'summary':summary,
            'basis':'One latest state per setup. Paper trades require an actual recorded paper admission. Interrupted paths remain unknown, not wins or losses.'}


def scan_status(runtime, now, decisions=(), owner='owner'):
    """Small memory-only operational pulse. Does not qualify or create entries."""
    from .models import FRAMES
    from .market_analyst import quote_for
    markets=[];blocks=runtime.broker_blocks()
    for market in ('delta:PAXGUSD','delta:BTCUSD'):
        quote=quote_for(runtime.engine,market,now)
        fresh=quote.get('fresh') and all(isinstance(quote.get(k),(int,float)) and 0<=quote[k]<=5 for k in ('age_s','receipt_age_s'))
        reason='Offline archive' if runtime.offline else runtime.fatal or blocks.get(market)
        frames=[]
        for frame in ('1m','5m','15m','1h','4h','1d'):
            rows=runtime.engine.features.get((market,frame),[])
            f=rows[-1] if rows else None
            current=bool(f and f['available_us']<=now and 0<=now-f['event_us']<=FRAMES[frame]*1_000_000+120_000_000)
            frames.append({'timeframe':frame,'ready':bool(current and f['quality']['ready']),
                           'last_close_us':f['event_us'] if f else None})
        active=[x for x in decisions if x.get('instrument')==market and x.get('origin')!='client_thesis']
        eligible=sum(bool(x['policy'].get('paper_entry_eligible')) for x in active)
        state='paused' if reason or not fresh else 'waiting_for_candles' if not any(f['ready'] for f in frames) else 'monitoring'
        markets.append({'instrument':market,'state':state,'reason':reason or (None if fresh else 'Waiting for a fresh same-market quote'),
                        'frames':frames,'ready_frames':sum(f['ready'] for f in frames),'active_setups':len(active),'eligible_entries':eligible})
    worker=runtime.telegram;last=getattr(worker,'last_poll',None)
    age=now/1e6-last if last is not None else None
    settings=worker.settings.status(owner) if hasattr(worker,'settings') else {}
    delivery_state=('not_configured' if not settings.get('configured') else 'disabled' if not settings.get('enabled') else
                    'pairing_required' if not settings.get('paired') else
                    'polling' if age is not None and 0<=age<15 else 'not_observed_recently')
    return {'assessed_us':now,'markets':markets,
            'telegram':{'state':delivery_state,
                        'poll_age_s':age,'error':getattr(worker,'last_error',None)},
            'scope':'Operational scanning and delivery-worker heartbeat. Monitoring does not imply a qualifying trade or a profitable strategy.'}
