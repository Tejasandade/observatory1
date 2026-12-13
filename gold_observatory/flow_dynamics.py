"""Receipt-causal economic features from sampled books and executions.

Collector coverage, gaps, delays and reconciliation are admission diagnostics,
not predictive variables. Quote-flow below is a SAMPLED top-quote-change proxy;
it cannot recover unrecorded order additions, cancellations or full-event OFI.
"""
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sqlite3
import time
import zlib

from .microstructure import checked_top,summarize,HOLD_US

VERSION='economic-flow-dynamics-v1'
WINDOWS=(15,30,60,120,240)
WINDOW_NAMES=('imbalance1','imbalance5','microprice_fraction','spread_bps','mid_return_bps',
    'sampled_quote_flow','trade_size_imbalance','trade_count_imbalance','trade_intensity',
    'vwap_minus_mid','trade_observations_present')
FEATURE_NAMES=[f'last_{s}s_{name}' for s in WINDOWS for name in WINDOW_NAMES]+[
    'last_mid_minus_mark','last_microprice_minus_mark','last_trade_minus_mid',
    'last_imbalance5','imbalance5_last_minus_mean','recent_vwap_minus_prior_vwap']


def checked_book(body,instrument,event_us,received_us):
    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:raw=stream.read(2*1024**2+1)
    if len(raw)>2*1024**2:raise ValueError('Economic book expansion limit')
    obj=json.loads(raw);book=checked_top(obj,instrument,event_us,received_us)
    bid,ask=obj['raw']['b'][0],obj['raw']['a'][0]
    return {**book,'bid':float(bid[0]),'bid_size':float(bid[1]),'ask':float(ask[0]),'ask_size':float(ask[1])}


def sampled_quote_flow(a,b):
    if not 0<b['received_us']-a['received_us']<=HOLD_US or b['sequence']<=a['sequence']:return None
    bid=(b['bid_size'] if b['bid']>=a['bid'] else 0)-(a['bid_size'] if b['bid']<=a['bid'] else 0)
    ask=(b['ask_size'] if b['ask']<=a['ask'] else 0)-(a['ask_size'] if b['ask']>=a['ask'] else 0)
    return (bid-ask)/max(1.,(a['bid_size']+a['ask_size']+b['bid_size']+b['ask_size'])/2)


def economic_features(books,trades,start,cutoff,mark,scale):
    if not start<cutoff or cutoff-start!=240_000_000 or not all(math.isfinite(v) and v>0 for v in (mark,scale)):
        raise ValueError('Require a four-minute economic window and finite mark/scale')
    books=sorted([b for b in books if b['received_us']<=cutoff and b['event_us']<cutoff and b['event_us']>=start-HOLD_US-5_000_000],key=lambda b:b['received_us'])
    trades=sorted([t for t in trades if start<=t['event_us']<cutoff and t['received_us']<=cutoff],key=lambda t:(t['event_us'],t['received_us'],t['id']))
    if not books:raise ValueError('No causal displayed book')
    values=[];means={};vwaps={}
    for seconds in WINDOWS:
        lo=cutoff-seconds*1_000_000;weighted=[0.]*4;duration=0;used=[]
        for i,b in enumerate(books):
            until=min(cutoff,b['event_us']+HOLD_US,b['received_us']+HOLD_US,books[i+1]['received_us'] if i+1<len(books) else cutoff)
            width=max(0,until-max(lo,b['received_us']))
            if width:
                duration+=width;used.append(b)
                for j,v in enumerate([b['values'][0],b['values'][1],b['values'][3],b['values'][4]]):weighted[j]+=width*v
        if not used or duration/(seconds*1_000_000)<.8:raise ValueError('A recency window lacks fresh displayed depth')
        mean=[v/duration for v in weighted];means[seconds]=mean
        quote_flow=sum(v for a,b in zip(books,books[1:]) if lo<=b['received_us']<=cutoff and (v:=sampled_quote_flow(a,b)) is not None)
        tape=[t for t in trades if t['event_us']>=lo];buy=sum(t['size'] for t in tape if t['side']=='buy');sell=sum(t['size'] for t in tape if t['side']=='sell')
        buy_n=sum(t['side']=='buy' for t in tape);sell_n=sum(t['side']=='sell' for t in tape)
        total=sum(t['size'] for t in tape);vwap=sum(t['price']*t['size'] for t in tape)/total if total else None;vwaps[seconds]=vwap
        values.extend([*mean,(used[-1]['mid']/used[0]['mid']-1)*10000,quote_flow,
            (buy-sell)/(buy+sell) if buy+sell else 0.,(buy_n-sell_n)/(buy_n+sell_n) if buy_n+sell_n else 0.,
            math.log1p(total/seconds),(vwap-used[-1]['mid'])/scale if vwap is not None else 0.,float(bool(tape))])
    last=books[-1];spread=last['ask']-last['bid'];microprice=last['mid']+last['values'][3]*spread
    recent=vwaps[30];prior=[t for t in trades if cutoff-120_000_000<=t['event_us']<cutoff-30_000_000]
    size=sum(t['size'] for t in prior);prior_vwap=sum(t['price']*t['size'] for t in prior)/size if size else None
    values.extend([(last['mid']-mark)/scale,(microprice-mark)/scale,(trades[-1]['price']-last['mid'])/scale if trades else 0.,
        last['values'][1],last['values'][1]-means[240][1],(recent-prior_vwap)/scale if recent is not None and prior_vwap is not None else 0.])
    if len(values)!=len(FEATURE_NAMES) or not all(math.isfinite(v) for v in values):raise ValueError('Invalid economic-flow feature vector')
    return [max(-100.,min(100.,v)) for v in values]


