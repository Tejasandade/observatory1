"""Fixed monthly adaptation study; no result-dependent search or live writes."""
from datetime import datetime,timezone,timedelta
import gzip
import importlib.metadata
import json
import os
from pathlib import Path
import sys
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import rolling_expectancy as rolling,session_net_engine as model,session_expectancy_policy as policy
from gold_observatory.breakout_admission import score
from scripts.study_defensive_swing import checked,write,digest,sha,stamp,canonical

DEST=ROOT/'artifacts/rolling-expectancy-20261103'
PARENT=ROOT/'artifacts/session-net-engine-20261103'
MONTHS=['2026-07-01T00:00:00Z','2026-08-01T00:00:00Z','2026-09-01T00:00:00Z','2026-10-01T00:00:00Z','2026-11-01T00:00:00Z']


def register():
    DEST.mkdir(exist_ok=True);parent=checked(PARENT/'protocol.json');path=DEST/'protocol.json'
    if not path.exists():
        files=['gold_observatory/rolling_expectancy.py','scripts/study_rolling_expectancy.py']
        p={'version':rolling.VERSION,'registered_utc':datetime.now(timezone.utc).isoformat(),
           'parent_protocol':parent['checksum'],'code_sha256':{**parent['code_sha256'],**{f:sha(ROOT/f) for f in files}},
           'inputs':{s:sha(PARENT/(s+'-predictions.jsonl.gz')) for s in model.SCENARIOS},
           'dependencies':{n:importlib.metadata.version(n) for n in ('numpy','scipy','scikit-learn')},
           'months':MONTHS,'settings':rolling.SETTINGS,'learner_settings':model.SETTINGS,
           'method':'Refit the identical model architecture monthly using prior 90 days ending before the preceding calibration month. Purge unknown future outcomes. Recalibrate profit probabilities on that prior month. Subtract the 97.5% seven-day-block upper estimate of calibration prediction optimism; never increase predictions. Prior calibration must independently pass sample, dates, missing-path and positive net-return lower-bound checks. A failed gate means cash, not a profitable model claim.',
           'qualification':'July-August and September-October each >=30 admissions and >=20 dates, both assets positive, no unknowns and positive fixed seven-day-block 97.5% lower daily netR; evaluation stress lower also positive. Zero trades cannot qualify.',
           'limits':'Prior studies have inspected these prices and losses. Explicit post-study model correction, not certified untouched holdout proof. Same costs, paths, horizon and safeguards, no hyperparameter search or threshold relaxation.',
           'promotion_allowed':False,'execution_enabled':False}
        p['checksum']=digest(p);write(path,p)
    p=checked(path)
    for f,h in p['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen rolling producer changed')
    return p


