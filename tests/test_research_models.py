import copy
import gzip
import hashlib
import json

from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.models import digest
from gold_observatory.research_features import FEATURE_NAMES
from gold_observatory.research_models import ResearchModels, validate_bundle
from test_forecast import bars


def bundle_for(rows):
    end=rows[-1]['end_us'];unit=900_000_000
    heads={key:{'model':{'kind':'prior','probabilities':[.4,.2,.4]},'temperature':1,
                'baseline':[.4,.2,.4],'research_gate_passed':False,
                'test':{'origins':400,'brier':.6,'baseline_brier':.6,'accuracy':.4}}
           for key in ('direction_1','direction_2','direction_4','candle_2')}
    paths=[{'features':[0.]*16,'origin_end_us':end-(1000-i)*unit,
            'points':[{'open':h*.1,'high':h*.1+.2,'low':h*.1-.2,'close':h*.1+.05} for h in range(1,5)]} for i in range(16)]
    return {'schema':'candlex-shadow-v1','version':'test-study','study_id':'fixture','instrument':'delta:PAXGUSD',
            'timeframe':'15m','feature_names':FEATURE_NAMES,'tick_size':.1,'heads':heads,
            'price_heads':{str(h):{'model':{'kind':'zero'},'radius50':.5,'radius80':1.,'test':{'mae':1.,'baseline_mae':1.,'coverage80':.8}} for h in range(1,5)},
            'path_library':paths,'feature_mean':[0.]*16,'feature_scale':[1.]*16,'feature_low':[-100.]*16,'feature_high':[100.]*16,
            'partitions':{'trained_through_us':end-500*unit,'calibrated_through_us':end-100*unit,'test':400},
            'execution_eligible':False,'promotion_status':'shadow_only','research_gate_passed':False}


def rows15():
    rows=bars(100);start=rows[0]['start_us']
    for i,b in enumerate(rows):
        b.update(timeframe='15m',start_us=start+i*900_000_000,end_us=start+(i+1)*900_000_000,received_us=start+(i+1)*900_000_000)
    return rows


def test_shadow_inference_is_causal_and_preserves_frozen_origin():
    rows=rows15();model=bundle_for(rows);validate_bundle(model)
    engine=ResearchModels();engine.models['15m']=model;now=rows[-1]['end_us']+10_000_000
    run=engine.predict(rows,'delta:PAXGUSD','15m',now,.1)
    assert run['status']=='experimental' and run['first_unopened_step']==2
    assert run['scored_steps']==[2,4] and not run['execution_eligible']
    assert len(run['scenarios'])>0 and run['points'][1]['candle_evidence']['origins']==400
    engine.cache[('delta:PAXGUSD','15m')]=run
    changed=copy.deepcopy(rows);changed[-1]['close']+=.1
    assert engine.predict(changed,'delta:PAXGUSD','15m',now+1,.1)==run
    assert engine.probe(run,run['reference_close']+1,last_step=4)['status']=='experimental'
    assert engine.predict(rows,'delta:BTCUSD','15m',now,.1) is None
    assert engine.predict(rows,'delta:PAXGUSD','15m',now,.01) is None


def test_numeric_ensembles_are_bounded_and_direction_truth_band_is_recorded():
    rows=rows15();bundle=bundle_for(rows)
    member={'kind':'prior','probabilities':[.4,.2,.4]}
    bundle['heads']['candle_2']['model']={'kind':'ensemble','weights':[.5,.5],'members':[member,member]}
    validate_bundle(bundle)
    engine=ResearchModels();engine.models['15m']=bundle
    run=engine.predict(rows,'delta:PAXGUSD','15m',rows[-1]['end_us']+10_000_000,.1)
    assert run['points'][1]['direction_deadband']>=run['tick_size']
    assert 'atr-target-v2' in run['model_version']
    bundle['heads']['candle_2']['model']['weights']=[-1,2]
    import pytest
    with pytest.raises(ValueError,match='ensemble'):validate_bundle(bundle)


def test_numeric_model_files_require_hashes_and_reject_escape_paths(tmp_path):
    root=tmp_path/'research';directory=root/'study-fixture';directory.mkdir(parents=True)
    model=bundle_for(rows15());raw=gzip.compress(json.dumps(model).encode());(directory/'15m.json.gz').write_bytes(raw)
    manifest={'schema':'candlex-shadow-v1','study_id':'fixture','directory':'study-fixture','execution_eligible':False,
              'files':{'15m':{'file':'15m.json.gz','sha256':hashlib.sha256(raw).hexdigest()}}}
    (root/'current.json').write_text(json.dumps(manifest));engine=ResearchModels(root);engine.refresh()
    assert engine.models['15m']['study_id']=='fixture'
    (directory/'15m.json.gz').write_bytes(raw+b'corrupt');engine.stamp=None;engine.refresh()
    assert engine.error and not engine.models
    manifest['directory']='../outside';(root/'current.json').write_text(json.dumps(manifest));engine.stamp=None;engine.refresh()
    assert engine.error and not engine.models


def test_later_evidence_matches_study_and_never_changes_frozen_prediction(tmp_path):
    root=tmp_path/'evidence';root.mkdir();rows=rows15();model=bundle_for(rows)
    evidence={'schema':'candlex-evidence-v1','study_id':'fixture','window':['a','b'],'basis':'Later final revisions',
              'frames':{'15m':{'origins':225,'brier':.54,'baseline_brier':.55}}}
    (root/'evidence-current.json').write_text(json.dumps(evidence))
    engine=ResearchModels(root);engine.models['15m']=model;engine.refresh()
    run=engine.predict(rows,'delta:PAXGUSD','15m',rows[-1]['end_us']+10_000_000,.1)
    engine.cache[('delta:PAXGUSD','15m')]=run
    snapshot=engine.snapshot('delta:PAXGUSD','15m',rows[-1]['end_us']+20_000_000)
    assert snapshot['later_evaluation']['origins']==225
    assert 'later_evaluation' not in run
    engine.evidence['study_id']='other'
    assert 'later_evaluation' not in engine.snapshot('delta:PAXGUSD','15m',rows[-1]['end_us']+20_000_000)


def test_quant_research_and_level_parameters_remain_readonly_and_protected(tmp_path):
    with TestClient(create_app(tmp_path/'api.sqlite3',offline=True)) as client:
        assert client.get('/api/quant?level=-1').status_code==400
        assert client.get('/api/quant?horizon=100').status_code==400
        data=client.get('/api/quant?level=4100&invalidation=4000&horizon=3').json()
        assert data['research']['status']=='blocked'
        assert not data['execution']['live_orders_enabled']
        assert client.post('/api/quant/execute',json={}).status_code==404