def read_dynamics(database,instrument,start,cutoff,venue_volume,mark,scale,budget_seconds=5):
    began=time.monotonic();hasher=hashlib.sha256();books=[];trades=[];invalid=0;truncated=False
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
        db.row_factory=sqlite3.Row;db.execute('BEGIN');db.set_progress_handler(lambda:int(time.monotonic()-began>budget_seconds),1000)
        for i,r in enumerate(db.execute('SELECT event_us,received_us,body FROM compressed_depth WHERE instrument=? AND event_us>=? AND event_us<? AND received_us<=? ORDER BY event_us LIMIT 130',(instrument,start-HOLD_US-5_000_000,cutoff,cutoff))):
            if time.monotonic()-began>budget_seconds:raise TimeoutError('Economic book read exceeded its budget')
            if i>=128:truncated=True;break
            hasher.update(r['body'])
            try:books.append(checked_book(r['body'],instrument,r['event_us'],r['received_us']))
            except (ValueError,TypeError,KeyError,OSError,EOFError,zlib.error):invalid+=1
        for table in ('chart_trade_receipts','chart_archived_trade_receipts'):
            for r in db.execute(f'SELECT id,event_us,received_us,price,size,side FROM {table} WHERE instrument=? AND event_us>=? AND event_us<? AND received_us<=? ORDER BY event_us LIMIT 10001',(instrument,start,cutoff,cutoff)):
                if len(trades)>=10000:truncated=True;break
                t=dict(r)
                if not all(math.isfinite(t[k]) and t[k]>0 for k in ('price','size')) or t['side'] not in ('buy','sell','unknown'):truncated=True;continue
                trades.append(t);hasher.update(json.dumps(t,sort_keys=True).encode())
        if len({t['id'] for t in trades})!=len(trades):truncated=True
        gaps=[dict(r) for r in db.execute('SELECT received_us,reason FROM chart_flow_gaps WHERE instrument=? AND received_us>=? AND received_us<=? ORDER BY received_us LIMIT 101',(instrument,start,cutoff))]
        if len(gaps)>100:truncated=True
        hasher.update(json.dumps(gaps,sort_keys=True).encode())
        quality=summarize(books,trades,gaps,start,cutoff,venue_volume,invalid,truncated)
        value=None
        if quality['eligible']:
            try:value=economic_features(books,trades,start,cutoff,mark,scale)
            except ValueError as error:quality['eligible']=False;quality['reasons'].append(str(error))
    return dict(version=VERSION,values=value,quality=quality,source_hash=hasher.hexdigest(),elapsed_ms=round((time.monotonic()-began)*1000,1))
