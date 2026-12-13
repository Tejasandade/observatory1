"""Declared resampling-block sensitivity; never select a favorable block size."""
from datetime import datetime,timezone
import gzip
from pathlib import Path
import sys
import random

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory.defensive_swing import month_logs
from scripts.study_defensive_swing import checked,sha,digest,write

DEST=ROOT/'artifacts/funded-spot-swing-20261102'


def lower(values,block):
    n=len(values);rng=random.Random(20261102);results=[]
    for _ in range(5000):
        sample=[]
        while len(sample)<n:
            k=rng.randrange(n);sample.extend(values[(k+j)%n] for j in range(block))
        results.append(sum(sample[:n])/n)
    results.sort();return results[int(.05*len(results))]


def main():
    report=checked(DEST/'report.json');cost=checked(DEST/'cost-audit.json')
    spec={'registered_utc':datetime.now(timezone.utc).isoformat(),'parent_report':report['checksum'],
          'cost_audit':cost['checksum'],'runner_sha256':sha(Path(__file__)),
          'month_blocks':[1,3,6,12],'draws':5000,'seed':20261102,
          'purpose':'Post-primary long-position dependence sensitivity; report all blocks without choosing one or changing the original gate.'}
    spec['checksum']=digest(spec);write(DEST/'confidence-audit-plan.json',spec)
    cases={**report['results']['defensive'],**cost['cases']};out={'plan_checksum':spec['checksum'],'cases':{}}
    for name,item in cases.items():
        with gzip.open(DEST/item['file'],'rt') as f:
            import json
            r=json.load(f)
        if digest(r)!=item['path_checksum']:raise ValueError('Saved path changed')
        values=list(month_logs(r).values())
        out['cases'][name]={str(block):lower(values,block) for block in spec['month_blocks']}
    out['checksum']=digest(out);write(DEST/'confidence-audit.json',out);print(out)


if __name__=='__main__':main()
