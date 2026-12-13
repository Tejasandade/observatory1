"""Offline replay plus an independent mark-to-market ledger for cash spot."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import funded_spot_swing as model
from gold_observatory.defensive_swing import score
from scripts.study_defensive_swing import checked,sha,digest,read_data,write

DEST=ROOT/'artifacts/funded-spot-swing-20261102';PARENT=ROOT/'artifacts/defensive-swing-20261102'


def marked_ledger(path,data):
    bytime={m:{b['start_us']:b for b in rows} for m,rows in data.items()}
    events=sorted(path['orders'],key=lambda e:e['time_us']);q=dict.fromkeys(model.MARKETS,0.)
    previous={};equity=10000.;at=0;maxerr=0.
    for n,row in enumerate(path['history']):
        start=row['time_us']-model.DAY;bars={m:bytime[m].get(start) for m in model.MARKETS}
        opens={m:b['open'] if b else previous.get(m,0.) for m,b in bars.items()}
        equity+=sum(q[m]*(opens[m]-previous.get(m,opens[m])) for m in q)
        while at<len(events) and events[at]['time_us']<=start:
            e=events[at];m=e['market'];delta=e['quantity_after']-q[m]
            equity-=delta*(e['fill']-opens[m])+e['fee'];q[m]=e['quantity_after'];at+=1
            if e['cash_after']<0 or q[m]<0:raise ValueError('Borrowing or short position')
            if abs(e['cash_before']-delta*e['fill']-e['fee']-e['cash_after'])>1e-7:raise ValueError('Cash order equation differs')
        for m,b in bars.items():
            if b:equity+=q[m]*(b['close']-opens[m]);previous[m]=b['close']
        if n==len(path['history'])-1:
            while at<len(events):
                e=events[at];m=e['market']
                if e['time_us']!=row['time_us'] or e['reason']!='terminal_liquidation':raise ValueError('Unexpected future order')
                delta=e['quantity_after']-q[m];equity-=delta*(e['fill']-previous[m])+e['fee'];q[m]=e['quantity_after'];at+=1
        maxerr=max(maxerr,abs(equity-row['equity']))
        if abs(row['equity']-row['cash']-sum(q[m]*previous.get(m,0.) for m in q))>1e-7:raise ValueError('Spot balance equation differs')
    if maxerr>1e-6 or any(q.values()):raise ValueError('Independent mark ledger differs')
    return maxerr


def main():
    plan=checked(DEST/'protocol.json');report=checked(DEST/'report.json');inputs=checked(PARENT/'inputs.json')
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen spot producer changed')
    if inputs['checksum']!=plan['input_manifest']:raise ValueError('Spot price input changed')
    data={new:read_data(PARENT,inputs['cohorts']['spot_transfer'][old]) for old,new in zip(model.ORIGINAL_MARKETS,model.MARKETS)}
    paths=0;orders=0;error=0.;primary_cycles={}
    for policy,scenarios in report['results'].items():
        for scenario,item in scenarios.items():
            r=model.simulate(data,plan['products'],policy,plan['scenarios'][scenario],plan['start_us'],plan['end_us'])
            with gzip.open(DEST/item['file'],'rt') as f:saved=json.load(f)
            if r!=saved or digest(r)!=item['path_checksum']:raise ValueError('Offline spot path differs')
            error=max(error,marked_ledger(r,data));paths+=1;orders+=len(r['orders'])
            if abs(r['reconciliation_error'])>1e-6:raise ValueError('Spot lot PnL differs')
            if policy=='defensive':
                cycles=defaultdict(float)
                for t in r['closed_lots']:cycles[t['market'],t['entry_us']]+=t['net_pnl']
                primary_cycles[scenario]={'completed_cycles':len(cycles),'profitable_cycles':sum(v>0 for v in cycles.values()),'independent_trials_claimed':False}
    out={'protocol_checksum':plan['checksum'],'report_checksum':report['checksum'],'paths_reproduced':paths,
         'related_orders_reproduced':orders,'maximum_independent_mark_error':error,'primary_cycles':primary_cycles,
         'cash_borrowing_observed':False,'funding_debits_or_credits':0.,'network_used':False,'live_db_used':False}
    out['checksum']=digest(out);write(DEST/'replay-proof.json',out);print(json.dumps(out))


if __name__=='__main__':main()
