"""Availability-aware chronological development fit, never independent proof.

The calendar study had only 17 pooled probability cases and did not train.
This separate protocol is registered after inspecting input availability. Its
boundaries use input eligibility only, and whole paths are purged at boundaries.
No quality/confidence/reliability gate is weakened. Inspected history is never
represented as independent confirmation, regardless of the measured hit rate.
"""
import os
for _name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[_name]='1'
import hashlib,json,math
from pathlib import Path
import numpy as np
from .economic_direction_study import CONFIG as ORIGINAL,ASSETS,PRICE_NAMES,PERIOD,subset
from .economic_direction_model import EconomicDirectionForest
from .native_distribution import class_temperature
from .native_distribution_score import controls,predict,resources
from .native_distribution_study import protected
from .models import canonical,now_us,iso_us

CONFIG={**ORIGINAL,'version':'economic-direction-availability-development-v1',
        'partition_policy':'40/20/20/20 percent of unique receipt-causal input-eligible origins, grouped across assets; whole six-close path purged before each boundary',
        'exposure':'Protocol follows calendar-fit failure and metadata inspection. All October evidence is development-only; no publication or reliability certificate.'}
SOURCES=(Path('data/forecast-economic-flow/ac54e64a299f6307c903/observations.jsonl'),
         Path('data/forecast-economic-direction/424b06f9df5d6a4be114/btc-observations.jsonl'))
ROOT=Path('data/forecast-economic-direction-development')


def boundaries(records):
    times=sorted({r['parent'] for asset in records for r in asset if r.get('input_eligible')})
    if len(times)<100:raise ValueError('Too few input-eligible origin groups')
    return [times[int(len(times)*fraction)] for fraction in (.4,.6,.8)]+[iso_us(CONFIG['end'])]


def datasets(records,cuts):
    result={};lower=iso_us(CONFIG['start'])
    for name,upper in zip(('fit','probability','band','test'),cuts):
        rows=[{**r,'asset':asset} for asset,items in enumerate(records) for r in items
              if r.get('input_eligible') and 'path' in r and lower<=r['parent'] and r['parent']+6*PERIOD<upper]
        result[name]=dict(x=np.asarray([r['x'][:len(PRICE_NAMES)]+[float(r['asset'])]+r['x'][len(PRICE_NAMES):] for r in rows],dtype='float32'),
            paths=np.asarray([r['path'] for r in rows],dtype='float32'),labels=np.asarray([r['label'] for r in rows],dtype='int8'),
            assets=np.asarray([r['asset'] for r in rows],dtype='int8'),origins=np.asarray([r['parent'] for r in rows],dtype='int64'),
            scales=np.asarray([r['scale'] for r in rows]),previous=np.asarray([r['previous'] for r in rows],dtype='int8'))
        lower=upper
    return result


def register(records):
    cuts=boundaries(records)
    names=('economic_direction_development.py','economic_direction_model.py','economic_direction_study.py','native_distribution.py','native_distribution_score.py')
    core=dict(config=CONFIG,cutoffs_us=cuts,
        code={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names},
        sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES})
    identifier=hashlib.sha256(canonical(core).encode()).hexdigest()[:20];directory=ROOT/identifier
    directory.mkdir(parents=True,exist_ok=True);path=directory/'plan.json'
    if path.exists():
        saved=json.loads(path.read_text());assert canonical(saved['core'])==canonical(core)
    else:
        saved=dict(core=core,study_id=identifier,registered_us=now_us(),protected=protected())
        with path.open('x',encoding='utf-8') as out:out.write(canonical(saved))
    return directory,saved


def fit_score(data,directory):
    import numpy as np
    from threadpoolctl import threadpool_limits
    from .forecast_error_analysis import paired_day_interval
    parts={k:{ASSETS[a]:int((v['assets']==a).sum()) for a in range(2)} for k,v in data.items()}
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
    records=[[json.loads(line) for line in p.open()] for p in SOURCES]
    directory,plan=register(records);print(canonical(dict(stage='registered',directory=str(directory),cutoffs_us=plan['core']['cutoffs_us'])),flush=True)
    if (directory/'report.json').exists():raise ValueError('Completed study cannot be overwritten')
    if protected()!=plan['protected']:raise ValueError('Active pointers changed')
    result=fit_score(datasets(records,plan['core']['cutoffs_us']),directory)
    result.update(study_id=plan['study_id'],protected_unchanged=protected()==plan['protected'],
                  independent_confirmation=False,partition_policy=CONFIG['partition_policy'])
    (directory/'report.json').write_text(canonical(result));print(canonical(dict(stage='completed',report=result)),flush=True)


if __name__=='__main__':main()
