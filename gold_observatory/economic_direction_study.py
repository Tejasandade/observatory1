"""Frozen BTC/PAXG economic-direction development study. Never publishes."""
import os
for _name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

import argparse
import asyncio
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sqlite3

from .activity_candle_model import features as price_features, FEATURE_NAMES as PRICE_NAMES
from .flow_dynamics import read_dynamics, FEATURE_NAMES as FLOW_NAMES
from .economic_direction_model import EconomicDirectionForest
from .economic_flow_study import resume_records
from .native_distribution import target, class_temperature
from .native_distribution_score import controls, predict, resources
from .native_distribution_study import protected
from .models import canonical, now_us, iso_us

MINUTE=60_000_000
PERIOD=5*MINUTE
ROOT=Path('data/forecast-economic-direction')
PAXG=Path('data/forecast-economic-flow/ac54e64a299f6307c903/observations.jsonl')
BTC_MINUTES=Path('data/forecast-recent-intervals/history-cache.sqlite3')
ASSETS=('delta:PAXGUSD','delta:BTCUSD')
CONFIG=dict(version='economic-direction-pooled-v1',assets=ASSETS,timeframe='5m',phase=4,
    start='2026-10-07T00:00:00Z',fit_end='2026-10-16T00:00:00Z',probability_end='2026-10-18T00:00:00Z',band_end='2026-10-19T00:00:00Z',end='2026-10-21T08:00:00Z',
    feature_names=PRICE_NAMES+['asset_identity']+FLOW_NAMES,
    forest=dict(n_estimators=64,max_depth=5,min_samples_leaf=20,max_features=.7,n_jobs=1,random_state=37),
    temperatures=[.7,1.,1.5,2.,3.],
    hypothesis='Direct native-body classification with shared normalized partitions and same-asset intact path donors. No class balancing.',
    quality='Unchanged economic-flow admission. Both receipt and market clocks must be known by cutoff. No health metrics as predictors.',
    calibration='Shared normalized temperature and path-padding hypothesis. Per-asset support remains separately reported; scarce support never becomes proof.',
    exposure='Inspected October development period, not independent confirmation; no publication, threshold search or future-plan reset.',
    target='Literal next unopened 5m candle own-open body, plus six subsequent closes from the current forming remainder.',
    minimum_fit=60,minimum_pooled_calibration=20,
    minimum_asset_calibration=40,minimum_asset_band_calibration=40,
    confidence=.6,minimum_test_targets=1000,minimum_test_days=20,
    known_limitation='Final minute price revisions have unverified historical receipt latency.',
    execution_eligible=False)


def register():
    names=('economic_direction_study.py','economic_direction_model.py','flow_dynamics.py','microstructure.py',
           'activity_candle_model.py','native_distribution.py','native_distribution_score.py','economic_flow_study.py')
    core=dict(config=CONFIG,code={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names},
              paxg_observations_sha256=hashlib.sha256(PAXG.read_bytes()).hexdigest(),
              btc_minute_source=str(BTC_MINUTES),paxg_source=str(PAXG))
    identifier=hashlib.sha256(canonical(core).encode()).hexdigest()[:20]
    directory=ROOT/identifier;directory.mkdir(parents=True,exist_ok=True);path=directory/'plan.json'
    if path.exists():
        saved=json.loads(path.read_text());assert canonical(saved['core'])==canonical(core)
    else:
        saved=dict(core=core,study_id=identifier,registered_us=now_us(),protected=protected())
        with path.open('x',encoding='utf-8') as out:out.write(canonical(saved))
    return directory,saved


