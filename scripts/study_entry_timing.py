"""Test one frozen entry-timing change, sequentially, without live writes."""
import gzip,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_observatory.entry_timing import run,VERSION,DEFINITION
from gold_observatory.entry_variants import AUDIT_FIELDS
from gold_observatory.models import FRAMES,digest,now_us
from scripts.study_entry_variants import atomic_json

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'artifacts/entry-timing-20261101';out.mkdir(parents=True,exist_ok=True)
    with gzip.open(ROOT/'artifacts/entry-study-20261101/frozen-inputs.json.gz','rt',encoding='utf-8') as stream:frozen=json.load(stream)
    checksum=frozen.pop('checksum')
    if digest(frozen)!=checksum:raise ValueError('Frozen inputs changed')
    old=json.loads((ROOT/'artifacts/entry-study-20261101/historical-study.json').read_text(encoding='utf-8'));old_hash=old.pop('checksum')
    if digest(old)!=old_hash or old['inputs_checksum']!=checksum:raise ValueError('Baseline report/input mismatch')
    prior={(r['instrument'],r['timeframe']):r for r in old['cohorts']}
    specification={'version':VERSION,'definition':DEFINITION,'recorded_before_run_us':now_us(),'inputs_checksum':checksum,
        'code_hashes':{name:digest((ROOT/'gold_observatory'/name).read_text(encoding='utf-8')) for name in ['entry_timing.py','replay.py','autonomous.py','features.py','market_sessions.py']}}
    specification['checksum']=digest(specification);atomic_json(out/'specification.json',specification)
    report={'version':VERSION,'specification':specification,'inputs_checksum':checksum,'cohorts':[],
        'promotion_allowed':False,'basis':'One predeclared earlier structural-close confirmation. Next-open fills, original frozen stops/targets, unchanged chase width and declared costs. Each mode runs a complete separate trade path. Chronological 60/20/20 partitions purge crossing outcomes and embargo one bar. Market periods were previously inspected; this is exploratory, not independent reliability evidence.'}
    for market,frames in frozen['datasets'].items():
        for frame in FRAMES:
            row=run(market,frame,frames[frame],frozen['scenarios'][market],{market:frozen['metadata'][market]} if market in frozen['metadata'] else None)
            if 'variants' in row:
                expected=digest([{k:t.get(k) for k in AUDIT_FIELDS} for t in prior[(market,frame)]['entry_records']])
                row['baseline_reproduced']=row['variants']['followthrough']['entry_audit_checksum']==expected
                if not row['baseline_reproduced']:raise ValueError('Baseline reproduction failed')
            report['cohorts'].append(row);atomic_json(out/'progress.json',{'completed':len(report['cohorts']),'last_cohort':row})
            print(json.dumps({'market':market,'frame':frame,'resolved':{k:v['summary']['resolved'] for k,v in row.get('variants',{}).items()}}),flush=True)
    report['created_us']=now_us();report['checksum']=digest(report);atomic_json(out/'study.json',report)
    atomic_json(ROOT/'artifacts/entry-timing-latest.json',{'report':(out/'study.json').relative_to(ROOT).as_posix(),'checksum':report['checksum']})
    print(json.dumps({'report':str(out/'study.json'),'checksum':report['checksum'],'promotion_allowed':False}),flush=True)

if __name__=='__main__':main()
