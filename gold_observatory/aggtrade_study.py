"""One fixed historical spot-flow comparison. No model export or live promotion."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import time
import warnings

for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'

import numpy as np
from .aggtrade_features import ACTIVITY_NAMES, SIDE_NAMES
from .aggtrade_history import ROOT, headroom, inventory, process
from .crossmarket_features import NAMES as SPOT_NAMES, cross_vector
from .historical_direction import CONFIG as OLD, DAY, dataset as price_dataset, evidence, folds, iso_us, metrics, read_sources, split
from .models import canonical

CONFIG = {**OLD, 'version':'spot-aggregate-flow-next-v1', 'training_days':45, 'selection_days':0,
    'test_start':'2026-06-01T00:00:00Z', 'test_end':'2026-10-01T00:00:00Z',
    'candidate':'StandardScaler + multinomial LogisticRegression C=0.1, max_iter=500, seed=23. No model or feature-subset selection.',
    'candidates':['one_fixed_logistic'], 'phase':4, 'tick_size':.01,
    'spot_trade_event_time_embargo_seconds':10,
    'historical_receipt_availability':'Unknown; embargo is an assumption, not receipt-time evidence.',
    'features':dict(delta_price=65, prior_spot_minutes=SPOT_NAMES,
                    timing_matched_spot_activity=ACTIVITY_NAMES, added_spot_flow=SIDE_NAMES),
    'models':dict(price_control=65, timing_control=98, candidate=104),
    'minimum_selected_calls':500, 'minimum_selected_days':20, 'minimum_selected_coverage':.05,
    'family_alpha':.05/8,
    'reconciliation':'First three full prefix minutes only: base, taker-buy base and quote totals; rtol=1e-5, atol base=1e-5 and quote=.01.',
    'gap_policy':'Reject aggregate-ID jumps recorded in the first 230 prefix seconds; never silently deduplicate.',
    'archive_scope':'April through September 2026; total compressed cap128MiB; no full book or participant identity.',
    'primary':'Candidate must improve over timing-matched activity control, price-only control and frequency; counts, calibration, coverage and uncertainty gates all remain required.',
    'licensing':'Binance Vision dataset terms restrict commercial use. Offline isolated research only; no model export, client integration or production/trading use.',
    'promotion':'Never change live manifests or register live reliability from this historical screen.',
    'prior_exposure':'These Delta dates/outcomes were inspected previously. This is exploratory, not an untouched confirmation.',
    'stop_rule':'One predeclared candidate and comparison; preserve all folds. No post-test feature/threshold tuning or repeated search until passing.'}


def progress(row, **kwargs):
    print(canonical(row), **kwargs)


def source_hashes():
    names = ('aggtrade_study.py','aggtrade_history.py','aggtrade_features.py','crossmarket_features.py',
             'historical_direction.py','advanced_minute_features.py','advanced_minute_study.py',
             'minute_study.py','minute_features.py','forecast_study.py')
    return {name:hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in names}


def register(delta_audit, spot_manifest, objects):
    root = Path('data/forecast-research')
    live = {name:hashlib.sha256((root/name).read_bytes()).hexdigest()
            for name in ('minute-current.json','flow-current.json')}
    core = dict(schema='candlex-aggtrade-study-v1', config=CONFIG, delta_sources=delta_audit,
        spot_minutes=spot_manifest, archive_inventory=objects, code_sha256=source_hashes(),
        live_manifest_sha256=live, runtime={name:importlib.metadata.version(name) for name in
            ('numpy','scipy','scikit-learn','threadpoolctl')})
    identity = hashlib.sha256(canonical(core).encode()).hexdigest()[:20]
    directory = root/('aggtrade-'+identity);directory.mkdir(parents=True,exist_ok=True)
    path = directory/'plan.json'
    plan = {**core,'study_id':identity}
    if path.exists():
        old=json.loads(path.read_text());old.pop('registered_us')
        if old != plan:raise ValueError('Existing aggregate study changed')
    else:
        with path.open('x',encoding='utf-8') as output:
            output.write(canonical({**plan,'registered_us':time.time_ns()//1000}))
    return identity,directory


def make_dataset(delta, spot, feature_files, directory, identity):
    path=directory/'dataset.npz';audit_path=directory/'dataset-audit.json'
    if audit_path.exists():
        audit=json.loads(audit_path.read_text())
        if audit['study_id']!=identity or hashlib.sha256(path.read_bytes()).hexdigest()!=audit['sha256']:
            raise ValueError('Aggregate study dataset changed')
        with np.load(path,allow_pickle=False) as source:return {k:source[k] for k in source.files},audit
    start=iso_us('2026-04-01T00:00:00Z');end=iso_us(CONFIG['test_end'])
    base=price_dataset(delta[(delta['start_us']>=start-240*60_000_000)&(delta['start_us']<end)],.01)
    extras=[]
    for file in feature_files:
        with np.load(file,allow_pickle=False) as source:extras.append({k:source[k] for k in source.files})
    flow={k:np.concatenate([v[k] for v in extras]) for k in extras[0]}
    if (np.diff(flow['origins'])<=0).any():raise ValueError('Overlapping aggregate archives')
    count=len(base['origins']);x=np.empty((count,104));keep=[];rejected={}
    for i,origin in enumerate(base['origins']):
        origin=int(origin)
        if origin<start or base['label_ends'][i]>=end:continue
        position=int(np.searchsorted(flow['origins'],origin))
        if position==len(flow['origins']) or flow['origins'][position]!=origin or not flow['eligible'][position]:
            rejected['aggregate_prefix_quality']=rejected.get('aggregate_prefix_quality',0)+1;continue
        try:prior=cross_vector(delta,spot,origin)
        except ValueError:
            rejected['missing_prior_spot_context']=rejected.get('missing_prior_spot_context',0)+1;continue
        x[len(keep)]=np.concatenate([base['x'][i],prior,flow['activity'][position],flow['side'][position]])
        keep.append(i)
        if i%2000==0:
            headroom();progress(dict(stage='join_trade_origins',checked=i,possible=count),flush=True)
    ids=np.asarray(keep,dtype='int64')
    data={k:base[k][ids] for k in ('origins','label_ends','targets')};data['x']=x[:len(ids)]
    if len(ids)<1000 or not np.isfinite(data['x']).all():raise ValueError('Insufficient/invalid matched trade cohort')
    np.savez_compressed(path,**data)
    audit=dict(study_id=identity,origins=len(ids),features=104,rejected=rejected,
        first_origin_us=int(data['origins'].min()),last_label_end_us=int(data['label_ends'].max()),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    with audit_path.open('x',encoding='utf-8') as output:output.write(canonical(audit))
    return data,audit


def predict_logistic(x, y, parts, width):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.exceptions import ConvergenceWarning
    from .forecast_study import probabilities,temperature
    fit,cal,test=(parts[k] for k in ('fit','calibration','test'))
    if len(np.unique(y[fit]))<2:raise ValueError('Insufficient training classes')
    headroom()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always',ConvergenceWarning)
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=500,random_state=23)).fit(x[fit,:width],y[fit])
    if any(issubclass(v.category,ConvergenceWarning) for v in caught):
        raise ValueError('Fixed logistic model did not converge; no scored result')
    cp=probabilities(model,x[cal,:width])
    loss=lambda t:float(-np.log(np.maximum(1e-9,temperature(cp,t)[np.arange(len(cal)),y[cal]])).mean())
    chosen=min(CONFIG['temperatures'],key=loss)
    result=temperature(probabilities(model,x[test,:width]),chosen)
    return result,dict(temperature=chosen,features=width,max_solver_iterations=int(model[-1].n_iter_.max()),exported=False)


def assessment(predictions):
    common=dict(targets=predictions['targets'],origins=predictions['origins'],
        selected_policy=predictions['candidate'],training_frequency=predictions['training_frequency'])
    result=evidence({**common,'prefix_frequency':predictions['timing_control']},CONFIG)
    result['paired_family_adjusted_7day_intervals']={k.replace('prefix_frequency','timing_control'):v
        for k,v in result['paired_family_adjusted_7day_intervals'].items()}
    result['reasons']=[r.replace('prefix_frequency','timing_control') for r in result['reasons']]
    extra=evidence({**common,'prefix_frequency':predictions['price_control']},CONFIG)
    for key,interval in extra['paired_family_adjusted_7day_intervals'].items():
        if 'prefix_frequency' not in key:continue
        name=key.replace('prefix_frequency','price_control')
        result['paired_family_adjusted_7day_intervals'][name]=interval
        if interval[0]<=0:result['reasons'].append(name+'_not_established')
    if result['selected_coverage']<CONFIG['minimum_selected_coverage']:
        result['reasons'].append('selected_coverage_below_five_percent')
    result['historical_criteria_passed']=not result['reasons']
    result['status']='exploratory_historical_support' if not result['reasons'] else 'historical_direction_not_established'
    result['independent_confirmation']=False
    return result


def run(data,directory,identity):
    from .forecast_study import temperature
    combined=[];metadata=[];began=time.monotonic()
    for number,window in enumerate(folds(CONFIG),1):
        path=directory/f'fold-{number:02d}.npz';audit_path=path.with_suffix('.json')
        if audit_path.exists():
            audit=json.loads(audit_path.read_text())
            if audit['study_id']!=identity or audit['window']!=window or hashlib.sha256(path.read_bytes()).hexdigest()!=audit['sha256']:
                raise ValueError('Saved aggregate fold changed')
            with np.load(path,allow_pickle=False) as source:values={k:source[k] for k in source.files}
        else:
            parts=split(data,window)
            if any(len(parts[k])<m for k,m in [('fit',1000),('calibration',300),('test',100)]):
                raise ValueError('Insufficient fixed chronological partition')
            test=parts['test'];y=data['targets']
            values=dict(origins=data['origins'][test],targets=y[test]);models={}
            for name,width in CONFIG['models'].items():
                values[name],models[name]=predict_logistic(data['x'],y,parts,width)
            fit,cal=parts['fit'],parts['calibration']
            frequency=(np.bincount(y[fit],minlength=3)+1)/(len(fit)+3)
            cp=np.tile(frequency,(len(cal),1))
            loss=lambda t:float(-np.log(temperature(cp,t)[np.arange(len(cal)),y[cal]]).mean())
            temp=min(CONFIG['temperatures'],key=loss)
            values['training_frequency']=temperature(np.tile(frequency,(len(test),1)),temp)
            np.savez_compressed(path,**values)
            audit=dict(study_id=identity,window=window,models=models,frequency_temperature=temp,
                counts={k:len(parts[k]) for k in ('fit','calibration','test')},
                boundaries={k:dict(first_origin_us=int(data['origins'][parts[k]].min()),
                    last_label_end_us=int(data['label_ends'][parts[k]].max())) for k in ('fit','calibration','test')},
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            with audit_path.open('x',encoding='utf-8') as output:output.write(canonical(audit))
        combined.append(values);metadata.append(audit)
        progress(dict(stage='aggregate_fold_complete',fold=number,of=len(folds(CONFIG)),
            elapsed_seconds=round(time.monotonic()-began,2)),flush=True)
    allp={k:np.concatenate([v[k] for v in combined]) for k in combined[0]}
    if (np.diff(allp['origins'])<=0).any():raise ValueError('Overlapping test targets')
    np.savez_compressed(directory/'all-predictions.npz',**allp)
    return dict(schema='candlex-aggtrade-report-v1',study_id=identity,
        primary=assessment(allp),controls={name:metrics(allp[name],allp['targets'],allp['origins'],.6)
            for name in ('price_control','timing_control','training_frequency')},
        folds=metadata,elapsed_fitting_scoring_seconds=round(time.monotonic()-began,2),
        predictions_sha256=hashlib.sha256((directory/'all-predictions.npz').read_bytes()).hexdigest(),
        live_reliability_established=False,model_exported=False,published=False,execution_eligible=False,
        interpretation='Exploratory historical screen on previously inspected Delta outcomes; final archive revisions and assumed event-time embargo. Commercial use restricted by dataset terms.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--register-only',action='store_true');args=parser.parse_args()
    if os.name=='nt':
        import ctypes
        kernel=ctypes.windll.kernel32;kernel.GetCurrentProcess.restype=ctypes.c_void_p
        kernel.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(),0x4000):raise OSError('Could not lower research priority')
    headroom();objects=inventory()
    delta,audits=read_sources(['data/candle-downloads/history-cache.sqlite3',
                             'data/forecast-minute-evaluation-20261021/history-cache.sqlite3'])
    spot_root=Path('data/forecast-spot-paxg-20261021');spot_manifest=json.loads((spot_root/'manifest.json').read_text())
    if hashlib.sha256((spot_root/'minutes.npz').read_bytes()).hexdigest()!=spot_manifest['sha256']:
        raise ValueError('Saved spot minute archive changed')
    identity,directory=register(audits,spot_manifest,objects)
    progress(dict(stage='registered',study_id=identity,directory=str(directory),compressed_bytes=objects['total_compressed_bytes']),flush=True)
    if args.register_only:return
    if (directory/'report.json').exists():raise ValueError('Completed study cannot be overwritten or rerun to seek success')
    with np.load(spot_root/'minutes.npz',allow_pickle=False) as source:spot=source['rows']
    files=[];archive_audits=[]
    for item in objects['objects']:
        path,audit=process(item,spot,progress=progress);files.append(path);archive_audits.append(audit)
    data,dataset_audit=make_dataset(delta,spot,files,directory,identity)
    del delta,spot
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):report=run(data,directory,identity)
    report.update(dataset=dataset_audit,archive_audits=archive_audits)
    plan=json.loads((directory/'plan.json').read_text())
    if source_hashes()!=plan['code_sha256']:raise ValueError('Research source changed during the registered run')
    for name,expected in plan['live_manifest_sha256'].items():
        if hashlib.sha256((directory.parent/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Live model changed during the research comparison')
    with (directory/'report.json').open('x',encoding='utf-8') as output:output.write(canonical(report))
    progress(dict(stage='aggregate_study_complete',study_id=identity,primary=report['primary'],controls=report['controls']),flush=True)


if __name__=='__main__':main()
