"""Audit existing issued flow forecasts against literal native candle bodies.

The original flow trial's one-tick target and fixed proof window are untouched.
This is a separate target-contract diagnostic, never a new certificate.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import time

from .models import now_us


def native_colour(opening,close):return 2 if close>opening else 0 if close<opening else 1


def summarize(pairs):
    out={}
    chosen=[]
    for issue,label,legacy in pairs:
        p=[issue['candidate_probabilities'][k] for k in ('down','flat','up')]
        chosen.append(max(p)>=.6 and max(range(3),key=lambda k:p[k])!=1)
    for name in ('candidate','control','frozen','frequency'):
        rows=[]
        for issue,label,legacy in pairs:
            value=issue['frequency_baseline'] if name=='frequency' else issue[name+'_probabilities']
            p=[value[k] for k in ('down','flat','up')] if isinstance(value,dict) else value
            predicted=max(range(3),key=lambda k:p[k]);selected=max(p)>=.6 and predicted!=1
            rows.append((predicted==label,selected,sum((v-float(k==label))**2 for k,v in enumerate(p))))
        n=len(rows);calls=sum(x[1] for x in rows)
        out[name]={'targets':n,'accuracy':sum(x[0] for x in rows)/n if n else None,
            'brier':sum(x[2] for x in rows)/n if n else None,'selected_calls':calls,
            'selected_accuracy':sum(x[0] and x[1] for x in rows)/calls if calls else None,
            'accuracy_on_candidate_selected_cases':sum(r[0] for r,keep in zip(rows,chosen) if keep)/sum(chosen) if any(chosen) else None}
    n=sum(chosen);hits=sum(native_colour_value==max(range(3),key=lambda k:[issue['candidate_probabilities'][side] for side in ('down','flat','up')][k]) for (issue,native_colour_value,_),keep in zip(pairs,chosen) if keep)
    if n:
        z=1.959963984540054;p=hits/n
        out['candidate']['selected_accuracy_wilson_lower_95']=(p+z*z/(2*n)-z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n)
    else:out['candidate']['selected_accuracy_wilson_lower_95']=None
    out['native_vs_registered_label_changes']=sum(label!=legacy for _,label,legacy in pairs if legacy is not None)
    return out


def audit(database,root='data/forecast-research',clock=now_us):
    root=Path(root);manifest=json.loads((root/'flow-current.json').read_text());directory=root/manifest['directory']
    raw=(directory/manifest['plan_file']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest['plan_sha256']:raise ValueError('Registered flow plan changed')
    plan=json.loads(raw);now=clock();started=time.monotonic();excluded=Counter();pairs=[];revisions=Counter();native={}
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
        db.row_factory=sqlite3.Row;db.set_progress_handler(lambda:int(time.monotonic()-started>10),16000);db.execute('BEGIN')
        for r in db.execute("""SELECT id,event_us,received_us,body FROM events INDEXED BY candle_history
            WHERE instrument='delta:PAXGUSD' AND kind='candle' AND json_extract(body,'$.payload.timeframe')='5m'
            AND event_us>=? AND event_us<=? ORDER BY event_us,seq""",(plan['start_us'],now-30_000_000)):
            e=json.loads(r['body']);c=e['payload'];start=c['start_us'];revisions[start]+=1
            if not c['complete'] or e.get('historical') or not c['end_us']<=r['received_us']<=c['end_us']+90_000_000:continue
            if start not in native:native[start]=(native_colour(c['open'],c['close']),r['id'])
        rows=db.execute('''SELECT i.body,s.actual,s.status,s.forward FROM flow_research_issues i
            LEFT JOIN flow_research_scores s ON s.issue_id=i.id WHERE i.study_id=? AND i.plan_id=?
            AND i.target_start_us>=? AND i.target_start_us<? ORDER BY i.target_start_us LIMIT 6000''',
            (plan['model_id'],plan['plan_id'],plan['start_us'],min(now,plan['end_us'])))
        records=0
        for row in rows:
            records+=1;issue=json.loads(gzip.decompress(row['body']))
            if not issue['eligible'] or not issue['predicted']:excluded['inputs_not_eligible']+=1;continue
            if not issue['as_of_us']<=issue['issued_us']<issue['target_start_us'] or issue['price_input_last_received_us']>issue['issued_us']:
                excluded['invalid_issue_timing']+=1;continue
            if not row['forward'] or row['status']!='resolved':excluded['not_forward_resolved']+=1;continue
            actual=native.get(issue['target_start_us'])
            if actual is None:excluded['timely_native_close_unavailable']+=1;continue
            legacy=row['actual']
            pairs.append((issue,actual[0],legacy))
    return dict(schema='flow-native-target-audit-v1',plan_id=plan['plan_id'],study_id=plan['model_id'],
        registered_window_end_us=plan['end_us'],generated_us=now,records=records,excluded=dict(excluded),
        metrics=summarize(pairs),native_candles_with_revisions=sum(n>1 for n in revisions.values()),
        target='First timely nonhistorical native 5m close, literal own-open body; missing and restart-reconstructed targets are not successes',
        original_trial_changed=False,directional_reliability_established=False,published=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',default='data/observatory.sqlite3');p.add_argument('--output',required=True);args=p.parse_args()
    target=Path(args.output)
    if target.exists():raise ValueError('Do not overwrite a prior native-target audit')
    result=audit(args.database);target.write_text(json.dumps(result,indent=2));print(json.dumps(result))
