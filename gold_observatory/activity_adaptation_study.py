"""One fixed prequential adaptation policy on the frozen activity model."""
import gzip
import hashlib
import heapq
import json
import os
from pathlib import Path
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[name]='1'

from .activity_candle_study import CONFIG as BASE, read_rows, dataset, iso_us, metric, adjust
from .activity_candle_model import MINUTE,PERIOD
from .models import canonical,now_us
from .online_candle_calibration import CandleCalibration

ROOT=Path('data/forecast-activity/405e8c03be51b40e1280')
CONFIG=dict(version='activity-prequential-calibration-v1',parent_model=str(ROOT),window_days=7,strength=200.,minimum=128,maximum=4096,
    ratios=[.5,2.],warmup_start=BASE['fit_end'],test_start=BASE['calibration_end'],test_end=BASE['test_end'],
    observation_delay_seconds=30,training='Frozen activity models; no tree refitting or parameter search',
    evaluation='Every target predicted before its future outcome; per-target per-phase state',
    scope='Previously inspected development history, not independent reliability proof',execution_eligible=False)


def main():
    import numpy as np
    import psutil
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    from .minute_comparison import numeric_probabilities
    from .forecast_error_analysis import paired_day_interval
    sources={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['model.json.gz','predictions.npz']}
    code={name:hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in ['online_candle_calibration.py','activity_adaptation_study.py']}
    plan=dict(config=CONFIG,sources=sources,code=code);identifier=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory=ROOT.parent/('adaptive-'+identifier);directory.mkdir(exist_ok=True)
    path=directory/'plan.json'
    if not path.exists():path.write_text(canonical({**plan,'registered_us':now_us()}),encoding='utf-8')
    if (directory/'report.json').exists():raise ValueError('Completed policy cannot be overwritten')
    print(canonical(dict(stage='registered',directory=str(directory))),flush=True)
    rows,audit=read_rows();data=dataset(rows);del rows
    keep=data['origins']>=iso_us(CONFIG['warmup_start']);data={k:v[keep] for k,v in data.items() if k!='audit'}
    bundle=json.loads(gzip.decompress((ROOT/'model.json.gz').read_bytes()));raw={};reports={};saved={}
    old=np.load(ROOT/'predictions.npz');test=data['origins']>=iso_us(CONFIG['test_start'])
    test &= data['origins']+2*PERIOD<iso_us(CONFIG['test_end'])
    for column,name in enumerate(['forming','next']):
        h=bundle['heads'][name];x=data['x'];keys=np.zeros(len(x),dtype=int)
        pflat=numeric_probabilities(h['flat_model'],x,keys)[:,1]
        pdir=numeric_probabilities(h['direction_model'],x,keys)[:,2]
        f=adjust(pflat,h['flat_temperature']);g=adjust(pdir,h['direction_temperature'])
        p=np.column_stack([(1-f)*(1-g),f,(1-f)*g])
        if not np.array_equal(data['origins'][test],old['origins']) or not np.allclose(p[test],old[name],atol=1e-8):
            raise ValueError('Frozen model or target alignment changed')
        result=np.empty_like(p)
        for phase in (1,2,3,4):
            learner=CandleCalibration();pending=[]
            for pos in np.flatnonzero(data['phases']==phase):
                cutoff=int(data['origins'][pos])+phase*MINUTE
                while pending and pending[0][0]<=cutoff:
                    observed,end,prior,actual=heapq.heappop(pending);learner.observe(prior,actual,end,observed)
                result[pos]=learner.predict(p[pos],cutoff)
                end=int(data['origins'][pos])+(column+1)*PERIOD
                heapq.heappush(pending,(end+30_000_000,end,tuple(p[pos]),int(data['targets'][pos,column])))
        entries={}
        for phase in (1,2,3,4):
            ids=np.flatnonzero(test&(data['phases']==phase));truth=data['targets'][ids,column];times=data['origins'][ids]
            current=result[ids];frozen=p[ids];incumbent=old[name+'_incumbent'][old['phases']==phase]
            row=dict(adapted=metric(current,truth),frozen=metric(frozen,truth),incumbent=metric(incumbent,truth))
            for label,base in [('frozen',frozen),('incumbent',incumbent)]:
                gain=(current.argmax(axis=1)==truth).astype(float)-(base.argmax(axis=1)==truth)
                loss=((base-np.eye(3)[truth])**2).sum(axis=1)-((current-np.eye(3)[truth])**2).sum(axis=1)
                row[label+'_accuracy_gain_interval']=paired_day_interval(gain,times)
                row[label+'_brier_gain_interval']=paired_day_interval(loss,times)
            row['replacement_supported']=bool(current.shape[0]>=1000 and
                row['adapted']['red_green_accuracy']>=row['incumbent']['red_green_accuracy'] and
                all(row[k] is not None and row[k][0]>0 for k in ['incumbent_accuracy_gain_interval','incumbent_brier_gain_interval']))
            entries[str(phase)]=row
        reports[name]=entries;saved[name]=result[test]
        print(canonical(dict(stage='scored',head=name,phases=entries)),flush=True)
    report=dict(study_id=identifier,config=CONFIG,heads=reports,reliability_established=False,sources=audit)
    (directory/'report.json').write_text(canonical(report),encoding='utf-8')
    np.savez_compressed(directory/'predictions.npz',origins=data['origins'][test],phases=data['phases'][test],targets=data['targets'][test],**saved)
    print(canonical(dict(stage='complete',directory=str(directory))),flush=True)


if __name__=='__main__':main()
