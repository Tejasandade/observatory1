"""One frozen longer-horizon learner on native Delta contracts, no live writes."""
from datetime import datetime,timezone
import gzip
import json
import os
from pathlib import Path
import sys

for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import session_net_engine as model
from gold_observatory import trade_quality as tq
from gold_observatory.breakout_admission import score
from scripts.study_defensive_swing import checked,sha,write,digest,canonical,stamp
from scripts.study_breakout_admission import load_rows,INPUTS

DEST=ROOT/'artifacts/session-net-engine-20261103'
PERIODS={'training':['2026-03-01T00:00:00Z','2026-06-01T00:00:00Z'],
         'probability_calibration':['2026-06-01T00:00:00Z','2026-07-01T00:00:00Z'],
         'qualification':['2026-07-01T00:00:00Z','2026-09-01T00:00:00Z'],
         'evaluation':['2026-09-01T00:00:00Z','2026-11-01T00:00:00Z']}


def register():
    DEST.mkdir(exist_ok=True);source=checked(INPUTS/'manifest.json')
    files=['gold_observatory/session_net_engine.py','scripts/study_session_net_engine.py',
           'gold_observatory/trade_quality.py','gold_observatory/strategy_lab.py',
           'gold_observatory/breakout_admission.py']
    path=DEST/'protocol.json'
    if not path.exists():
        prior=checked(ROOT/'artifacts/breakout-admission-20261102-v1_1/protocol.json')
        costs={m:{'costs':p['declared_cost'],'tick':p['tick'],'spread':p['spread'],
                  'slippage':p['slippage'],'fee_per_side':p['taker_rate']*1.18}
               for m,p in prior['products'].items()}
        spec={'version':model.VERSION,'registered_utc':datetime.now(timezone.utc).isoformat(),
              'code_sha256':{f:sha(ROOT/f) for f in files},'input_checksum':source['checksum'],
              'costs':costs,'cost_source_protocol':prior['checksum'],'settings':model.SETTINGS,'scenarios':model.SCENARIOS,'periods':PERIODS,
              'features':tq.FEATURE_NAMES,'primary':'One shared 24-hour net-action learner, both assets and directions; HistGradientBoosting regression plus regularized logistic profit probability, Platt calibrated on June only. No search/retuning.',
              'execution':'Native hourly price bars; one extra hour after decision, two in stress. Three prior ATR stop; worse opening stop gap, no target. One position per asset, six-hour decision grid. Report net decision-risk units, not actual account returns. Fees/GST, declared round-trip allowance, adverse tick/spread/slip and adverse notional carry. Stress doubles costs/carry and fills stops at the adverse bar extreme.',
              'qualification':'Training outcomes purged before June; calibration outcomes purged before July. Require >=30 qualification trades on >=20 dates, >=30 evaluation trades on >=20 dates, zero unknown paths, both assets positive in qualification and evaluation, positive 97.5% seven-day-block daily net-R lower bounds qualification/evaluation and evaluation stress. A failed qualification prevents promotion even if the later test wins.',
              'limits':'All these historical prices were examined in prior project work. Exploratory chronological challenge, not certified untouched. Historical final revisions and reference arrivals are unverified; lag references by sixty seconds. Rates are predictors, never claimed as verified settlement payments. Net trade probabilities are not candle-colour probabilities.',
              'promotion_allowed':False,'execution_enabled':False,'fit_threads':1}
        spec['checksum']=digest(spec);write(path,spec)
    plan=checked(path)
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen session engine changed')
    if plan['input_checksum']!=source['checksum']:raise ValueError('Input manifest changed')
    return plan,source


