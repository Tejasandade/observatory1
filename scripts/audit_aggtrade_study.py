"""Recompute scores/targets and verify the frozen aggregate-trade artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.historical_direction import read_sources
from gold_observatory.flow_forecast import code_fingerprint


def sha(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    directory=args.directory;plan=json.loads((directory/'plan.json').read_text());report=json.loads((directory/'report.json').read_text())
    checks={}
    checks['registered_study_matches']=report['study_id']==plan['study_id']
    checks['sources_unchanged']=all(sha(ROOT/'gold_observatory'/name)==digest for name,digest in plan['code_sha256'].items())
    checks['live_manifests_unchanged']=all(sha(directory.parent/name)==digest for name,digest in plan['live_manifest_sha256'].items())
    manifest=json.loads((directory.parent/'flow-current.json').read_text())
    old=json.loads((directory.parent/manifest['directory']/manifest['plan_file']).read_text())
    checks['existing_flow_trial_sources_unchanged']=code_fingerprint()==old['code_fingerprint']
    checks['prediction_hash']=sha(directory/'all-predictions.npz')==report['predictions_sha256']
    checks['dataset_hash']=sha(directory/'dataset.npz')==report['dataset']['sha256']
    with np.load(directory/'all-predictions.npz',allow_pickle=False) as source:pred={k:source[k] for k in source.files}
    with np.load(directory/'dataset.npz',allow_pickle=False) as source:data={k:source[k] for k in source.files}
    checks['disjoint_ordered_targets']=bool((np.diff(pred['origins'])>=300_000_000).all())
    checks['feature_width']=data['x'].shape[1]==104
    checks['finite_feature_matrix']=bool(np.isfinite(data['x']).all())
    joined=[]
    for n,fold in enumerate(report['folds'],1):
        path=directory/f'fold-{n:02d}.npz'
        checks[f'fold_{n}_hash']=sha(path)==fold['sha256']
        fit,cal,test=(fold['boundaries'][k] for k in ('fit','calibration','test'))
        checks[f'fold_{n}_purge']=fit['last_label_end_us']<cal['first_origin_us'] and cal['last_label_end_us']<test['first_origin_us']
        checks[f'fold_{n}_fixed_models']=all(fold['models'][k]['features']==v and not fold['models'][k]['exported']
            for k,v in plan['config']['models'].items())
        with np.load(path,allow_pickle=False) as source:joined.append({k:source[k] for k in source.files})
    checks['combined_folds_match']=all(np.array_equal(pred[k],np.concatenate([f[k] for f in joined])) for k in pred)
    delta,audits=read_sources([v['path'] for v in plan['delta_sources']])
    checks['delta_sources_unchanged']=audits==plan['delta_sources']
    target_starts=pred['origins']+300_000_000
    position=np.searchsorted(delta['start_us'],target_starts)
    target=delta[position[:,None]+np.arange(5)]
    checks['target_minute_grid']=bool((target['start_us']==target_starts[:,None]+np.arange(5)*60_000_000).all())
    body=target['close'][:,-1]-target['open'][:,0]
    actual=np.where(body>.01,2,np.where(body<-.01,0,1)).astype('int8')
    checks['all_labels_recomputed_from_delta']=bool(np.array_equal(actual,pred['targets']))
    recalculated={}
    for name in ('candidate','price_control','timing_control','training_frequency'):
        q=pred[name];selected=(q.max(axis=1)>=.6)&(q.argmax(axis=1)!=1)
        hits=q.argmax(axis=1)==actual
        row=dict(targets=len(actual),accuracy=float(hits.mean()),
            brier=float(((q-np.eye(3)[actual])**2).sum(axis=1).mean()),
            selected_calls=int(selected.sum()),selected_correct=int(hits[selected].sum()),
            selected_accuracy=float(hits[selected].mean()) if selected.any() else None,
            selected_coverage=float(selected.mean()))
        expected=report['primary'] if name=='candidate' else report['controls'][name]
        checks[name+'_basic_metrics_match']=all(row[k]==expected[k] if isinstance(row[k],int) or row[k] is None
            else bool(np.isclose(row[k],expected[k],rtol=0,atol=1e-12)) for k in
            ('targets','accuracy','brier','selected_calls','selected_accuracy','selected_coverage'))
        checks[name+'_valid_probabilities']=bool(np.isfinite(q).all() and (q>=0).all() and np.allclose(q.sum(axis=1),1))
        recalculated[name]=row
    archive_root=ROOT/'data/forecast-aggtrades-paxg-20261021'
    checks['archive_checksums']=all(sha(archive_root/'archives'/Path(o['url']).name)==o['sha256']
        for o in plan['archive_inventory']['objects'])
    # Registration hashes the downloaded UTF-8 text before Windows text-mode
    # saving expands LF to CRLF. Verify that exact normalized content while
    # retaining the physical file hash too; no other whitespace is changed.
    terms_bytes=(archive_root/'dataset-terms.md').read_bytes()
    terms_hashes=dict(file_sha256=hashlib.sha256(terms_bytes).hexdigest(),
        lf_normalized_sha256=hashlib.sha256(terms_bytes.replace(b'\r\n',b'\n')).hexdigest(),
        registered_sha256=plan['archive_inventory']['terms_sha256'])
    checks['terms_snapshot_hash']=terms_hashes['lf_normalized_sha256']==terms_hashes['registered_sha256']
    checks['monthly_feature_hashes']=all(sha(archive_root/f"features-{o['month']}.npz")==o['feature_sha256']
        for o in report['archive_audits'])
    checks['no_promotion_or_export']=not any(report[k] for k in ('published','execution_eligible','model_exported','live_reliability_established'))
    outcome=dict(study_id=report['study_id'],checks=checks,passed=all(checks.values()),
        terms_snapshot_hashes=terms_hashes,
        independently_recalculated_metrics=recalculated,
        total_new_artifact_bytes=sum(v.stat().st_size for root in (archive_root,directory) for v in root.rglob('*') if v.is_file()),
        performance_claim='Historical exploratory screen; source/metric audit does not establish live reliability.')
    with args.output.open('x',encoding='utf-8') as target:json.dump(outcome,target,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps(outcome))
    if not outcome['passed']:raise SystemExit('Artifact validation failed')


if __name__=='__main__':main()
