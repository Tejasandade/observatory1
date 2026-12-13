"""Bounded, sequential full-path study on checksum-verified frozen inputs.

No network calls, live settings changes, orders or live database writes.
"""
import argparse,gzip,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_observatory.entry_variants import VERSION,POLICIES,PARAMETERS,AUDIT_FIELDS,run_cohort
from gold_observatory.entry_research import HIGHER
from gold_observatory.models import FRAMES,digest,now_us

ROOT=Path(__file__).resolve().parents[1]


def atomic_json(path,body):
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(body,indent=2),encoding='utf-8');temporary.replace(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen',default='artifacts/entry-study-20261101/frozen-inputs.json.gz')
    parser.add_argument('--baseline-report',default='artifacts/entry-study-20261101/historical-study.json')
    parser.add_argument('--destination',default='artifacts/entry-variants-20261101')
    args=parser.parse_args();out=(ROOT/args.destination).resolve()
    if not out.is_relative_to(ROOT/'artifacts'):raise ValueError('Reports must remain under artifacts')
    out.mkdir(parents=True,exist_ok=True)
    with gzip.open(ROOT/args.frozen,'rt',encoding='utf-8') as stream:frozen=json.load(stream)
    checksum=frozen.pop('checksum')
    if digest(frozen)!=checksum:raise ValueError('Frozen input checksum mismatch')
    original=json.loads((ROOT/args.baseline_report).read_text(encoding='utf-8'));old_hash=original.pop('checksum')
    if digest(original)!=old_hash or original['inputs_checksum']!=checksum:raise ValueError('Baseline report/input mismatch')
    prior={(r['instrument'],r['timeframe']):r for r in original['cohorts']}
    codes=['entry_variants.py','entry_research.py','autonomous.py','replay.py','features.py']
    specification={'version':VERSION,'policies':list(POLICIES),'parameters':PARAMETERS,'inputs_checksum':checksum,
        'code_hashes':{name:digest((ROOT/'gold_observatory'/name).read_text(encoding='utf-8')) for name in codes},
        'recorded_before_run_us':now_us(),
        'scope':'Exploratory reuse of previously inspected market periods. Definitions are frozen before this run; this is not a new independent holdout.'}
    specification['checksum']=digest(specification);atomic_json(out/'specification.json',specification)
    report={'version':VERSION,'cohorts':[],'specification':specification,'baseline_report_checksum':old_hash,
        'inputs_checksum':checksum,'cutoff_us':frozen['cutoff_us'],'promotion_allowed':False,
        'basis':'Each policy runs the original closed-candle setup engine separately. Rejected entries permit later setups, so these are full alternative modeled paths, not subsets of baseline outcomes. Next-open spread/slippage and frozen structural objectives remain. Both-exit candles and gaps stay unknown. 60/20/20 time partitions purge crossing outcomes and embargo one bar. Current-cost assumptions on final stored revisions are not historical broker fills.',
        'cost_sensitivity_basis':'Same admitted entry/exit prices and original price risk; double additional costs plus an extra allowance of two slippage units. This does not re-admit a portfolio at the stressed costs.',
        'holdout_scope':specification['scope']}
    for market,frames in frozen['datasets'].items():
        for frame in FRAMES:
            row=run_cohort(market,frame,frames.get(frame,[]),frames.get(HIGHER[frame],[]),frozen['scenarios'][market],
                {market:frozen['metadata'][market]} if market in frozen['metadata'] else None)
            if 'policies' in row:
                old_rows=prior[(market,frame)]['entry_records']
                expected=digest([{k:r.get(k) for k in AUDIT_FIELDS} for r in old_rows])
                row['baseline_reproduced']=row['policies']['baseline']['entry_audit_checksum']==expected
                if not row['baseline_reproduced']:raise ValueError('Baseline reproduction failed: '+market+' '+frame)
            report['cohorts'].append(row)
            atomic_json(out/'progress.json',{'completed':len(report['cohorts']),'total':sum(len(FRAMES) for _ in frozen['datasets']),'last_cohort':row})
            print(json.dumps({'market':market,'frame':frame,'baseline_reproduced':row.get('baseline_reproduced'),
                'policies':{p:r['summary']['resolved'] for p,r in row.get('policies',{}).items()}}),flush=True)
    report['created_us']=now_us();report['checksum']=digest(report)
    atomic_json(out/'study.json',report)
    atomic_json(ROOT/'artifacts/entry-variants-latest.json',{'report':(out/'study.json').relative_to(ROOT).as_posix(),'checksum':report['checksum']})
    print(json.dumps({'report':str(out/'study.json'),'checksum':report['checksum'],'promotion_allowed':False}),flush=True)

if __name__=='__main__':main()
