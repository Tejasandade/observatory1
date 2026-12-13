"""Frozen microstructure challenger study; no fitting inside the live service."""
import argparse
import gzip
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

for _name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[_name]='1'

from .advanced_minute_features import FEATURE_NAMES as PRICE_NAMES, advanced_features
from .minute_features import MINUTE, PARENT
from .microstructure import FEATURE_NAMES as FLOW_NAMES, read_flow
from .models import canonical, iso_us, now_us

FEATURE_NAMES = PRICE_NAMES+FLOW_NAMES
CONFIG = {'schema':'candlex-flow-v1','version':'sampled-flow-next-v1','instrument':'delta:PAXGUSD','timeframe':'5m',
    'features':FEATURE_NAMES,'phase':4,'historical_start':'2026-10-07T00:00:00Z','historical_end':'2026-10-21T08:00:00Z',
    'source_semantics':'CRC-checked sampled depth; unsequenced received trades, not full-event OFI',
    'cutoff':'Both book/trade event time and receipt time precede the fourth-minute close',
    'quality':{'minimum_book_coverage':.8,'maximum_book_age_seconds':8,'maximum_book_gap_seconds':20,
        'volume_ratio':[.8,1.1],'maximum_duplicate_fraction':.01,'maximum_unknown_volume_fraction':.02,'maximum_trade_delay_seconds':5},
    'selection_folds':[[.35,.5],[.5,.65]],'fit_end':.65,'calibration_end':.8,
    'candidates':['price_logistic','price_trees','flow_logistic','flow_trees'],
    'classifier_parameters':'advanced_minute_study fixed C=.1; trees100,leaves7,minleaf120,l2=20,lr=.05,seed23',
    'temperatures':[.7,1.,1.5,2.,3.], 'selection_metric':'mean three-class Brier over earlier forward folds',
    'confidence_threshold':.6,'proof_days':30,'minimum_proof_days_with_data':20,'minimum_proof_targets':1000,
    'minimum_selected_calls':100,'minimum_selected_days':8,'minimum_call_coverage':.05,
    'proof_family_alpha':.05,'minimum_selected_accuracy_lower_bound':.55,'maximum_selected_ece':.08,
    'promotion':'shadow only until a registered future window ends and all directional gates pass; no live orders',
    'limitations':'Related candle outcomes already inspected. Retrospective evaluation cannot establish prospective reliability.'}


def register(root, incumbent, tick):
    plan={**CONFIG,'verified_tick_size':tick,'price_incumbent':incumbent['study_id'],'incumbent_sha256':incumbent['sha256']}
    identifier=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory=Path(root)/('flow-'+identifier);directory.mkdir(parents=True,exist_ok=True)
    path=directory/'plan.json'
    if path.exists() and path.read_text(encoding='utf-8')!=canonical(plan):raise ValueError('Registered flow plan changed')
    if not path.exists():
        path.write_text(canonical(plan),encoding='utf-8')
        (directory/'registration.json').write_text(canonical({'created_us':now_us(),'plan_sha256':hashlib.sha256(canonical(plan).encode()).hexdigest()}),encoding='utf-8')
    return identifier,directory


def price_rows(caches):
    import numpy as np
    from .minute_study import read_minutes
    lo=iso_us(CONFIG['historical_start'])-240*MINUTE;hi=iso_us(CONFIG['historical_end'])
    arrays=[];audits=[]
    for path in caches:
        rows,audit=read_minutes(path);audits.append(audit)
        arrays.append(rows[(rows['start_us']>=lo)&(rows['end_us']<=hi)])
    rows=np.concatenate(arrays);order=np.argsort(rows['start_us'],kind='stable');rows=rows[order]
    if (np.diff(rows['start_us'])==0).any():raise ValueError('Overlapping caches require explicit revision selection')
    return rows,audits


