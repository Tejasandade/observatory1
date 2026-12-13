"""Fit the deployable joint model on bounded, already reviewed history.

Does not open the reserved October 22--November 5 outcome window. Test scores
below are development diagnostics on reused history, not new reliability proof.
Writes a candidate manifest; activation is a separate, atomic local operation.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('MKL_NUM_THREADS','1')

from gold_observatory.models import canonical, digest, iso_us, now_us
from gold_observatory.forecast_intervals import HISTORY
from gold_observatory.delta_research_targets import five_minute_target, colour
from gold_observatory.trajectory_forecast import (VERSION,SCHEMA,MINUTE,PERIOD,CONTEXT,
    FEATURE_NAMES,KEYS,features,scenarios)

END = iso_us('2026-10-21T08:00:00Z')
CONFIG = dict(version=VERSION, history_end_us=END, max_minutes=30000,
    training_fraction=.60, calibration_end_fraction=.70, envelope_end_fraction=.80, purge_parent_bars=6,
    logistic_c=.05, tree_iterations=80, tree_leaves=7, tree_min_leaf=100,
    tree_l2=20., tree_learning_rate=.04, seed=41,
    temperatures=[1.,1.5,2.,3.], model_weights=[0.,.25,.5,.75,1.],
    library_parents=1400, ticks={'delta:BTCUSD':.5,'delta:PAXGUSD':.01}, target='literal_next_candle_close_vs_own_traded_open',
    evaluation='Reused final-revision history; development checks only; no independent reliability claim')


def read_history(market, frame, end=END, limit=30000):
    rows={};duration=MINUTE if frame=='1m' else PERIOD
    for path in HISTORY:
        if not path.is_file():continue
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
            for t,o,h,l,c,v,receipt in db.execute('''SELECT start_s,open,high,low,close,volume,received_us
                FROM candles WHERE instrument=? AND frame=? AND start_s<=? AND received_us<=?
                ORDER BY start_s DESC LIMIT ?''',(market,frame,(end-duration)//1_000_000,now_us(),limit)):
                if receipt>=rows.get(t,{}).get('received_us',0):
                    rows[t]=dict(start_us=t*1_000_000,end_us=t*1_000_000+duration,
                        open=o,high=h,low=l,close=c,volume=v,received_us=receipt,complete=True)
    return sorted(rows.values(),key=lambda r:r['start_us'])[-limit:]


def prepare(market):
    import numpy as np
    rows=read_history(market,'1m',limit=CONFIG['max_minutes'])
    native={r['start_us']:r for r in read_history(market,'5m',limit=6500)}
    by={r['start_us']:r for r in rows}; bars={};verified=0;mismatched=0
    for r in rows:
        start=r['start_us']
        if start%PERIOD:continue
        minutes=[by[t] for t in range(start,start+PERIOD,MINUTE) if t in by]
        try:b=five_minute_target(minutes)
        except (ValueError,KeyError,TypeError):continue
        if start in native:
            other=native[start]
            if any(abs(float(b[k])-float(other[k]))>1e-6 for k in (*KEYS,'volume')):
                mismatched+=1;continue
            verified+=1
        bars[start]={**b,**{k:float(b[k]) for k in (*KEYS,'volume')}}
    samples=[];xs=[];ys=[];parents=[];phases=[];marks=[]
    for start in sorted(bars):
        context=[by[t] for t in range(start-CONTEXT*MINUTE,start,MINUTE) if t in by]
        if len(context)!=CONTEXT or any(start+i*PERIOD not in bars for i in range(6)):continue
        future=[bars[start+i*PERIOD] for i in range(6)]
        label=colour(future[1]['open'],future[1]['close'])
        fs=[]
        for phase in range(5):
            prefix=[by[t] for t in range(start,start+phase*MINUTE,MINUTE) if t in by]
            f=features(context,prefix,start)
            if f is None:break
            fs.append(f)
        if len(fs)!=5:continue
        f=fs[0]
        samples.append(dict(parent_us=start,label=label,features=[v['values'] for v in fs],
            marks=[(v['mark']-f['previous'])/f['scale'] for v in fs],
            path=[[(b[k]-f['previous'])/f['scale'] for k in KEYS] for b in future]))
        for phase,f in enumerate(fs):
            xs.append(f['values']);ys.append(label);parents.append(start);phases.append(phase);marks.append(f)
    if len(samples)<600:raise ValueError(f'{market}: insufficient verified history ({len(samples)} parents)')
    print(canonical(dict(market=market,stage='prepared',parents=len(samples),native_matches=verified,native_mismatches_rejected=mismatched)),flush=True)
    return dict(x=np.asarray(xs,dtype='float64'),y=np.asarray(ys),parents=np.asarray(parents),
        phases=np.asarray(phases),samples=samples,features=marks,bars=bars,
        fingerprint=digest(rows),audit=dict(minutes=len(rows),reconstructed_bars=len(bars),
        native_matches=verified,native_mismatches_rejected=mismatched,first_us=rows[0]['start_us'],last_us=rows[-1]['end_us']))


def metrics(p,y,baseline):
    import numpy as np
    truth=np.eye(3)[y];base=np.tile(baseline,(len(y),1))
    selected=(p.max(axis=1)>=.6)&(p.argmax(axis=1)!=1)
    return dict(count=len(y),accuracy=float((p.argmax(axis=1)==y).mean()),
        brier=float(((p-truth)**2).sum(axis=1).mean()),baseline_accuracy=float((base.argmax(axis=1)==y).mean()),
        baseline_brier=float(((base-truth)**2).sum(axis=1).mean()),
        selected_count=int(selected.sum()),selected_accuracy=float((p[selected].argmax(axis=1)==y[selected]).mean()) if selected.any() else None)


def fit(market,tick):
    import numpy as np
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import HistGradientBoostingClassifier
    from gold_observatory.forecast_study import probabilities,export_model,temperature
    from gold_observatory.research_features import portable_predict,calibrated
    data=prepare(market);x,y=data['x'],data['y'];parents=data['parents']
    origins=np.unique(parents);a=int(len(origins)*.60);b=int(len(origins)*.80)
    cut1,cut_band,cut2=int(origins[a]),int(origins[int(len(origins)*.70)]),int(origins[b])
    train=np.flatnonzero(parents+6*PERIOD<=cut1)
    cal=np.flatnonzero((parents>=cut1)&(parents+6*PERIOD<=cut_band))
    band=np.flatnonzero((parents>=cut_band)&(parents+6*PERIOD<=cut2))
    test=np.flatnonzero(parents>=cut2)
    prior=(np.bincount(y[train],minlength=3)+1)/(len(train)+3)
    linear=make_pipeline(StandardScaler(),LogisticRegression(C=CONFIG['logistic_c'],max_iter=250)).fit(x[train],y[train])
    tree=HistGradientBoostingClassifier(max_iter=CONFIG['tree_iterations'],learning_rate=CONFIG['tree_learning_rate'],
        max_leaf_nodes=CONFIG['tree_leaves'],min_samples_leaf=CONFIG['tree_min_leaf'],l2_regularization=CONFIG['tree_l2'],
        max_bins=63,early_stopping=False,random_state=CONFIG['seed']).fit(x[train],y[train])
    models={'linear':linear,'trees':tree,'ensemble':dict(kind='ensemble',weights=[.5,.5],members=[linear,tree])}
    best=None
    for name,model in models.items():
        cp=probabilities(model,x[cal])
        for t in CONFIG['temperatures']:
            for w in CONFIG['model_weights']:
                p=w*temperature(cp,t)+(1-w)*prior
                loss=float(((p-np.eye(3)[y[cal]])**2).sum(axis=1).mean())
                if best is None or loss<best[0]:best=(loss,name,t,w)
    loss,name,temp,weight=best;model=models[name];exported=export_model(model)
    check=test[:16]
    if not np.allclose(probabilities(model,x[check]),[portable_predict(exported,v) for v in x[check]],atol=1e-8):
        raise ValueError('Portable inference differs from training inference')
    p=weight*temperature(probabilities(model,x[test]),temp)+(1-weight)*prior
    phase_scores={str(k):metrics(p[data['phases'][test]==k],y[test[data['phases'][test]==k]],prior) for k in range(5)}
    mean=x[train].mean(axis=0);std=np.maximum(x[train].std(axis=0),.05)
    # Library ends BEFORE the evaluation period. Its six-bar outcomes cannot
    # leak into either calibration or a later issue's nearest-neighbour search.
    library=[s for s in data['samples'] if s['parent_us']+6*PERIOD<=cut1]
    pick=np.linspace(0,len(library)-1,min(CONFIG['library_parents'],len(library)),dtype=int)
    library=[copy_sample(library[i],mean,std) for i in pick]
    bundle=dict(schema=SCHEMA,version=VERSION,instrument=market,timeframe='5m',tick_size=tick,
        feature_names=FEATURE_NAMES,mean=mean.tolist(),std=std.tolist(),
        low=np.quantile(x[train],.001,axis=0).tolist(),high=np.quantile(x[train],.999,axis=0).tolist(),
        head=dict(model=exported,temperature=temp,weight=weight,prior=prior.tolist(),kind=name),
        library=library,history_end_us=END,history_fingerprint=data['fingerprint'],input_audit=data['audit'],
        partitions=dict(train_prefixes=len(train),calibration_prefixes=len(cal),test_prefixes=len(test),
            train_outcomes_end_us=int((parents[train]+6*PERIOD).max()),calibration_start_us=cut1,
            calibration_outcomes_end_us=int((parents[cal]+6*PERIOD).max()),
            envelope_start_us=cut_band,envelope_outcomes_end_us=int((parents[band]+6*PERIOD).max()),test_start_us=cut2),
        evidence=dict(kind='reused_history_development_check',directional_accuracy_established=False,
            classifier_by_phase=phase_scores,basis=CONFIG['evaluation']),execution_eligible=False)
    # A separate later partition calibrates the simultaneous close envelope.
    # Nonoverlapping six-bar paths; never read test outcomes to choose widths.
    padding={};band_counts={}
    for phase in range(5):
        ids=band[data['phases'][band]==phase][::6][-100:];errors=[]
        for i in ids:
            result=scenarios(bundle,data['features'][i],int(parents[i]),int(parents[i])+1)
            errors.append(max(max(point['lower']-data['bars'][point['start_us']]['close'],
                data['bars'][point['start_us']]['close']-point['upper'],0.)/data['features'][i]['scale'] for point in result['points'][1:]))
        if len(errors)<30:raise ValueError('Insufficient separate path calibration cases')
        rank=min(len(errors)-1,int(np.ceil(.8*(len(errors)+1)))-1)
        padding[str(phase)]=float(sorted(errors)[rank]);band_counts[str(phase)]=len(errors)
    bundle['envelope_padding']=padding
    bundle['evidence']['envelope_calibration']=dict(counts=band_counts,nominal=.8,basis='Separate chronological partition; maximum error across the next five candle closes; dependent market samples, no coverage guarantee')
    bundle['id']=digest([CONFIG,market,data['fingerprint'],exported,library,padding])[:24]
    # Fixed, evenly spaced cases, chosen before looking at their outcomes.
    # Score the exact served path reweighting, not just the classifier head.
    tested=test[np.linspace(0,len(test)-1,min(200,len(test)),dtype=int)]
    served=[];truth=[];path_error=[];naive_error=[];covered=[];joint_covered=[]
    for i in tested:
        result=scenarios(bundle,data['features'][i],int(parents[i]),int(parents[i])+data['phases'][i]*MINUTE+1)
        served.append([result['points'][1]['candle_probabilities'][k] for k in ('down','flat','up')]);truth.append(y[i])
        joint=[]
        for point in result['points'][1:]:
            actual=data['bars'][point['start_us']]['close']
            path_error.append(abs(actual-point['close']));naive_error.append(abs(actual-data['features'][i]['mark']))
            covered.append(point['lower']<=actual<=point['upper'])
            joint.append(point['lower']<=actual<=point['upper'])
        joint_covered.append(all(joint))
    bundle['evidence']['served_diagnostic']=dict(**metrics(np.asarray(served),np.asarray(truth),prior),
        path_close_mae=float(np.mean(path_error)),last_price_mae=float(np.mean(naive_error)),
        marginal_close_coverage=float(np.mean(covered)),simultaneous_close_coverage=float(np.mean(joint_covered)),path_close_targets=len(path_error))
    print(canonical(dict(market=market,stage='fitted',selected=name,temperature=temp,model_weight=weight,
        phases=phase_scores,served=bundle['evidence']['served_diagnostic'])),flush=True)
    return bundle


def copy_sample(s,mean,std):
    return {**s,'features':[((v-mean)/std).tolist() for v in s['features']]}


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='data/forecast-joint');args=p.parse_args()
    root=Path(args.output);root.mkdir(parents=True,exist_ok=True)
    if (root/'candidate.json').exists():raise ValueError('Use a new output directory; completed artifacts are immutable')
    protocol={**CONFIG,'created_us':now_us(),'code':{p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in
        ('gold_observatory/trajectory_forecast.py','scripts/build_joint_forecast.py','gold_observatory/delta_research_targets.py')}}
    (root/'protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p
        k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        k.SetPriorityClass(k.GetCurrentProcess(),0x4000)
    from threadpoolctl import threadpool_limits
    manifest=dict(schema=SCHEMA,execution_eligible=False,models={})
    with threadpool_limits(limits=1):
        for market,tick in CONFIG['ticks'].items():
            start=time.monotonic();bundle=fit(market,tick)
            filename=market.split(':')[1]+'-'+bundle['id']+'.json.gz'
            raw=gzip.compress(canonical(bundle).encode(),compresslevel=6,mtime=0)
            (root/filename).write_bytes(raw)
            manifest['models'][market]=dict(file=filename,sha256=hashlib.sha256(raw).hexdigest(),id=bundle['id'])
            (root/(market.split(':')[1]+'-report.json')).write_text(json.dumps({k:v for k,v in bundle.items() if k not in ('library','head','mean','std','low','high')},indent=2),encoding='utf-8')
            print(canonical(dict(market=market,stage='saved',seconds=round(time.monotonic()-start,1),bytes=len(raw))),flush=True)
    (root/'candidate.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')


if __name__=='__main__':main()