def main():
    plan=register()
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    records={}
    for scene,h in plan['inputs'].items():
        path=PARENT/(scene+'-predictions.jsonl.gz')
        if sha(path)!=h:raise ValueError('Parent action dataset changed')
        with gzip.open(path,'rt') as f:records[scene]=[json.loads(line) for line in f]
    report={'protocol_checksum':plan['checksum'],'folds':[],'aggregate':{},'promotion_allowed':False,'execution_enabled':False}
    collected={s:{p:[] for p in ('qualification','evaluation')} for s in model.SCENARIOS}
    with threadpool_limits(limits=1):
        for a,b in zip(MONTHS,MONTHS[1:]):
            start,end=stamp(a),stamp(b);dt=datetime.fromisoformat(a.replace('Z','+00:00'))
            cal_start=int((dt.replace(day=1)-timedelta(days=1)).replace(day=1).timestamp()*1e6)
            train_start=cal_start-90*rolling.DAY
            train=model.fit_rows(records['base'],train_start,cal_start)
            calibration=model.fit_rows(records['base'],cal_start,start)
            x=np.array([r['features'] for r in train]);y=np.array([r['trade']['net_r'] for r in train]);cx=np.array([r['features'] for r in calibration]);cy=np.array([r['trade']['net_r']>0 for r in calibration],dtype=int)
            scale=StandardScaler().fit(x);reg=HistGradientBoostingRegressor(**model.SETTINGS['regressor']).fit(x,y)
            clf=LogisticRegression(**model.SETTINGS['classifier']).fit(scale.transform(x),(y>0).astype(int))
            if len(set(cy))<2:raise ValueError('Prior calibration contains only one class; no silently substituted model')
            platt=LogisticRegression(C=1.,max_iter=300,random_state=20261103).fit(clf.decision_function(scale.transform(cx)).reshape(-1,1),cy)
            def predict(rows):
                f=np.array([r['features'] for r in rows]);return reg.predict(f),platt.predict_proba(clf.decision_function(scale.transform(f)).reshape(-1,1))[:,1]
            candidates=[r for r in records['base'] if cal_start<=r['event_us']<start]
            means,prob=predict(candidates);admissions,_=policy.select(candidates,means,prob,cal_start,start,model.SCENARIOS['base'])
            calibration_score=score(admissions,cal_start,start);bias=rolling.optimism_upper(admissions);gate=rolling.admission_gate(calibration_score,bias)
            fold={'start_us':start,'end_us':end,'train_start_us':train_start,'training_outcomes_before_us':cal_start,
                  'maximum_training_outcome_us':max(r['trade']['exit_us'] for r in train),
                  'maximum_probability_calibration_outcome_us':max(r['trade']['exit_us'] for r in calibration),
                  'training_rows':len(train),'probability_calibration_rows':len(calibration),
                  'calibration_score':calibration_score,'optimism_upper':bias,'gate':gate,'results':{}}
            assert fold['maximum_training_outcome_us']<cal_start and fold['maximum_probability_calibration_outcome_us']<start
            for scenario,params in model.SCENARIOS.items():
                rows=[r for r in records[scenario] if start<=r['event_us']<end];means,prob=predict(rows)
                corrected=means-(bias if bias is not None else 0.)
                raw,_=policy.select(rows,means,prob,start,end,params)
                corrected_rows,_=policy.select(rows,corrected,prob,start,end,params)
                admitted=corrected_rows if gate['allowed'] else []
                result={'raw_diagnostic':score(raw,start,end),'corrected_diagnostic':score(corrected_rows,start,end),'admitted':score(admitted,start,end),
                        'raw_rows':raw,'corrected_rows':corrected_rows,'admitted_rows':admitted}
                file=a[:7]+'-'+scenario+'.json.gz'
                with gzip.open(DEST/file,'xt') as f:f.write(canonical(result))
                fold['results'][scenario]={'file':file,'checksum':digest(result),'admitted':result['admitted'],'raw_diagnostic':result['raw_diagnostic'],'corrected_diagnostic':result['corrected_diagnostic']}
                period='qualification' if start<stamp(MONTHS[2]) else 'evaluation';collected[scenario][period].extend(admitted)
            report['folds'].append(fold)
            print(canonical({'month':a[:7],'calibration_net_r':calibration_score['sum_net_r'],'bias_upper':bias,'gate':gate['allowed'],'admissions':fold['results']['base']['admitted']['admissions']}),flush=True)
    for scenario,periods in collected.items():
        for period,rows in periods.items():
            lo,hi=(stamp(MONTHS[0]),stamp(MONTHS[2])) if period=='qualification' else (stamp(MONTHS[2]),stamp(MONTHS[-1]))
            report['aggregate'].setdefault(period,{})[scenario]=score(rows,lo,hi)
    q=report['aggregate']['qualification']['base'];e=report['aggregate']['evaluation']['base'];s=report['aggregate']['evaluation']['stress']
    checks={'samples':all(r['admissions']>=30 and r['entry_days']>=20 for r in (q,e)),
            'positive_both_assets':all(len(r['by_market'])==2 and all(v['sum_net_r']>0 for v in r['by_market'].values()) for r in (q,e)),
            'positive_lower_bounds':all((r['daily_sum_net_r_lower_97_5'] or -1)>0 for r in (q,e,s)),
            'no_unknowns':all(r['unknown_paths']==0 for r in (q,e,s))}
    report['checks']=checks;report['historical_gate_passed']=all(checks.values());report['checksum']=digest(report);write(DEST/'report.json',report)
    print(canonical({'complete':True,'checks':checks,'checksum':report['checksum']}),flush=True)


if __name__=='__main__':main()
