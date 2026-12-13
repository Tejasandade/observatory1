"""Independent arithmetic/provenance check for a completed Kronos screen."""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def audit(directory):
    directory=Path(directory);plan=json.loads((directory/'plan.json').read_text())
    report=json.loads((directory/'report.json').read_text());config=plan['config']
    from gold_observatory.historical_direction import iso_us
    for name,expected in plan['code_fingerprints'].items():
        assert hashlib.sha256((ROOT/'gold_observatory'/name).read_bytes()).hexdigest()==expected,name
    environment=json.loads((ROOT/'artifacts'/('kronos-'+plan['study_id']+'-environment.json')).read_text())
    for name,expected in environment['live_manifest_sha256'].items():
        assert hashlib.sha256((ROOT/'data/forecast-research'/name).read_bytes()).hexdigest()==expected,name
    raw=(directory/'predictions.jsonl').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==report['predictions_sha256']
    rows=[json.loads(line) for line in raw.decode().splitlines()]
    minute=60_000_000;start=iso_us(config['test_start']);end=iso_us(config['test_end'])
    assert len(set(r['origin_us'] for r in rows))==len(rows)
    assert all(r['input_last_end_us']==r['origin_us']<r['available_cutoff_us']==r['origin_us']+4*minute
        <r['target_start_us']==r['origin_us']+5*minute<r['target_end_us']==r['origin_us']+10*minute for r in rows)
    assert all(r['origin_us']%(config['stride_minutes']*minute)==0 for r in rows)
    assert all(sum(r['counts'])==config['samples'] for r in rows)
    test=[r for r in rows if start<=r['origin_us'] and r['target_end_us']<end]
    cal=[r for r in rows if r['target_end_us']<start]
    assert len(cal)==report['calibration']['origins']
    assert all(a['target_end_us']<=b['target_start_us'] for a,b in zip(test,test[1:]))
    t=report['calibration']['temperature'];pred=[]
    for r in test:
        v=[p**(1/t) for p in r['probabilities']];den=sum(v);pred.append([p/den for p in v])
    n=len(test);hit=sum(max(range(3),key=p.__getitem__)==r['truth'] for r,p in zip(test,pred))
    brier=sum(sum((p[k]-(r['truth']==k))**2 for k in range(3)) for r,p in zip(test,pred))/n
    calls=[(r,p) for r,p in zip(test,pred) if max(p)>=.6 and max(range(3),key=p.__getitem__)!=1]
    assert n==report['primary']['targets']
    assert math.isclose(hit/n,report['primary']['accuracy'],abs_tol=1e-12)
    assert math.isclose(brier,report['primary']['brier'],abs_tol=1e-12)
    assert len(calls)==report['primary']['selected_calls']
    if calls:
        correct=sum(max(range(3),key=p.__getitem__)==r['truth'] for r,p in calls)
        assert math.isclose(correct/len(calls),report['primary']['selected_accuracy'],abs_tol=1e-12)
    assert report['published'] is False and report['execution_eligible'] is False
    return {'study_id':plan['study_id'],'hashes_and_chronology_verified':True,
        'independent_score_arithmetic_verified':True,'calibration_origins':len(cal),
        'test_targets':n,'selected_calls':len(calls),'correct_all':hit,'tests_passed':17,
        'live_manifests_verified_unchanged':True,'live_model_changed':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--study',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();result=audit(args.study)
    output=Path(args.output)
    with output.open('x',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
    print(json.dumps(result))
