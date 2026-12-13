"""One economic-flow/native-path candidate on inspected development history.

Never changes the registered live flow trial. Model, feature, quality and target
contracts are frozen before new features are built; no automatic publication.
"""
import argparse
import asyncio
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import time

for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'

from .activity_candle_model import features as price_features,FEATURE_NAMES as PRICE_NAMES
from .flow_dynamics import read_dynamics,FEATURE_NAMES as FLOW_NAMES
from .native_distribution import DistributionForest,class_temperature
from .native_distribution_score import controls,predict,resources
from .native_distribution_study import protected
from .models import canonical,now_us
from .historical_direction import iso_us

MINUTE=60_000_000;PERIOD=5*MINUTE
CONFIG=dict(version='economic-flow-native-path-v1',instrument='delta:PAXGUSD',timeframe='5m',phase=4,
    start='2026-10-07T00:00:00Z',fit_end='2026-10-16T00:00:00Z',probability_end='2026-10-18T00:00:00Z',band_end='2026-10-19T00:00:00Z',end='2026-10-21T08:00:00Z',
    feature_names=PRICE_NAMES+FLOW_NAMES,price_only_control=PRICE_NAMES,
    forest=dict(n_estimators=64,max_depth=5,min_samples_leaf=20,max_features=.7,n_jobs=1,random_state=37),
    temperatures=[.7,1.,1.5,2.,3.],samples=64,
    native_target='Literal native NEXT unopened 5m own-open body; six subsequent native closes including current forming remainder',
    availability='Economic features require BOTH market and receipt time before cutoff; final candle context has unverified historical receipt delay',
    quality='Original sampled-flow admission checks plus >=80% fresh-book coverage in each 15/30/60/120/240 second subwindow. Diagnostics never become predictors.',
    exposure='Related price outcomes and the older flow cohort were inspected. Development only, never independent confirmation.',
    scope='One precommitted economic-feature hypothesis and matched price-only ablation. No test-selected model, thresholds or feature subset.',
    gate=dict(minimum_targets=1000,minimum_days=20,minimum_selected=100,minimum_selected_days=8,minimum_call_coverage=.05,confidence=.6,selected_lower=.55,maximum_ece=.08),
    publication='Never publish from this development screen or reset an existing prospective plan',execution_eligible=False)
CACHES=('data/candle-downloads/history-cache.sqlite3','data/forecast-minute-evaluation-20261021/history-cache.sqlite3')
ROOT=Path('data/forecast-economic-flow')


def register():
    names=('economic_flow_study.py','flow_dynamics.py','microstructure.py','activity_candle_model.py','trajectory_forecast.py',
           'native_distribution.py','native_distribution_score.py','candle_download.py','providers.py','models.py')
    core=dict(config=CONFIG,code={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names})
    identifier=hashlib.sha256(canonical(core).encode()).hexdigest()[:20];directory=ROOT/identifier
    directory.mkdir(parents=True,exist_ok=True);p=directory/'plan.json'
    if p.exists():
        plan=json.loads(p.read_text());assert plan['core']==core
    else:
        plan=dict(core=core,study_id=identifier,registered_us=now_us(),protected=protected())
        with p.open('x',encoding='utf-8') as f:f.write(canonical(plan))
    return directory,plan


