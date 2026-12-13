"""Freeze current public fee inputs and a bounded cost diagnostic. No live writes."""
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.models import now_us,digest
from gold_observatory.signal_execution import FeeSchedule,costs


def run(directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    fee=FeeSchedule();requests=[]
    def fetch(url):
        request=urllib.request.Request(url,headers={'User-Agent':'CandlexEntryCostReview/1.0','Accept':'application/json'})
        with urllib.request.urlopen(request,timeout=12) as response:raw=response.read(262145)
        if len(raw)>262144:raise ValueError('Response exceeds limit')
        name=url.rsplit('/',1)[1]+'.json.gz'
        with gzip.open(directory/name,'wb') as f:f.write(raw)
        requests.append(dict(url=url,file=name,sha256=hashlib.sha256(raw).hexdigest()))
        return raw
    fee.refresh(fetch)
    now=now_us();snapshots={m:fee.snapshot(m,now) for m in ('delta:PAXGUSD','delta:BTCUSD')}
    if any(s['status']!='current' or s.get('error') for s in snapshots.values()):raise ValueError('Current public fee acquisition failed')
    db=sqlite3.connect((ROOT/'data/observatory.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=2)
    db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-2048')
    found={};profiles={}
    try:
        for market,raw in db.execute('SELECT instrument,body FROM cost_profiles ORDER BY seq DESC LIMIT 30'):
            profiles.setdefault(market,json.loads(raw))
        # Bounded recent transitions, deduplicated by setup; no aggregate history scan.
        for identifier,raw in db.execute('SELECT id,body FROM autonomous_updates ORDER BY seq DESC LIMIT 2000'):
            if identifier not in found and len(raw)<100000:
                source=json.loads(raw)
                if source.get('geometry') and source.get('instrument') in snapshots:found[identifier]=source
    finally:db.close()
    observations=[]
    for identifier,source in found.items():
        market=source['instrument'];product=snapshots[market]['product']
        check=costs(source,snapshots[market],product,now)
        observations.append(dict(source_id=identifier,instrument=market,timeframe=source['timeframe'],stage=source['stage'],
            recorded_us=source['updated_us'],declared=check.get('declared_cost'),current_standard_fee_estimate=check.get('fee_floor'),
            covered=check['status']=='covered',reasons=check['reasons']))
    report=dict(version='signal-execution-audit-v1',checked_us=now,public_requests=requests,fee_snapshots=snapshots,
        configured_scenarios={m:{k:v.get(k) for k in ('allowance','minimum_rr','paper_enabled')} for m,v in profiles.items()},
        recent_unique_setups=len(observations),
        under_current_fee_estimate=sum(x['declared'] is not None and x['current_standard_fee_estimate'] is not None
                                     and x['declared']+1e-8<x['current_standard_fee_estimate'] for x in observations),
        unreviewable_geometry=sum(x['declared'] is None for x in observations),
        observations=observations,live_journal_opened_read_only=True,maximum_transitions_read=2000,
        basis='Current standard fee estimate applied diagnostically to recent declared setups; not historical fees, a profit backtest or observed fills.',
        profitability_established=False,execution_enabled=False)
    report['checksum']=digest(report)
    (directory/'cost-audit.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('observations','fee_snapshots')}|{
        'rates':{m:s['product']['taker_rate'] for m,s in snapshots.items()}}))


if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else ROOT/'artifacts/signal-review-20261102')