def main():
    plan,source=register()
    if sys.argv[1:]==['register']:print(canonical({'registered':True,'checksum':plan['checksum']}));return
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    reference={m:{k:load_rows(v) for k,v in d['references'].items()} for m,d in source['markets'].items()}
    references=tq.References(reference);records={name:[] for name in model.SCENARIOS};exclusions={}
    for market,d in source['markets'].items():
        bars=load_rows(d['native']['1h']);cost={**plan['costs'][market],'market':market}
        for scenario,params in model.SCENARIOS.items():
            rows,why=model.build(bars,market,references,cost,params);records[scenario].extend(rows);exclusions[market+' '+scenario]=why
        print(canonical({'dataset':market,'native_hours':len(bars)}),flush=True)
    for rows in records.values():rows.sort(key=lambda r:(r['event_us'],r['market'],-r['side']))
    train=model.fit_rows(records['base'],*[stamp(s) for s in PERIODS['training']]);cal=model.fit_rows(records['base'],*[stamp(s) for s in PERIODS['probability_calibration']])
    x=np.array([r['features'] for r in train]);y=np.array([r['trade']['net_r'] for r in train]);cx=np.array([r['features'] for r in cal]);cy=np.array([r['trade']['net_r']>0 for r in cal],dtype=int)
    with threadpool_limits(limits=1):
        reg=HistGradientBoostingRegressor(**model.SETTINGS['regressor']).fit(x,y)
        scaler=StandardScaler().fit(x);classifier=LogisticRegression(**model.SETTINGS['classifier']).fit(scaler.transform(x),(y>0).astype(int))
        logits=classifier.decision_function(scaler.transform(cx)).reshape(-1,1)
        calibrator=LogisticRegression(C=1.,max_iter=300,random_state=20261103).fit(logits,cy)
        report={'protocol_checksum':plan['checksum'],'train_rows':len(train),'calibration_rows':len(cal),
                'train_latest_outcome_us':max(r['trade']['exit_us'] for r in train),
                'calibration_latest_outcome_us':max(r['trade']['exit_us'] for r in cal),'exclusions':exclusions,
                'results':{},'promotion_allowed':False,'execution_enabled':False}
        audit={'feature_names':tq.FEATURE_NAMES,'training_feature_mean':scaler.mean_.tolist(),'training_feature_scale':scaler.scale_.tolist(),
               'classifier_coefficients':classifier.coef_[0].tolist(),'classifier_intercept':float(classifier.intercept_[0]),
               'calibration_coefficient':float(calibrator.coef_[0,0]),'calibration_intercept':float(calibrator.intercept_[0])}
        audit['checksum']=digest(audit);write(DEST/'linear-and-calibration.json',audit)
        # Safe numeric tree export, no executable pickle/model deserialization.
        trees=[]
        for iteration in reg._predictors:
            trees.append([{'nodes':tree.nodes.tolist(),'node_fields':list(tree.nodes.dtype.names)} for tree in iteration])
        tree_data={'baseline':reg._baseline_prediction.tolist(),'trees':trees,'learning_rate':model.SETTINGS['regressor']['learning_rate']}
        tree_data['checksum']=digest(tree_data)
        with gzip.open(DEST/'regression-trees.json.gz','xt') as f:f.write(canonical(tree_data))
        for scenario,rows in records.items():
            features=np.array([r['features'] for r in rows]);expected=reg.predict(features);prob=calibrator.predict_proba(classifier.decision_function(scaler.transform(features)).reshape(-1,1))[:,1]
            for period in ('qualification','evaluation'):
                lo,hi=[stamp(s) for s in PERIODS[period]];admissions,skips=model.select(rows,expected,prob,lo,hi,model.SCENARIOS[scenario]);s=score(admissions,lo,hi)
                name=period+'-'+scenario+'.json.gz';payload={'rows':admissions,'score':s,'skipped':skips}
                with gzip.open(DEST/name,'xt') as f:f.write(canonical(payload))
                report['results'].setdefault(period,{})[scenario]={'score':s,'file':name,'checksum':digest(payload),'skipped':skips}
                print(canonical({'period':period,'scenario':scenario,'trades':s['admissions'],'net_r':s['sum_net_r'],'lower':s['daily_sum_net_r_lower_97_5']}),flush=True)
            # All candidates and predictions retained, including rejected fills.
            with gzip.open(DEST/(scenario+'-predictions.jsonl.gz'),'xt') as f:
                for r,p,q in zip(rows,expected,prob):f.write(canonical({**r,'expected_net_r':float(p),'probability_positive_net':float(q)})+'\n')
    q=report['results']['qualification']['base']['score'];e=report['results']['evaluation']['base']['score'];s=report['results']['evaluation']['stress']['score']
    checks={'purged_training':report['train_latest_outcome_us']<stamp(PERIODS['training'][1]),
            'purged_probability_calibration':report['calibration_latest_outcome_us']<stamp(PERIODS['probability_calibration'][1]),
            'adequate_trades_and_dates':all(r['admissions']>=30 and r['entry_days']>=20 for r in (q,e)),
            'zero_unknown':all(r['unknown_paths']==0 for r in (q,e,s)),
            'both_assets_positive_in_both_periods':all(len(r['by_market'])==2 and all(a['sum_net_r']>0 for a in r['by_market'].values()) for r in (q,e)),
            'all_required_lower_bounds_positive':all((r['daily_sum_net_r_lower_97_5'] or -1)>0 for r in (q,e,s))}
    report['checks']=checks;report['historical_gate_passed']=all(checks.values());report['checksum']=digest(report);write(DEST/'report.json',report)
    print(canonical({'complete':True,'checks':checks,'checksum':report['checksum']}),flush=True)


if __name__=='__main__':main()
