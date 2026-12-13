"""Offline reproduction plus fill/cost arithmetic and non-overlap checks."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory import breakout_admission_v2 as model
from scripts.study_breakout_admission import load_rows,INPUTS
from scripts.study_defensive_swing import checked,sha,digest,stamp,write

DEST=ROOT/'artifacts/breakout-admission-20261102-v1_1'


def main():
    plan=checked(DEST/'protocol.json');report=checked(DEST/'report.json');manifest=checked(INPUTS/'manifest.json')
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen input producer changed')
    if manifest['checksum']!=plan['input_checksum']:raise ValueError('Input manifest changed')
    candidates={p:{s:[] for s in plan['scenarios']} for p in plan['periods']};counts={p:{s:Counter() for s in plan['scenarios']} for p in plan['periods']}
    for market,product in plan['products'].items():
        for frame in plan['frames']:
            bars=load_rows(manifest['markets'][market]['native'][frame])
            for seed in model.proposals(bars,frame,product['tick']):
                for period,(lo,hi) in plan['periods'].items():
                    start,end=stamp(lo),stamp(hi)
                    if not start<=seed['origin_us']<end:continue
                    for scenario,settings in plan['scenarios'].items():
                        r=model.path(bars,seed,product,settings,start,end);counts[period][scenario][r['status']]+=1
                        if r.get('entry_us') is not None:candidates[period][scenario].append({**r,'market':market})
    max_error=0.;total=0;paths=0
    for period,scenarios in candidates.items():
        for scenario,rows in scenarios.items():
            taken,skipped=model.portfolio(rows);metrics=model.score(taken,*map(stamp,plan['periods'][period]))
            rebuilt={'rows':taken,'score':metrics,'overlap_skipped':skipped,'proposal_counts':dict(counts[period][scenario])}
            item=report['results'][period][scenario]
            with gzip.open(DEST/item['file'],'rt') as f:saved=json.load(f)
            if saved!=rebuilt or digest(rebuilt)!=item['checksum']:raise ValueError('Offline path differs')
            busy={}
            for t in taken:
                if t['entry_us']<busy.get(t['market'],0):raise ValueError('Overlapping positions')
                busy[t['market']]=t['exit_us']
                if t['status']=='unknown_path':continue
                p=plan['products'][t['market']];mul=plan['scenarios'][scenario]['cost_multiplier']
                pre_cost=max(p['declared_cost'],p['taker_rate']*1.18*(t['entry']+max(t['stop'],t['target'])))*mul
                realized=((t['exit']-t['entry'])*t['side']-t['additional_cost']-t['carry'])/(abs(t['entry']-t['stop'])+pre_cost)
                max_error=max(max_error,abs(realized-t['net_r']))
                if t['entry_us']<t['origin_us']+t['entry_lag_bars']*plan['frames'][t['frame']]:raise ValueError('Entry precedes delayed decision')
                total+=1
            paths+=1
    if max_error>1e-9:raise ValueError('Independent return arithmetic differs')
    out={'protocol_checksum':plan['checksum'],'report_checksum':report['checksum'],'paths_reproduced':paths,
         'related_resolved_admissions':total,'maximum_independent_r_error':max_error,'network_used':False,'live_db_used':False,
         'historical_gate_passed':report['historical_evidence_gate_passed']}
    out['checksum']=digest(out);write(DEST/'replay-proof.json',out);print(json.dumps(out))


if __name__=='__main__':main()
