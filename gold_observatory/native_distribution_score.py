"""Frozen scoring for the native distribution forest; never activates a model."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import NormalDist
import time

for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'

from .native_distribution_study import CONFIG,read_rows,dataset,protected
from .native_distribution import DistributionForest,class_temperature,sample_paths,path_metrics
from .models import canonical

DAY=86_400_000_000


def resources():
    import psutil
    if psutil.virtual_memory().available<250*1024**2:raise MemoryError('Research paused below 250 MiB free; live capture retained')


def save_model(forest,directory,frame):
    import numpy as np
    trees=[]
    for estimator in forest.model.estimators_:
        t=estimator.tree_
        trees.append(dict(left=t.children_left.tolist(),right=t.children_right.tolist(),feature=t.feature.tolist(),threshold=t.threshold.tolist()))
    raw=canonical(dict(schema='native-distribution-forest-v1',trees=trees,parameters=CONFIG['forest'],execution_eligible=False)).encode()
    (directory/(frame+'-forest.json')).write_bytes(raw)
    # Numeric arrays only. Inference need not unpickle an estimator.
    np.savez_compressed(directory/(frame+'-donors.npz'),paths=forest.paths,labels=forest.labels,
        leaves=np.column_stack([forest.model.estimators_[j].apply(forest.x) for j in range(len(trees))]))
    return hashlib.sha256(raw).hexdigest()


def controls(train):
    import numpy as np
    uniform=np.ones(len(train['paths']))/len(train['paths']);result={}
    for name in ('frequency','transition'):
        groups={}
        for group in range(3):
            w=uniform if name=='frequency' else (train['previous']==group).astype(float)
            w=uniform if not w.sum() else w/w.sum()
            groups[group]=(sample_paths(train['paths'],w),np.bincount(train['labels'],weights=w,minlength=3))
        result[name]=groups
    return result


def predict(forest,data,temperature,baseline,padding=None):
    import numpy as np
    output={name:[] for name in ('probabilities','frequency','transition','candidate_energy','candidate_band_score','candidate_joint_coverage','candidate_width','candidate_mae',
        'frequency_energy','frequency_band_score','frequency_joint_coverage','frequency_width','frequency_mae',
        'transition_energy','transition_band_score','transition_joint_coverage','transition_width','transition_mae',
        'candidate_exceedance','frequency_exceedance','transition_exceedance')}
    leaves=forest.model.apply(data['x'])
    for i,leaf in enumerate(leaves):
        if i%128==0:resources()
        w,p=forest.weights(leaf,temperature);samples=sample_paths(forest.paths,w)
        output['probabilities'].append(p)
        for name,draw in [('candidate',samples),*[(name,baseline[name][int(data['previous'][i])][0]) for name in baseline]]:
            metrics=path_metrics(draw,data['paths'][i],(padding or {}).get(name,0.))
            for k,v in metrics.items():
                if k=='exceedance':output[name+'_'+k].append(v)
                else:output[name+'_'+k].append(v*float(data['scales'][i]) if k!='joint_coverage' else v)
        for name in baseline:output[name].append(baseline[name][int(data['previous'][i])][1])
        if i%1000==0:print(canonical(dict(stage='distribution_prediction',completed=i,total=len(leaves))),flush=True)
    return {k:np.asarray(v) for k,v in output.items()}


def interval(gain,times,alpha):
    import numpy as np
    keys=np.arange(times.min()//DAY,times.max()//DAY+1)
    sums=np.array([gain[times//DAY==d].sum() for d in keys]);counts=np.array([(times//DAY==d).sum() for d in keys])
    rng=np.random.default_rng(37);starts=rng.integers(0,len(keys),size=(CONFIG['gate']['bootstrap'],math.ceil(len(keys)/7)))
    ids=((starts[:,:,None]+np.arange(7))%len(keys)).reshape(len(starts),-1)[:,:len(keys)]
    n=counts[ids].sum(axis=1);draw=sums[ids].sum(axis=1)/np.maximum(1,n)
    return np.quantile(draw,[alpha/2,1-alpha/2]).tolist()


def wilson(hits,n,alpha):
    if not n:return 0.
    z=NormalDist().inv_cdf(1-alpha/2);p=hits/n
    return (p+z*z/(2*n)-z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n)


def evidence(data,out,coverage):
    import numpy as np
    y=data['labels'];p=out['probabilities'];times=data['origins'];pred=p.argmax(axis=1);hit=(pred==y).astype(float)
    selected=(p.max(axis=1)>=CONFIG['gate']['selected_confidence'])&(pred!=1)
    alpha=CONFIG['gate']['family_alpha']/(len(CONFIG['frames'])*len(CONFIG['primary_metrics']))
    losses=((p-np.eye(3)[y])**2).sum(axis=1);gains={};comparators={}
    for name in ('frequency','transition'):
        base=out[name];bhit=(base.argmax(axis=1)==y).astype(float);bloss=((base-np.eye(3)[y])**2).sum(axis=1)
        gains['brier_gain_'+name]=interval(bloss-losses,times,alpha)
        gains['all_hit_gain_'+name]=interval(hit-bhit,times,alpha)
        gains['selected_hit_gain_'+name]=interval((hit-bhit)[selected],times[selected],alpha) if selected.any() else None
        gains['energy_gain_'+name]=interval(out[name+'_energy']-out['candidate_energy'],times,alpha)
        gains['band_gain_'+name]=interval(out[name+'_band_score']-out['candidate_band_score'],times,alpha)
        comparators[name]=dict(accuracy=float(bhit.mean()),brier=float(bloss.mean()),
            path={k:float(out[name+'_'+k].mean()) for k in ('energy','band_score','joint_coverage','width','mae')})
    calls=int(selected.sum());correct=int(hit[selected].sum());days=len(np.unique(times//DAY))
    selected_days=len(np.unique(times[selected]//DAY));confidence=p.max(axis=1)[selected]
    ece=sum(abs(confidence[(confidence*10).astype(int)==b].sum()-hit[selected][(confidence*10).astype(int)==b].sum()) for b in range(11))/calls if calls else None
    block=interval(hit[selected],times[selected],alpha) if calls else [0.,0.]
    lower=min(wilson(correct,calls,alpha),block[0]);observed_coverage=out['candidate_joint_coverage']
    coverage_lower=min(wilson(int(observed_coverage.sum()),len(observed_coverage),alpha),interval(observed_coverage,times,alpha)[0])
    reasons=[];g=CONFIG['gate']
    if len(y)<g['minimum_targets'] or days<g['minimum_days']:reasons.append('insufficient_targets_or_days')
    if calls<g['minimum_selected'] or selected_days<g['minimum_selected_days'] or calls/len(y)<g['minimum_call_coverage']:reasons.append('insufficient_selected_calls_or_coverage')
    if lower<=g['minimum_selected_accuracy_lower']:reasons.append('selected_accuracy_not_established')
    if ece is None or ece>g['maximum_selected_ece']:reasons.append('selected_probabilities_not_calibrated')
    if coverage_lower<g['minimum_joint_coverage']:reasons.append('whole_grid_coverage_not_established')
    if coverage['input_coverage']<g['minimum_input_coverage']:reasons.append('insufficient_input_coverage')
    if coverage['unknown_fraction']>g['maximum_unknown_fraction']:reasons.append('too_many_unknown_outcomes')
    for k,v in gains.items():
        if v is None or v[0]<=0:reasons.append(k+'_not_established')
    return dict(targets=len(y),days=days,accuracy=float(hit.mean()),brier=float(losses.mean()),selected_calls=calls,
        selected_days=selected_days,call_coverage=calls/len(y),selected_accuracy=correct/calls if calls else None,
        selected_accuracy_lower=lower,selected_ece=ece,joint_coverage_lower=coverage_lower,
        path={k:float(out['candidate_'+k].mean()) for k in ('energy','band_score','joint_coverage','width','mae')},
        controls=comparators,family_adjusted_intervals=gains,data_coverage=coverage,reasons=reasons,
        independent_historical_criteria_passed=not reasons,live_reliability_established=False,execution_eligible=False)


def score(directory):
    import numpy as np
    import psutil
    from threadpoolctl import threadpool_limits
    directory=Path(directory);plan=json.loads((directory/'plan.json').read_text())
    if plan['core']['config']!=CONFIG:raise ValueError('Frozen protocol changed')
    for name,expected in plan['core']['code'].items():
        if hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()!=expected:raise ValueError('Frozen source changed: '+name)
    if protected()!=plan['protected']:raise ValueError('An active pointer changed after registration')
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    reports={}
    with threadpool_limits(limits=1):
        for frame in CONFIG['frames']:
            rp=directory/(frame+'-report.json')
            if rp.exists():reports[frame]=json.loads(rp.read_text());continue
            resources();rows,fingerprint=read_rows(directory/'native/history-cache.sqlite3',frame)
            d,rejected=dataset(rows,frame);del rows
            if min(len(d[k]['x']) for k in d)<300:raise ValueError('Insufficient chronological partitions')
            train=d['fit'];forest=DistributionForest(**CONFIG['forest']).fit(train['x'],train['paths'],train['labels']);forest.x=train['x']
            model_hash=save_model(forest,directory,frame);baseline=controls(train)
            leaves=forest.model.apply(d['probability']['x']);raw=np.array([forest.weights(leaf)[1] for leaf in leaves]);truth=d['probability']['labels']
            temperature=min(CONFIG['temperatures'],key=lambda t:float(-np.log(np.maximum(1e-12,class_temperature(raw,t)[np.arange(len(truth)),truth])).mean()))
            cal=predict(forest,d['band'],temperature,baseline);padding={}
            for name in ('candidate','frequency','transition'):
                v=np.sort(cal[name+'_exceedance']);rank=min(len(v)-1,math.ceil(.8*(len(v)+1))-1);padding[name]=float(v[rank])
            output=predict(forest,d['test'],temperature,baseline,padding)
            np.savez_compressed(directory/(frame+'-predictions.npz'),origins=d['test']['origins'],labels=d['test']['labels'],**output)
            report=dict(study_id=plan['study_id'],frame=frame,source_sha256=fingerprint,model_sha256=model_hash,temperature=temperature,
                padding=padding,partitions={k:len(v['x']) for k,v in d.items()},rejected=rejected,evidence=evidence(d['test'],output,rejected['test']),
                protected_unchanged=protected()==plan['protected'],published=False)
            rp.write_text(canonical(report));reports[frame]=report
            print(canonical(dict(stage='scored',frame=frame,evidence=report['evidence'])),flush=True)
            del d,forest,cal,output
    (directory/'report.json').write_text(canonical(dict(study_id=plan['study_id'],frames=reports,live_reliability_established=False,published=False)))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--study',required=True);args=p.parse_args();score(args.study)
