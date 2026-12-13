"""Register a future directional test and activate only its isolated challenger."""
import argparse
import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_observatory.directional_evidence import PROOF_RULES
from gold_observatory.flow_forecast import code_fingerprint,validate
from gold_observatory.minute_features import PARENT
from gold_observatory.models import canonical,digest,now_us


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--directory',required=True)
    p.add_argument('--root',default='data/forecast-research');p.add_argument('--activate-shadow',action='store_true')
    p.add_argument('--supersede-initial-protocol',action='store_true',help='Preserve an initial, under-one-hour plan when strengthening its proof algorithm; never reuse a completed window')
    args=p.parse_args()
    root=Path(args.root).resolve();directory=(root/args.directory).resolve()
    if directory.parent!=root:raise ValueError('Flow directory must be inside research root')
    raw=(directory/'model.json.gz').read_bytes()
    if len(raw)>256*1024:raise ValueError('Flow model exceeds budget')
    bundle=validate(json.loads(gzip.decompress(raw)));model_hash=hashlib.sha256(raw).hexdigest()
    price=json.loads((root/'minute-current.json').read_text(encoding='utf-8'))
    if price['study_id']!=bundle['price_incumbent_study_id']:raise ValueError('Frozen price incumbent changed; register a new comparison')
    now=now_us();start=(now//PARENT+2)*PARENT
    plan={'schema':'candlex-direction-proof-v1','model_id':bundle['study_id'],'model_sha256':model_hash,
        'created_us':now,'start_us':start,'end_us':start+30*86_400_000_000,'rules':copy.deepcopy(PROOF_RULES),
        'instrument':'delta:PAXGUSD','timeframe':'5m','phase':4,'execution_eligible':False,
        'code_fingerprint':code_fingerprint(),
        'retrospective_status':'Insufficient historical evidence; challenger is not the client directional model.'}
    plan['plan_id']=digest(plan)
    manifest={'schema':'candlex-flow-manifest-v1','directory':directory.name,'file':'model.json.gz','study_id':bundle['study_id'],
        'sha256':model_hash,'plan_file':'forward-'+plan['plan_id'][:16]+'.json',
        'plan_sha256':hashlib.sha256(canonical(plan).encode()).hexdigest(),'execution_eligible':False}
    if args.activate_shadow:
        pointer=root/'flow-current.json'
        if pointer.exists():
            previous_raw=pointer.read_bytes();previous=json.loads(previous_raw)
            old_path=(root/previous['directory']/previous['plan_file']).resolve()
            if old_path.parent.parent!=root:raise ValueError('Invalid previous plan path')
            old=json.loads(old_path.read_text(encoding='utf-8'))
            old_rules={k:v for k,v in old['rules'].items() if k!='algorithm_version'}
            new_rules={k:v for k,v in PROOF_RULES.items() if k!='algorithm_version'}
            if (not args.supersede_initial_protocol or now-old['created_us']>3600_000_000 or now>=old['start_us']+PARENT
                    or previous['sha256']!=model_hash or previous['study_id']!=bundle['study_id']
                    or old_rules!=new_rules or old['rules']['algorithm_version']==PROOF_RULES['algorithm_version']):
                raise ValueError('An active study cannot be reset to hunt for a better test result')
            archive=old_path.with_suffix('.superseded-manifest.json')
            if archive.exists():raise ValueError('Previous protocol already archived')
            archive.write_bytes(previous_raw)
            old_path.with_suffix('.superseded.json').write_text(canonical({'superseded_us':now,'plan_id':old['plan_id'],
                'new_plan_id':plan['plan_id'],'reason':'Strengthened the selected hit-rate floor with a day-block lower bound before the first registered target closed. Model weights and every original record retained.'}),encoding='utf-8')
        (directory/manifest['plan_file']).write_text(canonical(plan),encoding='utf-8')
        temporary=root/'flow-current.tmp';temporary.write_text(canonical(manifest),encoding='utf-8');temporary.replace(pointer)
    print(canonical({'activated_shadow':args.activate_shadow,'plan':plan,'manifest':manifest,'client_directional_model_replaced':False}))


if __name__=='__main__':main()
