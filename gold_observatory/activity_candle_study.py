"""One frozen activity/hurdle candidate; bounded historical training only."""
import argparse
import gzip
import hashlib
import json
import os
import sqlite3
from pathlib import Path

for _name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

from .activity_candle_model import CONTEXT, FEATURE_NAMES, MINUTE, PERIOD, VERSION, features, predict, target
from .models import canonical, now_us

DAY = 86_400_000_000
CONFIG = dict(version=VERSION, instrument='delta:PAXGUSD', timeframe='5m', tick_size=.01,
    fit_start='2026-07-26T00:00:00Z', fit_end='2026-09-20T00:00:00Z',
    calibration_end='2026-10-01T00:00:00Z', test_end='2026-10-21T08:00:00Z',
    origin_stride=3, phases=[1,2,3,4], feature_names=FEATURE_NAMES, half_life_days=30,
    estimator=dict(max_iter=100,learning_rate=.05,max_leaf_nodes=7,min_samples_leaf=100,
                   l2_regularization=20,max_bins=63,early_stopping=False,random_state=37),
    target='Literal native candle colour; first/last positive-volume minute, exact decimal body sign',
    architecture='Binary flat/moving head times binary red/green head, each target fitted separately',
    temperatures=[.8,1.,1.25,1.5,2.], scope='One precommitted candidate; no test-based parameter search',
    history='Previously inspected final revisions; causal reconstruction, not untouched confirmation',
    protected_window='Do not read outcomes on or after 22 October or modify existing flow studies',
    deployment_gate='At least 1000 next targets and 20 UTC days per phase; positive paired 7-day-block accuracy and Brier gains against incumbent and training frequency, red/green accuracy cannot worsen',
    execution_eligible=False)
PATHS = ('data/candle-downloads/history-cache.sqlite3',
         'data/forecast-minute-evaluation-20261021/history-cache.sqlite3')


def iso_us(s):
    from datetime import datetime
    return int(datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()*1e6)


