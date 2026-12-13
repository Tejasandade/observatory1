import asyncio
import copy
import gzip
import hashlib
import json
import sqlite3

import pytest

from gold_observatory.directional_evidence import PROOF_RULES
from gold_observatory.flow_forecast import FEATURE_NAMES,FlowResearch,code_fingerprint,validate
from gold_observatory.minute_features import MINUTE,PARENT
from gold_observatory.minute_forecast import MinuteForecast
from gold_observatory.models import canonical,digest
from gold_observatory.storage import Store
from tests.test_advanced_minute import advanced_bundle
from tests.test_minute_forecast import minutes


def bundle_for(rows):
    old=advanced_bundle(rows)
    return {'schema':'candlex-flow-v1','version':'sampled-flow-next-v1','study_id':'flow-fixture',
        'instrument':'delta:PAXGUSD','timeframe':'5m','phase':4,'feature_names':FEATURE_NAMES,'tick_size':.01,
        'feature_low':[-100000.]*len(FEATURE_NAMES),'feature_high':[100000.]*len(FEATURE_NAMES),
        'heads':{'candidate':{'model':{'kind':'prior','probabilities':[.15,.05,.8]},'temperature':1.},
            'control':{'model':{'kind':'prior','probabilities':[.45,.05,.5]},'temperature':1.}},
        'partitions':old['partitions'],'price_incumbent_study_id':old['study_id'],'frequency_baseline':[.45,.1,.45],
        'execution_eligible':False,'promotion_status':'prospective_shadow_only'}


def plan_for(bundle,start,raw_hash='hash'):
    p={'model_id':bundle['study_id'],'model_sha256':raw_hash,'created_us':start-MINUTE,
        'start_us':start,'end_us':start+30*86400000000,'rules':copy.deepcopy(PROOF_RULES),'code_fingerprint':code_fingerprint()}
    p['plan_id']=digest(p);return p


def test_live_checkpoint_receipt_cutoff_immutability_and_separate_score(monkeypatch):
    import gold_observatory.flow_forecast as module
    rows=minutes(600);start=rows[240]['start_us'];moment=[rows[243]['end_us']+5_000_000]
    store=Store(':memory:');price=MinuteForecast(store,start);price.bundle=advanced_bundle(rows)
    price.update(rows[:244],moment[0],.01)
    candidate=FlowResearch(store,start,clock=lambda:moment[0]);candidate.bundle=bundle_for(rows)
    candidate.plan=plan_for(candidate.bundle,start+PARENT)
    calls=[]
    def reader(path,lo,hi,volume):
        calls.append((lo,hi,volume));return {'eligible':True,'reasons':[],'values':[0.]*24,'cutoff_us':hi,'source_hash':'fixture','identity_verified':False}
    monkeypatch.setattr(module,'read_flow',reader)
    asyncio.run(candidate.update(rows[:244],moment[0],.01,price.current,'fixture'))
    run=copy.deepcopy(candidate.current)
    assert calls==[(start,start+4*MINUTE,400.)]
    assert run['predicted'] and run['issued_us']<run['target_start_us'] and not run['execution_eligible']
    assert run['data_quality']['cutoff_us']==run['as_of_us']
    assert not candidate.snapshot('delta:PAXGUSD','5m',moment[0])['directional_proof']['supported']
    candidate.last_parent=None
    asyncio.run(candidate.update(rows[:244],moment[0]+1,.01,price.current,'fixture'))
    assert candidate.current==run and len(calls)==1
    moment[0]=rows[251]['end_us']+35_000_000
    asyncio.run(candidate.update(rows[:252],moment[0],.01,None,'fixture'))
    score=store.db.execute('SELECT * FROM flow_research_scores WHERE issue_id=?',(run['id'],)).fetchone()
    assert score['status']=='resolved' and score['forward']==1 and score['selected']==1
    # Resolving an existing prediction after a restart cannot create forward evidence.
    with store.db:store.db.execute('DELETE FROM flow_research_scores')
    restarted=FlowResearch(store,run['issued_us']+1);restarted.resolve(rows[:252],moment[0])
    assert store.db.execute('SELECT forward FROM flow_research_scores').fetchone()[0]==0
    store.close()


