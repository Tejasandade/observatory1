"""Predeclared cross-venue next-colour study; never promotes a live model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time

for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'

import numpy as np
from .historical_direction import CONFIG as OLD, iso_us, folds, split, metrics, evidence, read_sources
from .models import canonical, now_us
from .crossmarket_features import NAMES, cross_vector, chronos_context, MINUTE, PARENT

CONFIG={**OLD,'version':'crossmarket-next-v1','test_end':'2026-10-21T00:00:00Z',
    'price_features':65,'added_features':NAMES,'spot_lag_minutes':1,
    'confidence_threshold':.6,'minimum_selected_calls':500,'minimum_selected_days':20,
    'minimum_selected_coverage':.05,'family_alpha':.05/4,
    'candidates':['logistic','trees','ensemble'],
    'foundation':{'model':'autogluon/chronos-2-small','context_slots':64,'target':'5m candle body close minus own open',
        'current_target_masked':True,'prediction_length':1,'cross_learning':False,
        'calibration_start':'2026-08-25T00:00:00Z','test_start':'2026-09-01T00:00:00Z',
        'stride_minutes':60,'quantile_conversion':'Sorted quantiles, piecewise-linear CDF at +/-0.01; separate-week temperature calibration'},
    'quote_difference':'Delta USD versus Binance USDT: ratio is not a pure cash-arbitrage premium',
    'promotion':'None from this historical study; preserve every challenger result',
    'prior_exposure':'These Delta outcomes were inspected in earlier studies; not an untouched final holdout'}


def register(audit,spot_manifest):
    names=['crossmarket_features.py','crossmarket_study.py','chronos_worker.py','historical_direction.py',
        'advanced_minute_features.py','advanced_minute_study.py','forecast_study.py']
    model=json.loads(Path('data/model-cache/chronos2-small/source-manifest.json').read_text())
    runtime=json.loads(Path('data/model-cache/chronos2-small/runtime.json').read_text())
    plan={'schema':'candlex-crossmarket-v1','config':CONFIG,'sources':audit,'spot_source':spot_manifest,
        'foundation_model':model,'foundation_runtime':runtime,
        'code_fingerprints':{n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names}}
    identifier=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory=Path('data/forecast-research')/('crossmarket-'+identifier);directory.mkdir(parents=True,exist_ok=True)
    path=directory/'plan.json';plan['study_id']=identifier
    if path.exists():
        old=json.loads(path.read_text());old.pop('registered_us')
        if old!=plan:raise ValueError('Cross-market plan changed')
    else:path.write_text(canonical({**plan,'registered_us':now_us()}),encoding='utf-8')
    return directory,identifier


def data_set(delta,spot):
    from .historical_direction import dataset
    base=dataset(delta,.01);extra=[];keep=[];cx=[];ct=[];ci=[];rejected=0
    limit=iso_us(CONFIG['test_end']);foundation_start=iso_us(CONFIG['foundation']['calibration_start'])
    for k,origin in enumerate(base['origins']):
        origin=int(origin)
        if origin+2*PARENT>=limit:continue
        try:v=cross_vector(delta,spot,origin)
        except ValueError:rejected+=1;continue
        keep.append(k);extra.append(v)
        if origin>=foundation_start and origin%(60*MINUTE)==0:
            try:target,cov=chronos_context(delta,spot,origin)
            except ValueError:continue
            ci.append(origin);ct.append(target);cx.append(cov)
    keep=np.asarray(keep,dtype='int64')
    out={key:base[key][keep] for key in ('x','origins','label_ends','targets','keys')}
    out['cross']=np.column_stack([out['x'],np.asarray(extra)])
    out['rejected_spot_origins']=rejected
    return out,{'origins':np.asarray(ci,dtype='int64'),'target':np.asarray(ct,dtype='float32'),
        'covariates':np.asarray(cx,dtype='float32')}


def fit_policy(data,parts,field):
    from .advanced_minute_study import fit_candidates
    from .forecast_study import probabilities,brier,temperature
    x,y=data[field],data['targets'];inner,valid,train,cal,test=(parts[n] for n in
        ('inner_fit','selection','fit','calibration','test'))
    candidates=fit_candidates(x[inner],y[inner])
    losses={n:float(brier(probabilities(candidates[n],x[valid]),y[valid]).mean()) for n in CONFIG['candidates']}
    chosen=min(losses,key=losses.get);del candidates
    model=fit_candidates(x[train],y[train])[chosen]
    p=probabilities(model,x[cal])
    def loss(t):
        z=temperature(p,t);return float(-np.log(np.maximum(1e-9,z[np.arange(len(cal)),y[cal]])).mean())
    t=min(CONFIG['temperatures'],key=loss)
    return temperature(probabilities(model,x[test]),t),{'selected':chosen,'temperature':t,'selection_brier':losses}


def assess(p,y,origins,frequency,control):
    result=evidence({'targets':y,'origins':origins,'selected_policy':p,
        'training_frequency':frequency,'prefix_frequency':control},CONFIG)
    result['paired_family_adjusted_7day_intervals']={k.replace('prefix_frequency','price_control'):v
        for k,v in result['paired_family_adjusted_7day_intervals'].items()}
    result['reasons']=[r.replace('prefix_frequency','price_control') for r in result['reasons']]
    if result['selected_coverage']<CONFIG['minimum_selected_coverage']:
        result['reasons'].append('selected_coverage_below_five_percent')
    result['historical_criteria_passed']=not result['reasons']
    result['status']='exploratory_historical_support' if not result['reasons'] else 'historical_direction_not_established'
    return result


def fit_all(data,directory,study):
    from .forecast_study import temperature
    combined=[];metas=[];start=time.monotonic()
    for number,window in enumerate(folds(CONFIG),1):
        stem=directory/f'fold-{number:02d}';file=stem.with_suffix('.npz');meta=stem.with_suffix('.json')
        if meta.exists():
            m=json.loads(meta.read_text())
            if m['study_id']!=study or hashlib.sha256(file.read_bytes()).hexdigest()!=m['sha256']:
                raise ValueError('Cached cross-market fold changed')
            with np.load(file,allow_pickle=False) as source:v={k:source[k] for k in source.files}
        else:
            parts=split(data,window)
            if any(len(parts[n])<minimum for n,minimum in
                [('inner_fit',1000),('selection',300),('fit',1000),('calibration',300),('test',100)]):
                raise ValueError('Insufficient cross-market fold')
            control,cm=fit_policy(data,parts,'x');cross,xm=fit_policy(data,parts,'cross')
            train,cal,test=(parts[n] for n in ('fit','calibration','test'));y=data['targets']
            freq=(np.bincount(y[train],minlength=3)+1)/(len(train)+3)
            fp=np.repeat(freq[None],len(cal),axis=0)
            def loss(t):
                p=temperature(fp,t);return float(-np.log(p[np.arange(len(cal)),y[cal]]).mean())
            ft=min(CONFIG['temperatures'],key=loss)
            frequency=temperature(np.repeat(freq[None],len(test),axis=0),ft)
            v={'origins':data['origins'][test],'targets':y[test],'price_control':control,
                'crossmarket':cross,'training_frequency':frequency}
            np.savez_compressed(file,**v)
            m={'study_id':study,'window':window,'control':cm,'crossmarket':xm,
                'frequency_temperature':ft,'counts':{n:len(vv) for n,vv in parts.items()},
                'boundaries':{n:{'first_origin_us':int(data['origins'][ids].min()),
                    'last_label_end_us':int(data['label_ends'][ids].max())} for n,ids in parts.items()},
                'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
            meta.write_text(canonical(m),encoding='utf-8')
        combined.append(v);metas.append(m)
        print(canonical({'stage':'crossmarket_fold','fold':number,'of':len(folds(CONFIG)),
            'elapsed_seconds':round(time.monotonic()-start,1)}),flush=True)
    allp={k:np.concatenate([v[k] for v in combined]) for k in combined[0]}
    np.savez_compressed(directory/'all-predictions.npz',**allp)
    p,y,o=allp['crossmarket'],allp['targets'],allp['origins']
    return {'schema':'candlex-crossmarket-report-v1','study_id':study,
        'primary':assess(p,y,o,allp['training_frequency'],allp['price_control']),
        'price_control':metrics(allp['price_control'],y,o,.6),
        'frequency':metrics(allp['training_frequency'],y,o,.6),'folds':metas,
        'rejected_spot_origins':int(data['rejected_spot_origins']),
        'predictions_sha256':hashlib.sha256((directory/'all-predictions.npz').read_bytes()).hexdigest(),
        'published':False,'live_reliability_established':False,'execution_eligible':False}


def foundation_score(directory):
    from .forecast_study import temperature
    plan=json.loads((directory/'plan.json').read_text())
    if plan['config']!=CONFIG:raise ValueError('Mismatched foundation plan')
    with np.load(directory/'foundation-inputs.npz',allow_pickle=False) as f:
        origins=f['origins'];truth=f['truth'];frequency=f['frequency'];control=f['price_control'];classic=f['crossmarket']
    with np.load(directory/'foundation-output.npz',allow_pickle=False) as f:
        if not np.array_equal(origins,f['origins']):raise ValueError('Foundation origins changed')
        raw={n:f[n] for n in ('price','cross')}
    lo=iso_us(CONFIG['foundation']['test_start']);cal=origins+2*PARENT<lo;test=origins>=lo
    if cal.sum()<100 or test.sum()<1000:raise ValueError('Insufficient foundation calibration/test')
    result={}
    for name,p in raw.items():
        def loss(t):
            v=temperature(p[cal],t);return float(-np.log(v[np.arange(cal.sum()),truth[cal]]).mean())
        t=min(CONFIG['temperatures'],key=loss);q=temperature(p[test],t)
        result[name]={'temperature':t,'calibration_origins':int(cal.sum()),
            'primary':assess(q,truth[test],origins[test],frequency[test],control[test])}
        # Foundation forecasts must also add value over the richer classic model.
        additional=assess(q,truth[test],origins[test],frequency[test],classic[test])
        paired={k.replace('price_control','classic_crossmarket'):v for k,v in
            additional['paired_family_adjusted_7day_intervals'].items() if 'price_control' in k}
        result[name]['primary']['paired_family_adjusted_7day_intervals'].update(paired)
        for key,interval in paired.items():
            if interval[0]<=0:result[name]['primary']['reasons'].append(key+'_not_established')
        result[name]['primary']['historical_criteria_passed']=not result[name]['primary']['reasons']
        result[name]['primary']['status']='exploratory_historical_support' if not result[name]['primary']['reasons'] else 'historical_direction_not_established'
    result['matched_classic']=metrics(classic[test],truth[test],origins[test],.6)
    result['matched_price_control']=metrics(control[test],truth[test],origins[test],.6)
    result['input_sha256']=hashlib.sha256((directory/'foundation-inputs.npz').read_bytes()).hexdigest()
    result['output_sha256']=hashlib.sha256((directory/'foundation-output.npz').read_bytes()).hexdigest()
    result['published']=False
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--register-only',action='store_true')
    parser.add_argument('--score-foundation',type=Path);args=parser.parse_args()
    if args.score_foundation:
        result=foundation_score(args.score_foundation)
        with (args.score_foundation/'foundation-report.json').open('x',encoding='utf-8') as f:f.write(canonical(result))
        print(canonical(result));return
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p;k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(),0x4000):raise OSError('Cannot lower research priority')
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        delta,audit=read_sources(['data/candle-downloads/history-cache.sqlite3',
            'data/forecast-minute-evaluation-20261021/history-cache.sqlite3'])
        root=Path('data/forecast-spot-paxg-20261021');manifest=json.loads((root/'manifest.json').read_text())
        if hashlib.sha256((root/'minutes.npz').read_bytes()).hexdigest()!=manifest['sha256']:raise ValueError('Spot cache changed')
        with np.load(root/'minutes.npz',allow_pickle=False) as f:spot=f['rows']
        directory,study=register(audit,manifest)
        print(canonical({'stage':'registered','directory':str(directory),'study_id':study}),flush=True)
        if args.register_only:return
        if (directory/'report.json').exists():raise ValueError('Completed experiment cannot be overwritten')
        data,foundation=data_set(delta,spot);del delta,spot
        print(canonical({'stage':'dataset','origins':len(data['origins']),'features':data['cross'].shape[1]}),flush=True)
        report=fit_all(data,directory,study)
        # Earlier calibration origins also need controls. The first fit fold
        # containing them is retained in all-predictions with its own prior fit.
        with np.load(directory/'all-predictions.npz',allow_pickle=False) as f:allp={k:f[k] for k in f.files}
        idx=np.searchsorted(allp['origins'],foundation['origins'])
        valid=idx<len(allp['origins']);valid &= allp['origins'][np.minimum(idx,len(allp['origins'])-1)]==foundation['origins']
        foundation={k:v[valid] for k,v in foundation.items()};idx=idx[valid]
        foundation.update(truth=allp['targets'][idx],frequency=allp['training_frequency'][idx],
            price_control=allp['price_control'][idx],crossmarket=allp['crossmarket'][idx])
        np.savez_compressed(directory/'foundation-inputs.npz',**foundation)
        report['foundation_inputs_sha256']=hashlib.sha256((directory/'foundation-inputs.npz').read_bytes()).hexdigest()
        with (directory/'report.json').open('x',encoding='utf-8') as f:f.write(canonical(report))
        print(canonical({'stage':'complete','directory':str(directory),'primary':report['primary']}),flush=True)


if __name__=='__main__':main()
