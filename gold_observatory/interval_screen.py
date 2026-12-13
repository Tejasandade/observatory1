"""One frozen historical screen of price vs higher-timeframe context.

All 101 intervals are profiled; only sufficient chronological partitions fit.
Final-revision, previously inspected history is exploratory, never live proof.
No weights are exported and no forecast model is replaced by this runner.
"""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import time
import warnings
from pathlib import Path

for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'

import numpy as np

from .models import canonical, iso_us, now_us
from .timeframes import VIEW_FRAMES, bounds
from .historical_direction import read_sources, metrics, evidence

CONFIG=dict(version='calendar-context-screen-v1',instrument='delta:PAXGUSD',
    frames=list(VIEW_FRAMES),target='Next unopened candle (step 2) close minus its own open, +/-0.01 flat band',
    fit_end='2026-08-01T00:00:00Z',calibration_end='2026-09-01T00:00:00Z',
    test_end='2026-10-21T08:00:00Z',minimum_fit=600,minimum_calibration=100,minimum_test=200,
    maximum_fit=16000,maximum_calibration=4000,maximum_test=4000,
    estimator='StandardScaler + LogisticRegression C=0.1, max_iter=500, seed=23',
    models=['price_control','higher_context','training_frequency'],
    context='Three next larger canonical UTC intervals, completed candles only; unavailable context has a separate mask',
    canonical_context=['5m','15m','1h','4h','1d','1w','1M','3M','12M'],
    temperatures=[.7,1.,1.5,2.,3.],calibration_metric='multiclass Brier, prior calibration only',
    sample='Evenly spaced within each chronological partition, selected without labels; coverage applies to sampled targets',
    confidence_threshold=.6,minimum_selected_coverage=.05,minimum_total_targets=500,minimum_test_days=20,
    minimum_selected_calls=500,minimum_selected_days=20,minimum_accuracy_lower=.55,
    maximum_selected_ece=.08,bootstrap_days=7,bootstrap_repetitions=2000,
    family_alpha=.05/101,seed=23,
    promotion='Never export, publish or certify a model from this exploratory screen',
    availability='Final cached revisions, causal event-time reconstruction; historical receipt-time availability is not certified',
    prior_exposure='Related dates and outcomes were already inspected in project research; this is not independent confirmation')
PATHS=['data/candle-downloads/history-cache.sqlite3','data/forecast-minute-evaluation-20261021/history-cache.sqlite3']


def seconds(frame):
    return VIEW_FRAMES[frame][0] or int(frame[:-1])*31*86400


def frame_key(frame):
    return frame[:-1]+'-'+{'m':'minutes','h':'hours','d':'days','w':'weeks','M':'months'}[frame[-1]]


def resample(source,frame):
    if not len(source):return source[:0]
    if frame=='1m':return source
    if frame.endswith('M') or frame=='1w':
        source=resample(source,'1d')
        pairs=np.array([bounds(int(t),frame) for t in source['start_us']],dtype='int64')
        if not len(pairs):return source[:0]
        starts,ends=pairs[:,0],pairs[:,1];unit=86400_000_000
    else:
        unit=60_000_000;length=seconds(frame)*1_000_000
        starts=source['start_us']//length*length;ends=starts+length
    ids=np.r_[0,np.flatnonzero(np.diff(starts))+1];last=np.r_[ids[1:]-1,len(source)-1]
    complete=(source['start_us'][ids]==starts[ids])&(source['end_us'][last]==ends[last])
    complete&=(last-ids+1)*unit==ends[last]-starts[ids]
    # Count and endpoints alone are safe only with unique ordered base rows.
    if len(source)>1 and (np.diff(source['start_us'])<=0).any():raise ValueError('Duplicate or unordered base history')
    result=np.empty(len(ids),dtype=source.dtype)
    result['start_us']=starts[ids];result['end_us']=ends[last]
    result['open']=source['open'][ids];result['close']=source['close'][last]
    result['high']=np.maximum.reduceat(source['high'],ids);result['low']=np.minimum.reduceat(source['low'],ids)
    result['volume']=np.add.reduceat(source['volume'],ids)
    if 'received_us' in result.dtype.names:result['received_us']=np.maximum.reduceat(source['received_us'],ids)
    return result[complete]


def subsample(ids,maximum):
    return ids if len(ids)<=maximum else ids[np.linspace(0,len(ids)-1,maximum).astype(int)]


