"""Frozen-model comparison on later final-revision candles; never train or publish."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path

from .forecast_study import read_cache, metrics, temperature
from .research_models import validate_bundle
from .research_features import features, portable_predict, label
from .models import canonical


def bundle(directory,frame):
    manifest=json.loads((directory/'manifest.json').read_text())
    metadata=manifest['files'][frame];raw=(directory/metadata['file']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=metadata['sha256']:
        raise ValueError('Comparison model hash mismatch')
    return validate_bundle(json.loads(gzip.decompress(raw)))


def compare(champion,challenger,rows,frame,steps):
    import numpy as np
    if champion['tick_size']!=challenger['tick_size']:
        raise ValueError('Models must use the same verified tick')
    tick=champion['tick_size'];stride=max(steps)
    heads=['candle_2']+['direction_'+str(s) for s in steps]
    records={h:[] for h in heads};skipped=0
    cutoff=max(champion['partitions']['test_end_us'],challenger['partitions']['test_end_us'])
    if len(rows) and int(rows[0]['start_us'])<=cutoff:
        raise ValueError('New evaluation period overlaps development or previous tests')
    for origin in range(59,len(rows)-stride,stride):
        window=rows[origin-59:origin+1];future=rows[origin+1:origin+stride+1]
        if any(int(a['end_us'])!=int(b['start_us']) for a,b in zip(rows[origin:origin+stride],future)):
            skipped+=1;continue
        f=features(window,tick)
        if not f:
            skipped+=1;continue
        if any(sum(v<lo or v>hi for v,lo,hi in zip(f['values'][:12],m['feature_low'][:12],m['feature_high'][:12]))>5 for m in (champion,challenger)):
            skipped+=1;continue
        now=int(window[-1]['end_us'])
        for name in heads:
            step=int(name.split('_')[-1]);bar=future[step-1]
            change=float(bar['close']-bar['open']) if name.startswith('candle') else float(bar['close'])-f['reference']
            actual=label(change,tick if name.startswith('candle') else f['neutral_band'])
            p=[]
            for model in (champion,challenger):
                head=model['heads'][name]
                p.append(temperature(np.asarray([portable_predict(head['model'],f['values'])]),head['temperature'])[0])
            records[name].append((now,actual,p[0],p[1]))
    report={'skipped_origins':skipped,'heads':{}}
    for name,values in records.items():
        if not values:continue
        origins=np.asarray([v[0] for v in values]);y=np.asarray([v[1] for v in values]);a=np.asarray([v[2] for v in values]);b=np.asarray([v[3] for v in values])
        base=np.tile(champion['heads'][name]['baseline'],(len(values),1))
        am=metrics(a,y,origins,base);bm=metrics(b,y,origins,base);paired=metrics(b,y,origins,a)
        passed=(len(values)>=300 and paired['improvement_interval95'][0]>1e-6
                and bm['improvement_interval95'][0]>1e-6)
        report['heads'][name]={'origins':len(values),'champion':am,'challenger':bm,
            'challenger_minus_champion_brier_improvement95':paired['improvement_interval95'],
            'candidate_improves_both_baselines':bool(passed),'published':False,
            'basis':'Candle colour is close versus open by one tick. Direction uses the fitted ATR neutral band. Origins share the same inputs; UTC-day bootstrap preserves within-day dependence.'}
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--champion',required=True);parser.add_argument('--challenger',required=True)
    parser.add_argument('--cache',required=True);parser.add_argument('--plan',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();output=Path(args.output)
    if output.exists():raise ValueError('Comparison results are immutable; choose a new experiment, not an overwrite')
    if os.name=='nt':
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x00004000)
    from threadpoolctl import threadpool_limits
    plan_path=Path(args.plan);plan=json.loads(plan_path.read_text())
    report={'plan_sha256':hashlib.sha256(plan_path.read_bytes()).hexdigest(),
            'champion':str(args.champion),'challenger':str(args.challenger),
            'frames':{},'execution_eligible':False,'published':False,
            'limitations':plan['limitations'],'no_retuning_after_new_outcomes':True}
    with threadpool_limits(limits=1):
        for frame in plan['frames']:
            rows,audit=read_cache(args.cache,frame)
            result=compare(bundle(Path(args.champion),frame),bundle(Path(args.challenger),frame),rows,frame,plan['target_steps'][frame])
            report['frames'][frame]={'audit':audit,**result}
    output.write_text(canonical(report)+'\n',encoding='utf-8')
    print(canonical({'output':str(output),'published':False,'frames':{f:{k:{'origins':h['origins'],'candidate_improves_both_baselines':h['candidate_improves_both_baselines'],'champion_brier':h['champion']['brier'],'challenger_brier':h['challenger']['brier']} for k,h in r['heads'].items()} for f,r in report['frames'].items()}}))


if __name__=='__main__':main()
