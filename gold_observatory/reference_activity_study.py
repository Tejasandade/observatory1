"""One fixed venue-reference extension of the native activity/hurdle model."""
import gzip
import hashlib
import json
import os
from pathlib import Path
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'

from . import activity_candle_study as base
from .activity_candle_model import FEATURE_NAMES as PRICE_NAMES, MINUTE, PERIOD
from .models import canonical,now_us

REF_NAMES=['trade_minus_index','mark_minus_index','trade_minus_mark',
           *[f'basis_change_{n}' for n in (5,15,60)],
           *[f'index_return_{n}' for n in (1,5,15,60)],
           *[f'oi_log_change_{n}' for n in (5,15,60)],'funding_level']
CONFIG={**base.CONFIG,'version':'native-reference-activity-v1','feature_names':PRICE_NAMES+REF_NAMES,
    'reference_lag_minutes':1,'reference_sources':['Delta index','Delta mark','Delta OI','Delta funding'],
    'reference_availability':'Final history; one full-minute event-time embargo. Historical receipt delay remains unverified.',
    'additional_gate':'Also improve accuracy and Brier over matched native activity-only model; no red/green regression',
    'scope':'One precommitted reference extension; no test tuning; previously inspected development history'}
ROOT=Path('data/forecast-activity/405e8c03be51b40e1280')


def reference_vector(rows, refs, origin, phase):
    import numpy as np
    cutoff=origin+phase*MINUTE-MINUTE
    dpos=np.searchsorted(rows['end_us'],cutoff,side='right');delta=rows[max(0,dpos-61):dpos]
    if len(delta)!=61 or int(delta[-1]['end_us'])!=cutoff or (np.diff(delta['start_us'])!=MINUTE).any():raise ValueError('Missing trade context')
    series={}
    for name,a in refs.items():
        pos=np.searchsorted(a['end_us'],cutoff,side='right');s=a[max(0,pos-61):pos]
        if len(s)!=61 or int(s[-1]['end_us'])!=cutoff or not np.array_equal(s['start_us'],delta['start_us']):
            raise ValueError('Reference minutes unavailable by cutoff')
        if not np.isfinite(s['close']).all() or (s['close']<=0).any() and name!='funding':raise ValueError('Invalid reference prices')
        series[name]=s
    c=delta['close'];idx=series['index']['close'];mark=series['mark']['close'];oi=series['oi']['close']
    scale=max(.02,float(np.mean(delta['high']-delta['low']))*5**.5)
    basis=c-idx
    values=[float(basis[-1]/scale),float((mark[-1]-idx[-1])/scale),float((c[-1]-mark[-1])/scale)]
    values += [float((basis[-1]-basis[-n-1])/scale) for n in (5,15,60)]
    values += [float((idx[-1]-idx[-n-1])/scale) for n in (1,5,15,60)]
    values += [float(np.log(oi[-1]/oi[-n-1])*100) for n in (5,15,60)]
    values += [float(series['funding']['close'][-1]*10000)]
    return np.clip(values,-1000,1000)


def main():
    import numpy as np
    import psutil
    from threadpoolctl import threadpool_limits
    from .forecast_error_analysis import paired_day_interval
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    sources={n:hashlib.sha256(Path('data/forecast-reference-20261023',n+'.npz').read_bytes()).hexdigest() for n in ['index','mark','oi','funding']}
    names=['reference_activity_study.py','activity_candle_study.py','activity_candle_model.py']
    plan=dict(config=CONFIG,sources=sources,code={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names})
    identifier=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory=ROOT.parent/('reference-'+identifier);directory.mkdir(exist_ok=True)
    pp=directory/'plan.json'
    if not pp.exists():pp.write_text(canonical({**plan,'registered_us':now_us()}),encoding='utf-8')
    if (directory/'report.json').exists():raise ValueError('Do not overwrite completed experiment')
    print(canonical(dict(stage='registered',directory=str(directory))),flush=True)
    refs={n:np.load(Path('data/forecast-reference-20261023',n+'.npz'))['rows'] for n in sources}
    rows,audit=base.read_rows();data=base.dataset(rows);extra=[];keep=[];rejected=0
    for i,(origin,phase) in enumerate(zip(data['origins'],data['phases'])):
        try:extra.append(reference_vector(rows,refs,int(origin),int(phase)));keep.append(i)
        except ValueError:rejected+=1
    ids=np.asarray(keep,dtype=int);data={k:(v[ids] if k!='audit' else v) for k,v in data.items()}
    data['x']=np.column_stack([data['x'],extra]).astype('float32');del rows,refs,extra
    print(canonical(dict(stage='references',prefixes=len(ids),rejected=rejected,features=data['x'].shape[1])),flush=True)
    # Use the same fit/calibration/export code, without changing its source or
    # the earlier experiment. These bindings exist only in this research process.
    base.CONFIG=CONFIG;base.FEATURE_NAMES=CONFIG['feature_names'];base.VERSION=CONFIG['version']
    with threadpool_limits(limits=1):report=base.train(data,directory)
    predictions=np.load(directory/'predictions.npz');control=np.load(ROOT/'predictions.npz')
    lookup={(int(t),int(p)):i for i,(t,p) in enumerate(zip(control['origins'],control['phases']))}
    ablation={}
    for name,column in [('forming',0),('next',1)]:
        values={}
        for phase in (1,2,3,4):
            ids=np.flatnonzero(predictions['phases']==phase);mapping=np.asarray([lookup[(int(predictions['origins'][i]),phase)] for i in ids])
            y=predictions['targets'][ids,column];p=predictions[name][ids];b=control[name][mapping];times=predictions['origins'][ids]
            gain=(p.argmax(axis=1)==y).astype(float)-(b.argmax(axis=1)==y)
            loss=((b-np.eye(3)[y])**2).sum(axis=1)-((p-np.eye(3)[y])**2).sum(axis=1)
            values[str(phase)]=dict(candidate=base.metric(p,y),activity_control=base.metric(b,y),
                accuracy_gain_interval=paired_day_interval(gain,times),brier_gain_interval=paired_day_interval(loss,times))
        ablation[name]=values
    report.update(study_id=identifier,sources=audit,reference_missing_prefixes=rejected,reference_ablation=ablation,
                  reliability_established=False)
    (directory/'report.json').write_text(canonical(report),encoding='utf-8')
    print(canonical(dict(stage='complete',directory=str(directory),ablation=ablation)),flush=True)


if __name__=='__main__':main()