def examples(data,context,frame):
    ids=np.arange(20,len(data)-2)
    if not len(ids):return None
    discontinuity=np.r_[0,np.cumsum(data['end_us'][:-1]!=data['start_us'][1:])]
    ids=ids[(discontinuity[ids+2]-discontinuity[ids-20])==0]
    origins=data['end_us'][ids];label_ends=data['end_us'][ids+2]
    fit_end,cal_end,test_end=(iso_us(CONFIG[k]) for k in ('fit_end','calibration_end','test_end'))
    groups=[subsample(np.flatnonzero(label_ends<fit_end),CONFIG['maximum_fit']),
        subsample(np.flatnonzero((origins>=fit_end)&(label_ends<cal_end)),CONFIG['maximum_calibration']),
        subsample(np.flatnonzero((origins>=cal_end)&(label_ends<test_end)),CONFIG['maximum_test'])]
    counts=[len(g) for g in groups]
    if any(n<CONFIG[k] for n,k in zip(counts,('minimum_fit','minimum_calibration','minimum_test'))):
        return dict(status='insufficient_partitions',counts=dict(zip(('fit','calibration','test'),counts)),complete_bars=len(data))
    positions=np.concatenate(groups);ids=ids[positions]
    block=data[ids[:,None]+np.arange(-20,1)]
    scale=np.maximum(.01,(block['high']-block['low']).mean(axis=1))
    c=block['close'][:,-1];o=block['open'][:,-1];span=np.maximum(.01,block['high'][:,-1]-block['low'][:,-1])
    mean_volume=np.nanmean(block['volume'],axis=1);last_volume=block['volume'][:,-1]
    known=np.isfinite(last_volume)&np.isfinite(mean_volume)&(mean_volume>0)
    x=np.column_stack([(c-block['close'][:,-1-lag])/scale for lag in (1,3,6,20)]+
        [(c-o)/scale,(c-block['low'][:,-1])/span-.5,span/scale,
         np.log1p(np.divide(last_volume,mean_volume,out=np.zeros(len(ids)),where=known)),known.astype(float),
         np.sin(data['end_us'][ids]/86400e6*2*np.pi),np.cos(data['end_us'][ids]/86400e6*2*np.pi)])
    own=x.shape[1]
    larger=[f for f in CONFIG['canonical_context'] if seconds(f)>seconds(frame)][:3]
    larger+=['']*(3-len(larger));origin=data['end_us'][ids]
    for name in larger:
        values=np.zeros((len(ids),5))
        if name:
            source=context[name];j=np.searchsorted(source['end_us'],origin,side='right')-1
            safe=np.maximum(3,j)
            if len(source)>=4:
                safe=np.minimum(safe,len(source)-1)
                valid=(j>=3)&(source['end_us'][safe-3]==source['start_us'][safe-2])
                valid&=(source['end_us'][safe-2]==source['start_us'][safe-1])&(source['end_us'][safe-1]==source['start_us'][safe])
                v=source[safe];s=np.maximum(.01,v['high']-v['low'])
                values[:,0]=(v['close']-source['close'][safe-3])/scale
                values[:,1]=(v['close']-v['open'])/scale
                values[:,2]=(v['close']-v['low'])/s-.5
                values[:,3]=s/scale;values[:,4]=1
                values[~valid]=0
        x=np.column_stack([x,values])
    if not np.isfinite(x).all():raise ValueError('Nonfinite interval features')
    change=data['close'][ids+2]-data['open'][ids+2]
    y=np.where(change>.01,2,np.where(change<-.01,0,1)).astype('int8')
    parts={};start=0
    for name,count in zip(('fit','calibration','test'),counts):parts[name]=np.arange(start,start+count);start+=count
    assert label_ends[positions][parts['fit']].max()<origin[parts['calibration']].min()
    assert label_ends[positions][parts['calibration']].max()<origin[parts['test']].min()
    return dict(status='ready',x=x,own=own,targets=y,origins=origin,label_ends=label_ends[positions],parts=parts,
        counts=dict(zip(('fit','calibration','test'),counts)),complete_bars=len(data),context_frames=larger)