def read_rows():
    import numpy as np
    start=iso_us(CONFIG['fit_start'])-CONTEXT*MINUTE;end=iso_us(CONFIG['test_end'])
    dtype=[(n,'i8' if n.endswith('_us') else 'f8') for n in ('start_us','end_us','open','high','low','close','volume')]
    arrays=[];audit=[]
    for path in PATHS:
        with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=5) as db:
            db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
            rows=db.execute('SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument=? AND frame=? AND start_s>=? AND start_s<? ORDER BY start_s',
                            (CONFIG['instrument'],'1m',start//1_000_000,end//1_000_000))
            a=np.fromiter(((s*1_000_000,s*1_000_000+MINUTE,o,h,l,c,float('nan') if v is None else v) for s,o,h,l,c,v in rows),dtype=dtype)
            arrays.append(a);audit.append(dict(path=path,rows=len(a),sha256=hashlib.sha256(a.tobytes()).hexdigest()))
    a=np.concatenate(arrays)
    if len(a)<1000 or (np.diff(a['start_us'])<=0).any():
        raise ValueError('Require nonoverlapping ordered histories')
    return a,audit


def dataset(rows):
    import numpy as np
    x=[];legacy=[];origins=[];phases=[];truth=[];audit=dict(targets=0,label_mismatches=0,changed_opens=0,rejected=0)
    # Fixed disjoint target sampling. No UTC-day rotation overlap.
    for i in range(CONTEXT,len(rows)-9):
        parent=int(rows[i]['start_us'])
        if parent%PERIOD or parent//PERIOD%CONFIG['origin_stride']:
            continue
        known=rows[i-CONTEXT:i];future=rows[i:i+10]
        if (np.diff(rows['start_us'][i-CONTEXT:i+10])!=MINUTE).any():
            audit['rejected']+=1;continue
        context=[{k:int(r[k]) if k.endswith('_us') else float(r[k]) for k in rows.dtype.names} for r in known]
        suffix=[{k:int(r[k]) if k.endswith('_us') else float(r[k]) for k in rows.dtype.names} for r in future]
        try:
            labels=[target(suffix[j:j+5],CONFIG['tick_size']) for j in (0,5)]
            fs=[features(context,suffix[:p],parent) for p in CONFIG['phases']]
            from .advanced_minute_features import advanced_features
            old=[advanced_features(context,suffix[:p],CONFIG['tick_size']) for p in CONFIG['phases']]
            if any(f is None for f in fs+old):raise ValueError('Unavailable context')
        except ValueError:
            audit['rejected']+=1;continue
        audit['targets']+=2;audit['label_mismatches']+=sum(t['label']!=t['legacy_label'] for t in labels)
        audit['changed_opens']+=sum(t['changed_open'] for t in labels)
        for phase,f,previous in zip(CONFIG['phases'],fs,old):
            x.append(f['values']);legacy.append(previous['values']);origins.append(parent);phases.append(phase);truth.append([t['label'] for t in labels])
        if len(origins)%4000==0:print(canonical(dict(stage='features',prefixes=len(origins))),flush=True)
    return dict(x=np.asarray(x,dtype='float32'),legacy=np.asarray(legacy,dtype='float32'),origins=np.asarray(origins,dtype='int64'),
                phases=np.asarray(phases,dtype='int8'),targets=np.asarray(truth,dtype='int8'),audit=audit)


def nll(p,y):
    import numpy as np
    return float(-np.log(np.clip(np.where(y,p,1-p),1e-9,1)).mean())


def adjust(p,t):
    import numpy as np
    p=np.clip(p,1e-9,1-1e-9);return 1/(1+np.exp(-np.clip(np.log(p/(1-p))/t,-700,700)))


def metric(p,y):
    import numpy as np
    pred=p.argmax(axis=1);moving=y!=1
    return dict(count=len(y),accuracy=float((pred==y).mean()),brier=float(((p-np.eye(3)[y])**2).sum(axis=1).mean()),
        red_green_targets=int(moving.sum()),red_green_accuracy=float(((p[:,[0,2]].argmax(axis=1)*2)[moving]==y[moving]).mean()),
        truth_counts=np.bincount(y,minlength=3).tolist(),prediction_counts=np.bincount(pred,minlength=3).tolist())


def train(data,directory):
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    from .forecast_study import export_model,temperature
    from .minute_comparison import numeric_probabilities
    from .forecast_error_analysis import paired_day_interval
    cuts=[iso_us(CONFIG[k]) for k in ('fit_end','calibration_end','test_end')]
    origins=data['origins'];ends=origins+2*PERIOD
    fit=np.flatnonzero((origins>=iso_us(CONFIG['fit_start']))&(ends<cuts[0]))
    cal=np.flatnonzero((origins>=cuts[0])&(ends<cuts[1]))
    test=np.flatnonzero((origins>=cuts[1])&(ends<cuts[2]))
    if min(map(len,(fit,cal,test)))<1000:raise ValueError('Insufficient chronological partitions')
    manifest=json.loads(Path('data/forecast-research/minute-current.json').read_text())
    incumbent_raw=Path('data/forecast-research',manifest['directory'],manifest['file']).read_bytes()
    incumbent=json.loads(gzip.decompress(incumbent_raw))
    if hashlib.sha256(incumbent_raw).hexdigest()!=manifest['sha256']:raise ValueError('Incumbent hash mismatch')
    heads={};report={};outputs={}
    weights=np.exp2(-(cuts[0]-origins[fit])/DAY/CONFIG['half_life_days'])
    for column,name in enumerate(('forming','next')):
        y=data['targets'][:,column];moving=y[fit]!=1
        flat=HistGradientBoostingClassifier(**CONFIG['estimator']).fit(data['x'][fit],(y[fit]==1).astype(int),sample_weight=weights)
        direction=HistGradientBoostingClassifier(**CONFIG['estimator']).fit(data['x'][fit][moving],y[fit][moving],sample_weight=weights[moving])
        flat_c=flat.predict_proba(data['x'][cal])[:,1]
        direction_c=direction.predict_proba(data['x'][cal])[:,1]
        fc=min(CONFIG['temperatures'],key=lambda t:nll(adjust(flat_c,t),y[cal]==1))
        mask=y[cal]!=1;dc=min(CONFIG['temperatures'],key=lambda t:nll(adjust(direction_c[mask],t),y[cal][mask]==2))
        head=dict(flat_model=export_model(flat),direction_model=export_model(direction),flat_temperature=fc,direction_temperature=dc)
        q=adjust(flat.predict_proba(data['x'][test])[:,1],fc);up=adjust(direction.predict_proba(data['x'][test])[:,1],dc)
        p=np.column_stack([(1-q)*(1-up),q,(1-q)*up])
        portable=np.array([list(predict(head,[float(v) for v in data['x'][i]]).values()) for i in test[:16]])
        if not np.allclose(p[:16],portable,atol=1e-8):raise ValueError('Portable model parity failed')
        old=incumbent['heads'][name]
        # Its originally trained targets differ, but both forecasts are scored
        # against the SAME native literal candle outcomes in this comparison.
        oldp=temperature(numeric_probabilities(old['model'],data['legacy'][test],np.zeros(len(test),dtype=int)),old['temperature'])
        prior=(np.bincount(y[fit],minlength=3)+1)/(len(fit)+3);base=np.tile(prior,(len(test),1))
        values={}
        for phase in CONFIG['phases']:
            keep=data['phases'][test]==phase;truth=y[test][keep];times=origins[test][keep];pred=p[keep];prev=oldp[keep];freq=base[keep]
            entry=dict(candidate=metric(pred,truth),incumbent=metric(prev,truth),frequency=metric(freq,truth),days=len(np.unique(times//DAY)))
            for label,other in [('incumbent',prev),('frequency',freq)]:
                hit=(pred.argmax(axis=1)==truth).astype(float)-(other.argmax(axis=1)==truth)
                loss=((other-np.eye(3)[truth])**2).sum(axis=1)-((pred-np.eye(3)[truth])**2).sum(axis=1)
                entry[label+'_accuracy_gain_interval']=paired_day_interval(hit,times)
                entry[label+'_brier_gain_interval']=paired_day_interval(loss,times)
            entry['replacement_supported']=bool(len(truth)>=1000 and entry['days']>=20 and
                entry['candidate']['red_green_accuracy']>=entry['incumbent']['red_green_accuracy'] and
                all(entry[k] is not None and entry[k][0]>0 for k in ['incumbent_accuracy_gain_interval','incumbent_brier_gain_interval','frequency_accuracy_gain_interval','frequency_brier_gain_interval']))
            values[str(phase)]=entry
        heads[name]=head;report[name]=values
        outputs[name]=p;outputs[name+'_incumbent']=oldp
        print(canonical(dict(stage='scored',head=name,phases=values)),flush=True)
    bundle=dict(schema='candlex-activity-candle-v1',version=VERSION,feature_names=FEATURE_NAMES,instrument=CONFIG['instrument'],timeframe='5m',tick_size=CONFIG['tick_size'],
        heads=heads,partitions=dict(fit=len(fit),calibration=len(cal),test=len(test),trained_through_us=int(ends[fit].max()),calibrated_through_us=int(ends[cal].max()),test_start_us=int(origins[test].min()),test_end_us=int(ends[test].max())),
        evidence=report,execution_eligible=False,directional_accuracy_established=False,incumbent_study_id=incumbent['study_id'],
        target_contract='native_literal_traded_open_v1')
    (directory/'model.json.gz').write_bytes(gzip.compress(canonical(bundle).encode()))
    np.savez_compressed(directory/'predictions.npz',origins=origins[test],phases=data['phases'][test],targets=data['targets'][test],**outputs)
    return dict(partitions=bundle['partitions'],label_audit=data['audit'],heads=report,incumbent=incumbent['study_id'],execution_eligible=False,
        reliability_established=False,limitations=CONFIG['history'])


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',default='data/forecast-activity');args=parser.parse_args()
    import psutil
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if psutil.virtual_memory().available<400*1024**2:raise RuntimeError('Require 400 MB available before bounded research')
    from threadpoolctl import threadpool_limits
    root=Path(args.root);root.mkdir(parents=True,exist_ok=True)
    names=['activity_candle_model.py','activity_candle_study.py','trajectory_forecast.py','delta_research_targets.py']
    fingerprints={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names}
    plan=dict(config=CONFIG,source_fingerprints=fingerprints)
    identifier=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory=root/identifier;directory.mkdir(exist_ok=True)
    plan_path=directory/'plan.json'
    if plan_path.exists():
        old=json.loads(plan_path.read_text());old.pop('registered_us',None)
        if old!=plan:raise ValueError('Frozen candidate changed')
    else:plan_path.write_text(canonical({**plan,'registered_us':now_us()}),encoding='utf-8')
    if (directory/'report.json').exists():raise ValueError('Do not overwrite completed experiment')
    print(canonical(dict(stage='registered',directory=str(directory))),flush=True)
    with threadpool_limits(limits=1):
        rows,audit=read_rows();print(canonical(dict(stage='read',sources=audit)),flush=True)
        data=dataset(rows);del rows
        print(canonical(dict(stage='dataset',prefixes=len(data['x']),features=len(FEATURE_NAMES),audit=data['audit'])),flush=True)
        report=train(data,directory)
    report.update(study_id=identifier,sources=audit)
    (directory/'report.json').write_text(canonical(report),encoding='utf-8')
    print(canonical(dict(stage='complete',study_id=identifier,directory=str(directory))),flush=True)


if __name__=='__main__':main()