def dataset(database,caches,tick,directory,progress=print):
    import numpy as np
    cache=Path(directory)/'dataset.npz';audit_path=Path(directory)/'dataset-audit.json'
    if cache.exists() and audit_path.exists():
        with np.load(cache,allow_pickle=False) as source:data={k:source[k] for k in source.files}
        return data,json.loads(audit_path.read_text(encoding='utf-8'))
    rows,price_audits=price_rows(caches);positions={int(r['start_us']):i for i,r in enumerate(rows)}
    lo=iso_us(CONFIG['historical_start']);hi=iso_us(CONFIG['historical_end'])
    db=sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True,timeout=2)
    began=time.monotonic();db.set_progress_handler(lambda:time.monotonic()-began>12,10000)
    try:
        starts=[int(r[0])*PARENT for r in db.execute('''SELECT CAST(event_us/? AS INTEGER) bucket FROM compressed_depth
            WHERE instrument='delta:PAXGUSD' AND event_us>=? AND event_us<?
            AND event_us%?<? AND received_us<=CAST(event_us/? AS INTEGER)*?+?
            GROUP BY bucket HAVING COUNT(*)>=6 ORDER BY bucket''',(PARENT,lo,hi,PARENT,4*MINUTE,PARENT,PARENT,4*MINUTE))]
    finally:db.close()
    examples=[];reasons={};missing=0;all_audits=[]
    for n,start in enumerate(starts):
        i=positions.get(start)
        if i is None or i<240 or i+10>len(rows):missing+=1;continue
        block=rows[i-240:i+10]
        if not (np.diff(block['start_us'])==MINUTE).all():missing+=1;continue
        f=advanced_features(rows[i-240:i],rows[i:i+4],tick)
        future=rows[i+5:i+10]
        if not f or any(not 0<r['low']<=min(r['open'],r['close'])<=max(r['open'],r['close'])<=r['high'] for r in future):
            missing+=1;continue
        volume=rows['volume'][i:i+4]
        venue=float(volume.sum()) if np.isfinite(volume).all() else None
        flow=read_flow(database,start,start+4*MINUTE,venue)
        all_audits.append({k:flow[k] for k in ('start_us','eligible','reasons','book_samples','book_coverage',
            'trade_receipts','volume_ratio','duplicate_fraction','invalid_books','known_gaps','source_hash')})
        for reason in flow['reasons']:reasons[reason]=reasons.get(reason,0)+1
        if flow['eligible']:
            change=float(future[-1]['close']-future[0]['open']);y=2 if change>tick else 0 if change<-tick else 1
            examples.append((f['values']+flow['values'],start,start+2*PARENT,y))
        if n%100==0:progress(canonical({'stage':'flow_audit','checked':n+1,'possible':len(starts),'eligible':len(examples),'rejected':reasons}),flush=True)
    if len(examples)<120:raise ValueError(f'Only {len(examples)} eligible flow origins; cannot fit a credible challenger')
    data={'x':np.asarray([r[0] for r in examples]),'origins':np.asarray([r[1] for r in examples],dtype='int64'),
        'label_ends':np.asarray([r[2] for r in examples],dtype='int64'),'targets':np.asarray([r[3] for r in examples],dtype='int8')}
    audit={'checked_origins':len(all_audits),'eligible_origins':len(examples),'missing_price_context_or_target':missing,
        'rejection_reasons':reasons,'price_caches':price_audits,'rows':all_audits,
        'dataset_sha256':hashlib.sha256(b''.join(data[k].tobytes() for k in sorted(data))).hexdigest(),
        'availability':'Receipt-cutoff sampled-flow reconstruction with final-revision price context. Not live forward evidence.'}
    np.savez_compressed(cache,**data);audit_path.write_text(canonical(audit),encoding='utf-8')
    return data,audit


