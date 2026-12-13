"""Read-only integrity, label and metric audit of the 101-interval screen."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory.interval_screen import frame_key,resample
from gold_observatory.historical_direction import read_sources,metrics
from gold_observatory.flow_forecast import code_fingerprint
from gold_observatory.timeframes import VIEW_FRAMES


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=json.loads((a.directory/'plan.json').read_text());report=json.loads((a.directory/'report.json').read_text())
    frames=report['frames'];checks={}
    checks['registered_sources']=all(sha(ROOT/'gold_observatory'/n)==h for n,h in plan['code_sha256'].items())
    checks['manifest_unchanged']=all(sha(ROOT/'data/forecast-research'/n)==h for n,h in plan['live_manifests_sha256'].items())
    active=json.loads((ROOT/'data/forecast-research/flow-current.json').read_text())
    old=json.loads((ROOT/'data/forecast-research'/active['directory']/active['plan_file']).read_text())
    checks['flow_trial_sources_unchanged']=code_fingerprint()==old['code_fingerprint']
    checks['exact_frame_inventory']=len(frames)==101 and {r['timeframe'] for r in frames}==set(VIEW_FRAMES)
    checks['portable_filenames']=len({frame_key(f).casefold() for f in VIEW_FRAMES})==101
    source,audits=read_sources([s['path'] for s in plan['sources']])
    checks['data_sources_unchanged']=audits==plan['sources']
    checks['not_published']=not any(report[k] for k in ('published','model_exported','execution_eligible','live_reliability_established'))
    scored=[]
    for row in frames:
        f=row['timeframe'];stem=frame_key(f)
        checks[f+'_frame_record']=json.loads((a.directory/(stem+'.json')).read_text())==row and row['study_id']==plan['study_id']
        bars=resample(source,f)
        checks[f+'_bar_count']=len(bars)==row['complete_bars']
        if row['status']!='scored':continue
        path=a.directory/(stem+'.npz');checks[f+'_prediction_hash']=sha(path)==row['predictions_sha256']
        with np.load(path,allow_pickle=False) as saved:v={k:saved[k] for k in saved.files}
        i=np.searchsorted(bars['end_us'],v['origins'])
        checks[f+'_target_grid']=bool(np.array_equal(bars['end_us'][i],v['origins']) and np.array_equal(bars['end_us'][i+2],v['label_ends']))
        change=bars['close'][i+2]-bars['open'][i+2];truth=np.where(change>.01,2,np.where(change<-.01,0,1)).astype('int8')
        checks[f+'_labels']=bool(np.array_equal(truth,v['targets']))
        b=row['boundaries'];checks[f+'_purged']=b['fit']['last_label_end_us']<b['calibration']['first_origin_us'] and b['calibration']['last_label_end_us']<b['test']['first_origin_us']
        for name,expected in [('selected_policy',row['primary']),('prefix_frequency',row['price_control']),('training_frequency',row['training_frequency'])]:
            q=v[name];actual=metrics(q,truth,v['origins'],.6)
            checks[f+'_'+name+'_probabilities']=bool(np.isfinite(q).all() and (q>=0).all() and np.allclose(q.sum(axis=1),1))
            checks[f+'_'+name+'_metrics']=actual=={k:expected[k] for k in actual}
        scored.append(dict(timeframe=f,targets=len(truth),accuracy=row['primary']['accuracy'],control_accuracy=row['price_control']['accuracy'],
            selected_calls=row['primary']['selected_calls'],selected_accuracy=row['primary']['selected_accuracy'],historical_pass=row['primary']['historical_criteria_passed']))
    out=dict(study_id=plan['study_id'],passed=all(checks.values()),checks=checks,scored_frames=scored,
        artifact_bytes=sum(p.stat().st_size for p in a.directory.rglob('*') if p.is_file()),
        claim='Exploratory historical label/score audit; not independent confirmation or live reliability.')
    with a.output.open('x',encoding='utf-8') as target:json.dump(out,target,indent=2,sort_keys=True,allow_nan=False)
    print(json.dumps(dict(passed=out['passed'],checks=len(checks),failed=[k for k,v in checks.items() if not v],scored_frames=len(scored),artifact_bytes=out['artifact_bytes'])))
    if not out['passed']:raise SystemExit(1)


if __name__=='__main__':main()
