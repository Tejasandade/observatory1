"""Bounded read-only signal funnel and current-cost feasibility, not a backtest."""
import json
from pathlib import Path
import sqlite3
import sys
import time
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.models import now_us,digest
from gold_observatory.signal_execution import FeeSchedule,opportunity


def run(directory):
    now=now_us();db=sqlite3.connect((ROOT/'data/observatory.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=2)
    db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-2048');started=time.monotonic()
    db.set_progress_handler(lambda:int(time.monotonic()-started>8),10000)
    try:
        profiles={};products={};latest={};read=0
        for market,raw in db.execute('SELECT instrument,body FROM cost_profiles ORDER BY seq DESC LIMIT 30'):
            profiles.setdefault(market,json.loads(raw))
        for market in ('delta:BTCUSD','delta:PAXGUSD'):
            raw=db.execute('SELECT body FROM decision_evidence WHERE instrument=? ORDER BY seq DESC LIMIT 1',(market,)).fetchone()
            products[market]=json.loads(raw[0]).get('product',{}) if raw else {}
        for identifier,raw in db.execute('SELECT id,body FROM autonomous_updates ORDER BY seq DESC LIMIT 4000'):
            read+=1
            if identifier in latest or len(raw)>100000:continue
            source=json.loads(raw)
            if source.get('instrument') in products and source.get('updated_us',0)>=now-86400e6:latest[identifier]=source
    finally:db.close()
    fees=FeeSchedule();cohorts={};examples=[]
    for source in latest.values():
        market=source['instrument'];key=market+' / '+source['timeframe'];row=cohorts.setdefault(key,Counter())
        row['unique_setups']+=1;row['price_confirmed']+=bool(source.get('confirmed_us'));row['paper_admissions']+=bool(source.get('paper'))
        row['latest_'+source['stage']]+=1
        check=opportunity(source,fees.snapshot(market,now),products[market],profiles.get(market,{}),now)
        row['current_cost_'+check['status']]+=1
        if len(examples)<12 and source['stage'] not in ('cancelled','invalidated','suspended','expired','stopped','target_reached','time_exit'):
            examples.append({k:source.get(k) for k in ('id','instrument','timeframe','side','stage','updated_us')}|{'economic_feasibility':check})
    out={'checked_us':now,'transitions_read':read,'maximum_transitions':4000,'unique_recent_setups':len(latest),'cohorts':cohorts,'active_examples':examples,
         'scope':'Latest states in a bounded recent-transition tail. Counts may omit older low-activity setups. Current standard fees applied only as a feasibility diagnostic, never as historical fills or historical profitability.',
         'live_writes':False,'profitability_established':False,'execution_enabled':False}
    out['checksum']=digest(out);directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    (directory/'entry-funnel.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'unique_recent_setups':len(latest),'transitions_read':read,'cohorts':cohorts,'active_examples':examples,'checksum':out['checksum']}))


if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else ROOT/'artifacts/entry-flow-20261102')