def fit(data,width):
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.exceptions import ConvergenceWarning
    from .forecast_study import temperature
    x,y,parts=data['x'],data['targets'],data['parts']
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=500,random_state=23))
    with warnings.catch_warnings():
        warnings.simplefilter('error',ConvergenceWarning)
        model.fit(x[parts['fit'],:width],y[parts['fit']])
    def probability(ids):
        p=np.zeros((len(ids),3));p[:,model[-1].classes_]=model.predict_proba(x[ids,:width]);return p
    cal=probability(parts['calibration']);truth=np.eye(3)[y[parts['calibration']]]
    t=min(CONFIG['temperatures'],key=lambda t:float(((temperature(cal,t)-truth)**2).sum(axis=1).mean()))
    return temperature(probability(parts['test']),t),dict(features=width,temperature=t,solver_iterations=int(model[-1].n_iter_.max()))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--register-only',action='store_true');args=parser.parse_args()
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p
        k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(),0x4000):raise OSError('Research priority change failed')
    source,audits=read_sources(PATHS)
    code={f:hashlib.sha256((Path(__file__).parent/f).read_bytes()).hexdigest()
        for f in ('interval_screen.py','historical_direction.py','forecast_study.py','timeframes.py')}
    manifests={f:hashlib.sha256(Path('data/forecast-research',f).read_bytes()).hexdigest() for f in ('minute-current.json','flow-current.json')}
    plan=dict(config=CONFIG,sources=audits,code_sha256=code,live_manifests_sha256=manifests,
        runtime={n:importlib.metadata.version(n) for n in ('numpy','scipy','scikit-learn','threadpoolctl')})
    identity=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    root=Path('data/forecast-research')/('interval-context-'+identity);root.mkdir(exist_ok=True)
    path=root/'plan.json'
    if path.exists():
        if json.loads(path.read_text())!={**plan,'study_id':identity}:raise ValueError('Registered plan changed')
    else:
        with path.open('x',encoding='utf-8') as target:target.write(canonical({**plan,'study_id':identity}))
    print(canonical(dict(stage='registered',study_id=identity,directory=str(root))),flush=True)
    if args.register_only:return
    if (root/'report.json').exists():raise ValueError('Completed screen cannot be overwritten')
    context={f:resample(source,f) for f in CONFIG['canonical_context']};reports=[]
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        for frame in CONFIG['frames']:
            from .aggtrade_history import headroom
            headroom()
            stem=frame_key(frame);saved=root/f'{stem}.json'
            if saved.exists():
                row=json.loads(saved.read_text())
                if row['timeframe']!=frame or row['study_id']!=identity:raise ValueError('Saved frame identity mismatch')
                if row['status']=='scored' and hashlib.sha256((root/f'{stem}.npz').read_bytes()).hexdigest()!=row['predictions_sha256']:
                    raise ValueError('Saved frame predictions changed')
                reports.append(row);continue
            bars=resample(source,frame);data=examples(bars,context,frame)
            report=dict(study_id=identity,timeframe=frame,complete_bars=len(bars),status=(data or {}).get('status','insufficient_history'))
            if data and data['status']=='ready':
                candidate,cm=fit(data,data['x'].shape[1]);control,pm=fit(data,data['own'])
                parts=data['parts'];y=data['targets'];test=parts['test']
                frequency=(np.bincount(y[parts['fit']],minlength=3)+1)/(len(parts['fit'])+3)
                base=np.tile(frequency,(len(test),1))
                values=dict(origins=data['origins'][test],label_ends=data['label_ends'][test],targets=y[test],
                    selected_policy=candidate,prefix_frequency=control,training_frequency=base)
                np.savez_compressed(root/f'{stem}.npz',**values)
                result=evidence(values,CONFIG)
                if result['selected_coverage']<CONFIG['minimum_selected_coverage']:
                    result['historical_criteria_passed']=False;result['status']='historical_direction_not_established'
                    result['reasons'].append('selected_coverage_below_five_percent')
                result['independent_confirmation']=False
                report.update(status='scored',primary=result,price_control=metrics(control,y[test],values['origins'],.6),
                    training_frequency=metrics(base,y[test],values['origins'],.6),counts=data['counts'],models=dict(candidate=cm,control=pm),
                    context_frames=data['context_frames'],predictions_sha256=hashlib.sha256((root/f'{stem}.npz').read_bytes()).hexdigest(),
                    boundaries={name:dict(first_origin_us=int(data['origins'][ids].min()),last_label_end_us=int(data['label_ends'][ids].max())) for name,ids in parts.items()})
            elif data:report.update(counts=data.get('counts'))
            with saved.open('x',encoding='utf-8') as target:target.write(canonical(report))
            reports.append(report);print(canonical(dict(stage='interval_complete',timeframe=frame,status=report['status'],
                targets=report.get('primary',{}).get('targets',0))),flush=True)
    result=dict(schema='candlex-interval-context-screen-v1',study_id=identity,frames=reports,
        live_reliability_established=False,model_exported=False,published=False,execution_eligible=False,
        limitations=[CONFIG['availability'],CONFIG['prior_exposure'],'Per-frame tests are correlated. Family/block intervals are finite-bootstrap approximations. No profit or live reliability estimate.'])
    with (root/'report.json').open('x',encoding='utf-8') as target:target.write(canonical(result))
    print(canonical(dict(stage='complete',study_id=identity,scored=sum(r['status']=='scored' for r in reports),
        historical_passes=[r['timeframe'] for r in reports if r.get('primary',{}).get('historical_criteria_passed')])),flush=True)


if __name__=='__main__':main()