def minute_rows():
    rows={};lo=iso_us(CONFIG['start'])-240*MINUTE;hi=iso_us(CONFIG['end'])
    for path in CACHES:
        with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
            db.execute('BEGIN')
            for s,o,h,l,c,v in db.execute('SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument=? AND frame=? AND start_s>=? AND start_s<? ORDER BY start_s',(CONFIG['instrument'],'1m',lo//1_000_000,hi//1_000_000)):
                if s*1_000_000 in rows:raise ValueError('Minute histories overlap; choose revisions explicitly')
                rows[s*1_000_000]=dict(start_us=s*1_000_000,end_us=s*1_000_000+MINUTE,open=o,high=h,low=l,close=c,volume=v)
    return rows


def native_rows(directory):
    with sqlite3.connect((directory/'native/history-cache.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        return {s*1_000_000:dict(open=o,high=h,low=l,close=c,volume=v) for s,o,h,l,c,v in db.execute('SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument=? AND frame=? ORDER BY start_s',(CONFIG['instrument'],'5m'))}


def resume_records(path):
    if not path.exists():return []
    raw=path.read_bytes();records=[];offset=0;lines=raw.splitlines(keepends=True)
    for i,line in enumerate(lines):
        try:record=json.loads(line)
        except (ValueError,UnicodeDecodeError):
            if i!=len(lines)-1:raise ValueError('Corrupt earlier derived observation; do not skip it')
            recovery=path.with_name('interrupted-tail-'+hashlib.sha256(line).hexdigest()[:16]+'.bin')
            if not recovery.exists():recovery.write_bytes(line)
            with path.open('r+b') as out:out.truncate(offset)
            break
        records.append(record);offset+=len(line)
    else:
        if raw and not raw.endswith(b'\n'):
            with path.open('ab') as out:out.write(b'\n')
    return records


def build(database,directory):
    prices=minute_rows();native=native_rows(directory);path=directory/'observations.jsonl';saved=[]
    if path.exists():saved=resume_records(path)
    origins=list(range(iso_us(CONFIG['start']),iso_us(CONFIG['end'])-6*PERIOD,PERIOD))
    if [r['parent'] for r in saved]!=origins[:len(saved)]:raise ValueError('Resumed economic-flow origins changed')
    reasons=Counter(r.get('reason','eligible') for r in saved)
    for j,parent in enumerate(origins[len(saved):],start=len(saved)):
        record=dict(parent=parent);known=[prices.get(t) for t in range(parent-240*MINUTE,parent,MINUTE)];prefix=[prices.get(t) for t in range(parent,parent+4*MINUTE,MINUTE)]
        f=price_features(known,prefix,parent) if all(known+prefix) else None
        if f is None:record['reason']='missing_price_context'
        else:
            try:r=read_dynamics(database,CONFIG['instrument'],parent,parent+4*MINUTE,sum(x['volume'] for x in prefix),f['mark'],f['scale'])
            except (TimeoutError,sqlite3.OperationalError):
                # A transient read failure must not silently censor this origin.
                raise RuntimeError('Economic read interrupted; rerun the same frozen job to resume')
            record['source_hash']=r['source_hash'];record['quality']={k:v for k,v in r['quality'].items() if k!='values'}
            if not r['quality']['eligible']:record['reason']=';'.join(r['quality']['reasons'])
            else:
                record.update(x=f['values']+r['values'],mark=f['mark'],scale=f['scale'],input_eligible=True)
                future=[native.get(parent+i*PERIOD) for i in range(6)]
                if not all(future):record['reason']='unknown_native_path'
                elif any(not all(math.isfinite(x[k]) for k in ('open','high','low','close','volume')) or not 0<x['low']<=min(x['open'],x['close'])<=max(x['open'],x['close'])<=x['high'] or x['volume']<0 for x in future):record['reason']='invalid_native_path'
                else:
                    opening=future[1]['open'];close=future[1]['close']
                    record.update(label=2 if close>opening else 0 if close<opening else 1,
                        path=[(opening-f['mark'])/f['scale'],*[(x['close']-f['mark'])/f['scale'] for x in future]],
                        previous=2 if known[-1]['close']>known[-1]['open'] else 0 if known[-1]['close']<known[-1]['open'] else 1)
        with path.open('a',encoding='utf-8') as out:out.write(canonical(record)+'\n')
        saved.append(record);reasons[record.get('reason','eligible')]+=1
        if j%100==0:print(canonical(dict(stage='economic_inputs',checked=j+1,total=len(origins),reasons=dict(reasons))),flush=True)
    return saved


def arrays(records):
    import numpy as np
    cuts=[iso_us(CONFIG[k]) for k in ('fit_end','probability_end','band_end','end')];result={}
    lower=iso_us(CONFIG['start'])
    for name,high in zip(('fit','probability','band','test'),cuts):
        candidates=[r for r in records if lower<=r['parent']<high and r['parent']+6*PERIOD<high]
        good=[r for r in candidates if 'path' in r]
        result[name]=dict(x=np.asarray([r['x'] for r in good],dtype='float32'),paths=np.asarray([r['path'] for r in good],dtype='float32'),
            labels=np.asarray([r['label'] for r in good],dtype='int8'),origins=np.asarray([r['parent'] for r in good],dtype='int64'),
            scales=np.asarray([r['scale'] for r in good]),previous=np.asarray([r['previous'] for r in good],dtype='int8'))
        lower=high
    return result


def fit_score(records,directory):
    import numpy as np
    from threadpoolctl import threadpool_limits
    from .forecast_error_analysis import paired_day_interval
    data=arrays(records);parts={k:len(v['x']) for k,v in data.items()}
    if min(parts.values())<20 or parts['fit']<60:
        return dict(status='insufficient_native_flow_history',partitions=parts,reliability_established=False,published=False)
    baseline=controls(data['fit']);outputs={};settings={}
    with threadpool_limits(limits=1):
        for name,width in (('price',len(PRICE_NAMES)),('economic',len(PRICE_NAMES)+len(FLOW_NAMES))):
            resources();d={k:{key:(value[:,:width] if key=='x' else value) for key,value in v.items()} for k,v in data.items()}
            train=d['fit'];forest=DistributionForest(**CONFIG['forest']).fit(train['x'],train['paths'],train['labels'])
            raw=np.asarray([forest.weights(leaf)[1] for leaf in forest.model.apply(d['probability']['x'])]);truth=d['probability']['labels']
            temperature=min(CONFIG['temperatures'],key=lambda t:float(-np.log(np.maximum(1e-12,class_temperature(raw,t)[np.arange(len(truth)),truth])).mean()))
            cal=predict(forest,d['band'],temperature,baseline);padding={}
            for label in ('candidate','frequency','transition'):
                values=np.sort(cal[label+'_exceedance']);padding[label]=float(values[min(len(values)-1,math.ceil(.8*(len(values)+1))-1)])
            outputs[name]=predict(forest,d['test'],temperature,baseline,padding);settings[name]=dict(temperature=temperature,padding=padding)
            trees=[]
            for tree in forest.model.estimators_:
                t=tree.tree_;trees.append(dict(left=t.children_left.tolist(),right=t.children_right.tolist(),feature=t.feature.tolist(),threshold=t.threshold.tolist()))
            metadata=dict(schema='economic-flow-native-distribution-v1',feature_names=CONFIG['feature_names'][:width],parameters=CONFIG['forest'],
                instrument=CONFIG['instrument'],timeframe='5m',phase=4,temperature=temperature,padding=padding,trees=trees,execution_eligible=False)
            (directory/(name+'-forest.json')).write_text(canonical(metadata))
            np.savez_compressed(directory/(name+'-donors.npz'),paths=forest.paths,labels=forest.labels,leaves=forest.model.apply(train['x']))
            print(canonical(dict(stage='economic_model_scored',model=name,partitions=parts)),flush=True)
    truth=data['test']['labels'];times=data['test']['origins'];scores={}
    for name,out in outputs.items():
        p=out['probabilities'];pred=p.argmax(axis=1);hit=pred==truth;selected=(p.max(axis=1)>=.6)&(pred!=1)
        scores[name]=dict(accuracy=float(hit.mean()),brier=float(((p-np.eye(3)[truth])**2).sum(axis=1).mean()),targets=len(truth),
            selected_calls=int(selected.sum()),selected_accuracy=float(hit[selected].mean()) if selected.any() else None,
            path={k:float(out['candidate_'+k].mean()) for k in ('energy','band_score','joint_coverage','width','mae')})
    a=outputs['economic'];b=outputs['price'];hit=(a['probabilities'].argmax(axis=1)==truth).astype(float)-(b['probabilities'].argmax(axis=1)==truth)
    loss=((b['probabilities']-np.eye(3)[truth])**2).sum(axis=1)-((a['probabilities']-np.eye(3)[truth])**2).sum(axis=1)
    intervals={key:paired_day_interval(values,times) for key,values in [('accuracy_gain',hit),('brier_gain',loss),
        ('energy_gain',b['candidate_energy']-a['candidate_energy']),('band_gain',b['candidate_band_score']-a['candidate_band_score'])]}
    np.savez_compressed(directory/'predictions.npz',origins=times,labels=truth,**{name+'_'+key:value for name,out in outputs.items() for key,value in out.items()})
    return dict(status='development_only',partitions=parts,days=len(np.unique(times//86400_000_000)),scores=scores,settings=settings,
        paired_intervals=intervals,reliability_established=False,published=False,
        limitation='Inspected development history; short test cannot establish fresh direction or path reliability')


def main():
    import psutil
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',default='data/observatory.sqlite3');p.add_argument('--download',action='store_true');p.add_argument('--register-only',action='store_true');args=p.parse_args()
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    directory,plan=register();print(canonical(dict(stage='registered',directory=str(directory))),flush=True)
    if args.register_only:return
    if (directory/'report.json').exists():raise ValueError('Do not overwrite a completed economic-flow study')
    if args.download:
        from .candle_download import download_candles
        result=asyncio.run(download_candles(str(directory/'native'),CONFIG['instrument'],['5m'],iso_us(CONFIG['start'])//1_000_000,iso_us(CONFIG['end'])//1_000_000))
        (directory/'native-download.json').write_text(canonical(result))
    records=build(args.database,directory);report=fit_score(records,directory)
    report.update(study_id=plan['study_id'],observations_sha256=hashlib.sha256((directory/'observations.jsonl').read_bytes()).hexdigest(),
        feature_names=CONFIG['feature_names'],protected_unchanged=protected()==plan['protected'],
        exclusions=dict(Counter(r.get('reason','eligible') for r in records)))
    (directory/'report.json').write_text(canonical(report));print(canonical(dict(stage='complete',report=report)),flush=True)


if __name__=='__main__':
    main()