def train(data,incumbent,tick,progress=print):
    import numpy as np
    from .advanced_minute_study import fit_candidates
    from .forecast_study import partition,probabilities,export_model,temperature,brier,metrics
    from .minute_comparison import numeric_probabilities,accuracy_interval
    from .research_features import portable_predict
    x=data['x'];y=data['targets'];train_ids,cal=partition(data,.65,.8);_,test=partition(data,.8,1.)
    selection={k:[] for k in CONFIG['candidates']}
    for a,b in CONFIG['selection_folds']:
        fit,valid=partition(data,a,b)
        for scope,width in (('price',len(PRICE_NAMES)),('flow',len(FEATURE_NAMES))):
            models=fit_candidates(x[fit,:width],y[fit])
            for kind in ('logistic','trees'):
                selection[scope+'_'+kind].append(float(brier(probabilities(models[kind],x[valid,:width]),y[valid]).mean()))
        progress(canonical({'stage':'flow_selection','fold':[a,b],'scores':selection}),flush=True)
    chosen=min(('flow_logistic','flow_trees'),key=lambda k:sum(selection[k]))
    control=min(('price_logistic','price_trees'),key=lambda k:sum(selection[k]))
    heads={};predictions={}
    for name,kind,width in (('candidate',chosen,len(FEATURE_NAMES)),('control',control,len(PRICE_NAMES))):
        native=fit_candidates(x[train_ids,:width],y[train_ids])[kind.split('_')[1]]
        cp=probabilities(native,x[cal,:width])
        temp=min(CONFIG['temperatures'],key=lambda t:float(-np.log(np.maximum(1e-9,temperature(cp,t)[np.arange(len(cal)),y[cal]])).mean()))
        exported=export_model(native)
        if not np.allclose(probabilities(native,x[test[:16],:width]),[portable_predict(exported,r[:width]) for r in x[test[:16]]],atol=1e-8):
            raise ValueError('Flow numeric export parity failed')
        heads[name]={'selected':kind,'model':exported,'temperature':temp}
        predictions[name]=temperature(probabilities(native,x[test,:width]),temp)
    old=incumbent['heads']['next'];frozen=temperature(numeric_probabilities(old['model'],x[test,:len(PRICE_NAMES)],np.zeros(len(test),dtype=int)),old['temperature'])
    p=predictions['candidate'];base=predictions['control'];truth=y[test];origins=data['origins'][test]
    score=metrics(p,truth,origins,base);vs_frozen=metrics(p,truth,origins,frozen)
    selected=(p.max(axis=1)>=CONFIG['confidence_threshold'])&(p.argmax(axis=1)!=1)
    score.update(control_accuracy=float((base.argmax(axis=1)==truth).mean()),
        accuracy_improvement_interval95=accuracy_interval(p,base,truth,origins),
        selected_calls=int(selected.sum()),call_coverage=float(selected.mean()),
        selected_accuracy=float((p[selected].argmax(axis=1)==truth[selected]).mean()) if selected.any() else None,
        test_days=len(np.unique(origins//86_400_000_000)),vs_frozen=vs_frozen,
        frozen_accuracy=float((frozen.argmax(axis=1)==truth).mean()),directional_advantage_established=False)
    prior=(np.bincount(y[train_ids],minlength=3)+1)/(len(train_ids)+3)
    return {'schema':'candlex-flow-v1','version':CONFIG['version'],'instrument':'delta:PAXGUSD','timeframe':'5m','phase':4,
        'feature_names':FEATURE_NAMES,'tick_size':tick,'heads':heads,'selection':selection,'test':score,
        'feature_low':np.quantile(x[train_ids],.001,axis=0).tolist(),'feature_high':np.quantile(x[train_ids],.999,axis=0).tolist(),
        'frequency_baseline':prior.tolist(),'price_incumbent_study_id':incumbent['study_id'],
        'partitions':{'origins':len(x),'train':len(train_ids),'calibration':len(cal),'test':len(test),
            'trained_through_us':int(data['label_ends'][train_ids].max()),'calibrated_through_us':int(data['label_ends'][cal].max()),
            'test_start_us':int(data['origins'][test].min()),'test_end_us':int(data['label_ends'][test].max())},
        'execution_eligible':False,'promotion_status':'prospective_shadow_only'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',default='data/observatory.sqlite3')
    p.add_argument('--cache',action='append');p.add_argument('--root',default='data/forecast-research')
    p.add_argument('--tick',type=float,required=True);p.add_argument('--register-only',action='store_true');args=p.parse_args()
    if args.tick!=.01:raise ValueError('This PAXG experiment requires the verified 0.01 tick')
    root=Path(args.root);m=json.loads((root/'minute-current.json').read_text(encoding='utf-8'))
    if m['schema']!='candlex-minute-v2':raise ValueError('This experiment requires the frozen multiscale incumbent')
    identifier,directory=register(root,m,args.tick)
    if args.register_only:print(canonical({'study_id':identifier,'directory':str(directory)}));return
    if (directory/'model.json.gz').exists():raise ValueError('Completed flow experiment cannot be overwritten')
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p;k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(),0x4000):raise OSError('Could not set research priority')
    body=(root/m['directory']/m['file']).read_bytes()
    if hashlib.sha256(body).hexdigest()!=m['sha256']:raise ValueError('Incumbent hash mismatch')
    incumbent=json.loads(gzip.decompress(body))
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        data,audit=dataset(args.database,args.cache or ['data/candle-downloads/history-cache.sqlite3','data/forecast-minute-evaluation-20261021/history-cache.sqlite3'],args.tick,directory)
        result=train(data,incumbent,args.tick)
    result.update(study_id=identifier,audit={k:v for k,v in audit.items() if k!='rows'})
    raw=gzip.compress(canonical(result).encode());(directory/'model.json.gz').write_bytes(raw)
    (directory/'report.json').write_text(canonical({**result,'heads':{k:{'selected':v['selected'],'temperature':v['temperature']} for k,v in result['heads'].items()}}),encoding='utf-8')
    print(canonical({'study_id':identifier,'model_bytes':len(raw),'test':result['test'],'published':False}),flush=True)


if __name__=='__main__':main()