def btc_minutes():
    with sqlite3.connect(BTC_MINUTES.resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
        db.execute('BEGIN')
        rows=db.execute('SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument=? AND frame=? AND start_s>=? AND start_s<? ORDER BY start_s',
            (ASSETS[1],'1m',(iso_us(CONFIG['start'])-240*MINUTE)//1_000_000,iso_us(CONFIG['end'])//1_000_000)).fetchall()
    return {s*1_000_000:dict(start_us=s*1_000_000,end_us=s*1_000_000+MINUTE,open=o,high=h,low=l,close=c,volume=v) for s,o,h,l,c,v in rows}


def build(database,directory):
    path=directory/'btc-observations.jsonl';saved=resume_records(path);prices=btc_minutes()
    (directory/'btc-minute-context.json').write_text(canonical(dict(rows=len(prices),
        sha256=hashlib.sha256(canonical(prices).encode()).hexdigest(),basis='Frozen cache; no revision merging')))
    native={}
    with sqlite3.connect((directory/'native/history-cache.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        for s,o,h,l,c,v in db.execute('SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument=? AND frame=? ORDER BY start_s',(ASSETS[1],'5m')):
            native[s*1_000_000]=dict(start_us=s*1_000_000,end_us=s*1_000_000+PERIOD,open=o,high=h,low=l,close=c,volume=v)
    origins=list(range(iso_us(CONFIG['start']),iso_us(CONFIG['end'])-6*PERIOD,PERIOD))
    if [r['parent'] for r in saved]!=origins[:len(saved)]:raise ValueError('Resumed origin grid changed')
    reasons=Counter(r.get('reason','eligible') for r in saved)
    for j,parent in enumerate(origins[len(saved):],start=len(saved)):
        r=dict(parent=parent);known=[prices.get(t) for t in range(parent-240*MINUTE,parent,MINUTE)];prefix=[prices.get(t) for t in range(parent,parent+4*MINUTE,MINUTE)]
        f=price_features(known,prefix,parent) if all(known+prefix) else None
        if f is None:r['reason']='missing_price_context'
        else:
            result=read_dynamics(database,ASSETS[1],parent,parent+4*MINUTE,sum(c['volume'] for c in prefix),f['mark'],f['scale'])
            r.update(quality={k:v for k,v in result['quality'].items() if k!='values'},source_hash=result['source_hash'])
            if not result['quality']['eligible']:r['reason']=';'.join(result['quality']['reasons'])
            else:
                r.update(input_eligible=True,x=f['values']+result['values'],mark=f['mark'],scale=f['scale'])
                future=[native.get(parent+i*PERIOD) for i in range(6)]
                if not all(future):r['reason']='unknown_native_path'
                else:
                    try:
                        route,label=target(future,parent,PERIOD,f['mark'],f['scale'])
                        previous=2 if known[-1]['close']>known[-1]['open'] else 0 if known[-1]['close']<known[-1]['open'] else 1
                        r.update(path=route,label=label,previous=previous)
                    except ValueError:r['reason']='invalid_native_path'
        with path.open('a',encoding='utf-8') as out:out.write(canonical(r)+'\n')
        saved.append(r);reasons[r.get('reason','eligible')]+=1
        if j%100==0:print(canonical(dict(stage='btc_economic_inputs',checked=j+1,total=len(origins),reasons=dict(reasons))),flush=True)
    return [resume_records(PAXG),saved]


def arrays(all_records):
    import numpy as np
    cuts=[iso_us(CONFIG[k]) for k in ('fit_end','probability_end','band_end','end')]
    result={};lower=iso_us(CONFIG['start'])
    for name,upper in zip(('fit','probability','band','test'),cuts):
        rows=[{**r,'asset':asset} for asset,records in enumerate(all_records) for r in records
              if 'path' in r and lower<=r['parent'] and r['parent']+6*PERIOD<upper]
        result[name]=dict(x=np.asarray([r['x'][:len(PRICE_NAMES)]+[float(r['asset'])]+r['x'][len(PRICE_NAMES):] for r in rows],dtype='float32'),
            paths=np.asarray([r['path'] for r in rows],dtype='float32'),labels=np.asarray([r['label'] for r in rows],dtype='int8'),
            assets=np.asarray([r['asset'] for r in rows],dtype='int8'),origins=np.asarray([r['parent'] for r in rows],dtype='int64'),
            scales=np.asarray([r['scale'] for r in rows]),previous=np.asarray([r['previous'] for r in rows],dtype='int8'))
        lower=upper
    return result


def subset(data,asset,width):
    mask=data['assets']==asset
    return {key:value[mask,:width] if key=='x' else value[mask] for key,value in data.items()}


def fit_score(records,directory):
    import numpy as np
    from threadpoolctl import threadpool_limits
    from .forecast_error_analysis import paired_day_interval
    data=arrays(records);parts={k:{ASSETS[a]:int((v['assets']==a).sum()) for a in range(2)} for k,v in data.items()}
    if len(data['fit']['x'])<CONFIG['minimum_fit'] or any(len(data[k]['x'])<CONFIG['minimum_pooled_calibration'] for k in ('probability','band','test')):
        return dict(status='insufficient_pooled_history',partitions=parts,reliability_established=False,published=False)
    output={};settings={}
    with threadpool_limits(limits=1):
        for name,width in [('price',len(PRICE_NAMES)+1),('economic',len(CONFIG['feature_names']))]:
            resources();train=data['fit'];forest=EconomicDirectionForest(**CONFIG['forest']).fit(train['x'][:,:width],train['paths'],train['labels'],train['assets'])
            views={a:forest.for_asset(a) for a in range(2)};raw=[];truth=[];baselines={}
            for a,view in views.items():
                cal=subset(data['probability'],a,width);baselines[a]=controls(subset(train,a,width))
                raw.extend(view.weights(leaf)[1] for leaf in view.model.apply(cal['x']))
                truth.extend(cal['labels'])
            raw=np.asarray(raw);truth=np.asarray(truth,dtype=int)
            temperature=min(CONFIG['temperatures'],key=lambda t:float(-np.log(np.maximum(1e-12,class_temperature(raw,t)[np.arange(len(truth)),truth])).mean()))
            band={a:predict(view,subset(data['band'],a,width),temperature,baselines[a]) for a,view in views.items()}
            padding={}
            for label in ('candidate','frequency','transition'):
                values=np.sort(np.concatenate([v[label+'_exceedance'] for v in band.values()]));padding[label]=float(values[min(len(values)-1,math.ceil(.8*(len(values)+1))-1)])
            output[name]={a:predict(view,subset(data['test'],a,width),temperature,baselines[a],padding) for a,view in views.items()}
            settings[name]=dict(temperature=temperature,normalized_padding=padding)
            trees=[]
            for estimator in forest.model.estimators_:
                t=estimator.tree_;trees.append(dict(left=t.children_left.tolist(),right=t.children_right.tolist(),feature=t.feature.tolist(),threshold=t.threshold.tolist()))
            (directory/(name+'-forest.json')).write_text(canonical(dict(schema='economic-direction-research-v1',feature_names=CONFIG['feature_names'][:width],trees=trees,settings=settings[name],execution_eligible=False)))
            np.savez_compressed(directory/(name+'-donors.npz'),paths=forest.paths,labels=forest.labels,assets=forest.assets,leaves=forest.model.apply(train['x'][:,:width]))
            print(canonical(dict(stage='direct_direction_scored',model=name,partitions=parts)),flush=True)
    scores={}
    for a,asset in enumerate(ASSETS):
        truth=subset(data['test'],a,len(CONFIG['feature_names']))['labels'];times=data['test']['origins'][data['test']['assets']==a];scores[asset]={}
        for name in output:
            out=output[name][a];p=out['probabilities'];hit=p.argmax(axis=1)==truth;selected=(p.max(axis=1)>=CONFIG['confidence'])&(p.argmax(axis=1)!=1)
            scores[asset][name]=dict(targets=len(truth),days=len(np.unique(times//86_400_000_000)),accuracy=float(hit.mean()),
                brier=float(((p-np.eye(3)[truth])**2).sum(axis=1).mean()),selected_calls=int(selected.sum()),selected_accuracy=float(hit[selected].mean()) if selected.any() else None,
                controls={k:float((out[k].argmax(axis=1)==truth).mean()) for k in ('frequency','transition')},
                path={k:float(out['candidate_'+k].mean()) for k in ('energy','band_score','joint_coverage','width','mae')})
            np.savez_compressed(directory/(name+'-'+str(a)+'-predictions.npz'),origins=times,labels=truth,**out)
        econ=output['economic'][a];price=output['price'][a]
        loss=lambda p:((p-np.eye(3)[truth])**2).sum(axis=1)
        scores[asset]['paired_day_intervals']={
            'accuracy_gain':paired_day_interval((econ['probabilities'].argmax(axis=1)==truth).astype(float)-(price['probabilities'].argmax(axis=1)==truth),times),
            'brier_gain':paired_day_interval(loss(price['probabilities'])-loss(econ['probabilities']),times),
            'path_energy_gain':paired_day_interval(price['candidate_energy']-econ['candidate_energy'],times)}
        scores[asset]['asset_calibration_supported']=parts['probability'][asset]>=CONFIG['minimum_asset_calibration'] and parts['band'][asset]>=CONFIG['minimum_asset_band_calibration']
    return dict(status='development_only',partitions=parts,settings=settings,scores=scores,reliability_established=False,published=False,
        limitation='Inspected, short historical cohort; shared calibration is a hypothesis, not per-asset proof. Point gains cannot authorize deployment.')


def main():
    import psutil
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',default='data/observatory.sqlite3');parser.add_argument('--download',action='store_true');parser.add_argument('--register-only',action='store_true');args=parser.parse_args()
    directory,plan=register();print(canonical(dict(stage='registered',directory=str(directory))),flush=True)
    if args.register_only:return
    if (directory/'report.json').exists():raise ValueError('Completed study cannot be overwritten')
    if protected()!=plan['protected']:raise ValueError('Protected active models or future plans changed')
    if args.download:
        from .candle_download import download_candles
        result=asyncio.run(download_candles(str(directory/'native'),ASSETS[1],['5m'],iso_us(CONFIG['start'])//1_000_000,iso_us(CONFIG['end'])//1_000_000))
        (directory/'native-download.json').write_text(canonical(result))
    records=build(args.database,directory);report=fit_score(records,directory)
    report.update(study_id=plan['study_id'],protected_unchanged=protected()==plan['protected'],
        exclusions={asset:dict(Counter(r.get('reason','eligible') for r in rows)) for asset,rows in zip(ASSETS,records)},
        observation_hashes={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in (PAXG,directory/'btc-observations.jsonl')})
    (directory/'report.json').write_text(canonical(report));print(canonical(dict(stage='completed',report=report)),flush=True)


if __name__=='__main__':main()
