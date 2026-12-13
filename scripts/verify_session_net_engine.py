"""Rebuild decisions, safe numeric model inference, actions and policy results."""
from datetime import datetime,timezone
import gzip
import importlib.metadata
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import session_net_engine as model,session_expectancy_policy as expectancy
from gold_observatory import trade_quality as tq
from gold_observatory.breakout_admission import score
from scripts.study_session_net_engine import PERIODS,DEST,register
from scripts.study_breakout_admission import load_rows
from scripts.study_defensive_swing import checked,sha,digest,canonical,write,stamp


def gzchecked(path):
    with gzip.open(path,'rt') as f:value=json.load(f)
    if digest({k:v for k,v in value.items() if k!='checksum'})!=value['checksum']:raise ValueError('Compressed artifact checksum differs')
    return value


def predict(x,trees,linear):
    net=trees['baseline'][0][0]
    for iteration in trees['trees']:
        for tree in iteration:
            fields={k:i for i,k in enumerate(tree['node_fields'])};nodes=tree['nodes'];index=0
            while True:
                n=nodes[index]
                if n[fields['is_leaf']]:net+=n[fields['value']];break
                if n[fields['is_categorical']]:raise ValueError('Unexpected categorical tree')
                v=x[n[fields['feature_idx']]]
                index=n[fields['left'] if v<=n[fields['num_threshold']] else fields['right']]
    raw=linear['classifier_intercept']+sum((v-m)/s*c for v,m,s,c in zip(x,linear['training_feature_mean'],linear['training_feature_scale'],linear['classifier_coefficients']))
    logit=linear['calibration_intercept']+linear['calibration_coefficient']*raw
    probability=1/(1+math.exp(-logit))
    return net,probability


def main():
    plan,source=register();report=checked(DEST/'report.json');linear=checked(DEST/'linear-and-calibration.json');trees=gzchecked(DEST/'regression-trees.json.gz')
    newer=ROOT/'artifacts/session-expectancy-20261103';ep=checked(newer/'protocol.json');er=checked(newer/'report.json')
    for file,h in ep['code_sha256'].items():
        if sha(ROOT/file)!=h:raise ValueError('Frozen expectancy producer differs')
    reference=tq.References({m:{k:load_rows(v) for k,v in d['references'].items()} for m,d in source['markets'].items()})
    rebuilt={name:[] for name in model.SCENARIOS};bars={}
    for market,meta in source['markets'].items():
        bars[market]=load_rows(meta['native']['1h']);cost={**plan['costs'][market],'market':market}
        for scenario,params in model.SCENARIOS.items():
            rows,_=model.build(bars[market],market,reference,cost,params);rebuilt[scenario].extend(rows)
    count=paths=actions=0;max_prediction=max_arithmetic=0.
    for scenario,rows in rebuilt.items():
        rows.sort(key=lambda r:(r['event_us'],r['market'],-r['side']))
        file=DEST/(scenario+'-predictions.jsonl.gz')
        if sha(file)!=ep['prediction_files'][scenario]:raise ValueError('Bound prediction file differs')
        with gzip.open(file,'rt') as f:saved=[json.loads(line) for line in f]
        if len(rows)!=len(saved):raise ValueError('Feature row count differs')
        for a,b in zip(rows,saved):
            if a!={k:v for k,v in b.items() if k not in ('expected_net_r','probability_positive_net')}:raise ValueError('Rebuilt decision or action differs')
            p,q=predict(a['features'],trees,linear);max_prediction=max(max_prediction,abs(p-b['expected_net_r']),abs(q-b['probability_positive_net']))
            trade=a['trade'];count+=1
            if trade and trade['net_r'] is not None:
                data=bars[a['market']];cost=plan['costs'][a['market']];params=model.SCENARIOS[scenario]
                carry=sum(v['high'] for v in data[trade['entry_index']:trade['exit_index']+1])*params['annual_carry']/8760
                fees=max(cost['costs'],(trade['entry']+trade['exit'])*cost['fee_per_side'])*params['cost_multiplier']
                net=(trade['side']*(trade['exit']-trade['entry'])-fees-carry)/trade['denominator']
                max_arithmetic=max(max_arithmetic,abs(net-trade['net_r']));actions+=1
                if trade['entry_us']-trade['signal_us']!=params['lag_hours']*model.HOUR:raise ValueError('Execution delay differs')
        expected=[r['expected_net_r'] for r in saved];prob=[r['probability_positive_net'] for r in saved]
        for base,output,selector in [(DEST,report,model.select),(newer,er,expectancy.select)]:
            for period,scenarios in output['results'].items():
                lo,hi=[stamp(s) for s in PERIODS[period]];admitted,skipped=selector(rows,expected,prob,lo,hi,model.SCENARIOS[scenario]);item=scenarios[scenario]
                with gzip.open(base/item['file'],'rt') as f:prior=json.load(f)
                replay={'rows':admitted,'score':score(admitted,lo,hi),'skipped':skipped}
                if replay!=prior or digest(replay)!=item['checksum']:raise ValueError('Admission/metric replay differs')
                paths+=1
    if max_prediction>1e-10 or max_arithmetic>1e-10:raise ValueError('Independent inference or arithmetic differs')
    result={'verified_utc':datetime.now(timezone.utc).isoformat(),'protocol_checksum':plan['checksum'],
            'primary_report':report['checksum'],'expectancy_report':er['checksum'],'model_trees_checksum':trees['checksum'],
            'decision_rows_reproduced':count,'related_resolved_action_labels':actions,'policy_paths_reproduced':paths,
            'maximum_independent_prediction_error':max_prediction,'maximum_independent_net_r_error':max_arithmetic,
            'runtime_dependencies':{k:importlib.metadata.version(k) for k in ('numpy','scikit-learn','scipy')},
            'network_used':False,'live_database_used':False,'promotion_allowed':False}
    result['checksum']=digest(result);write(DEST/'replay-proof.json',result);print(canonical(result))


if __name__=='__main__':main()