def test_reader_failure_records_quality_rejection_without_affecting_price(monkeypatch):
    import gold_observatory.flow_forecast as module
    rows=minutes(600);start=rows[240]['start_us'];now=rows[243]['end_us']+5_000_000
    store=Store(':memory:');price=MinuteForecast(store,start);price.bundle=advanced_bundle(rows);price.update(rows[:244],now,.01)
    saved=copy.deepcopy(price.current);flow=FlowResearch(store,start,clock=lambda:now)
    flow.bundle=bundle_for(rows);flow.plan=plan_for(flow.bundle,start+PARENT)
    def fail(*args):raise sqlite3.OperationalError('busy')
    monkeypatch.setattr(module,'read_flow',fail)
    asyncio.run(flow.update(rows[:244],now,.01,price.current,'fixture'))
    assert not flow.current['predicted'] and 'flow_reader_unavailable' in flow.current['data_quality']['reasons']
    assert price.current==saved
    assert flow.snapshot('delta:BTCUSD','5m',now)['status']=='unsupported'
    store.close()


def test_hash_bound_plan_and_numeric_artifacts_fail_closed(tmp_path):
    rows=minutes(600);bundle=bundle_for(rows);validate(bundle)
    root=tmp_path/'research';directory=root/'flow-fixture';directory.mkdir(parents=True)
    raw=gzip.compress(canonical(bundle).encode());(directory/'model.json.gz').write_bytes(raw)
    model_hash=hashlib.sha256(raw).hexdigest();plan=plan_for(bundle,rows[240]['start_us']+PARENT,model_hash)
    text=canonical(plan);(directory/'forward.json').write_text(text)
    manifest={'schema':'candlex-flow-manifest-v1','directory':directory.name,'file':'model.json.gz','study_id':bundle['study_id'],
        'sha256':model_hash,'plan_file':'forward.json','plan_sha256':hashlib.sha256(text.encode()).hexdigest(),'execution_eligible':False}
    pointer=root/'flow-current.json';pointer.write_text(canonical(manifest))
    store=Store(':memory:');engine=FlowResearch(store,0,root);engine.refresh()
    assert engine.bundle and engine.plan and not engine.error
    plan['rules']['minimum_targets']=1;(directory/'forward.json').write_text(canonical(plan));engine.stamp=None;engine.refresh()
    assert engine.bundle is None and engine.error
    bundle['heads']['candidate']['model']['probabilities']=[1.,1.,1.]
    with pytest.raises(ValueError,match='prior'):validate(bundle)
    store.close()


def test_proof_queries_use_numeric_forward_scores_and_freeze_result():
    rows=minutes(600);bundle=bundle_for(rows);store=Store(':memory:');engine=FlowResearch(store,0)
    start=rows[240]['start_us']+PARENT;engine.bundle=bundle;engine.plan=plan_for(bundle,start)
    plan=engine.plan
    with store.db:
        for day in range(30):
            for n in range(100):
                target=start+day*86400000000+n*PARENT;key=f'{day}/{n}';selected=int(n<40)
                correct=int(n<30 or 40<=n<80);control=int(n<22 or 40<=n<70);frozen=int(n<21 or 40<=n<65)
                store.db.execute('INSERT INTO flow_research_issues VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (key,bundle['study_id'],plan['plan_id'],target-PARENT,target,target+PARENT,target-MINUTE,1,1,b'fixture'))
                store.db.execute('INSERT INTO flow_research_scores VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (key,bundle['study_id'],plan['plan_id'],target,target//86400000000,'resolved',1,correct,control,frozen,.3,.4,.45,.75 if selected else .5,selected,2,.5))
    engine.update_proof(plan['end_us']+11*MINUTE)
    assert engine.proof['supported'] and engine.proof['targets']==3000
    assert store.db.execute('SELECT COUNT(*) FROM flow_research_proofs').fetchone()[0]==1
    frozen=copy.deepcopy(engine.proof)
    with store.db:store.db.execute('UPDATE flow_research_scores SET correct=0')
    engine.update_proof(plan['end_us']+12*MINUTE)
    assert engine.proof==frozen
    assert not engine.snapshot('delta:PAXGUSD','5m',plan['end_us']+8*86400000000)['directional_proof']['supported']
    store.close()
