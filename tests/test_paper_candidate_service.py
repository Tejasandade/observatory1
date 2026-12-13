import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.models import now_us,digest
from gold_observatory.paper_candidate import load_plan,hashes,source_context,MARKET
from gold_observatory.paper_candidate_service import register,reader,source_boundary,check_boundary
from gold_observatory.storage import Store


def telemetry(tmp_path,**changes):
    now=now_us()
    body={'capture_failed':False,'candidate_source':{'now_us':now-8_000_000,'blocked':None,'quote_fresh':True,
        'candidate_code_identity':digest(hashes()),
        'clock':{'status':'checked','host_offset_s':0},'product':{'tick_size':.01,'available_us':now-3600_000_000}}}
    body.update(changes);path=tmp_path/'runtime.json';path.write_text(json.dumps(body));return path


def test_registration_is_create_only_freezes_costs_and_cannot_backdate_from_old_telemetry(tmp_path):
    source=tmp_path/'market.sqlite3';Store(str(source)).close();plan=tmp_path/'protocol.json'
    before=time.time_ns()//1000
    p=register(source,telemetry(tmp_path),plan)
    assert p['registered_us']>before and p['registered_us']-before<10_000_000
    assert p['requirements']['maximum_admissions']==100 and p['cost_profile']['allowance']==1.25
    assert not p['execution_enabled'] and not p['promotion_allowed']
    assert load_plan(plan)['checksum']==p['checksum']
    with pytest.raises(FileExistsError):register(source,telemetry(tmp_path),plan)


def test_registration_refuses_stale_or_failed_source_and_reader_cannot_write(tmp_path):
    source=tmp_path/'market.sqlite3';Store(str(source)).close()
    with pytest.raises(ValueError,match='Fresh'):register(source,telemetry(tmp_path,capture_failed=True),tmp_path/'p.json')
    db=reader(source)
    try:
        with pytest.raises(sqlite3.OperationalError):db.execute('CREATE TABLE should_not_exist(x)')
        b=source_boundary(db);check_boundary(db,b)
    finally:db.close()


def test_source_identity_change_is_detected(tmp_path):
    source=tmp_path/'market.sqlite3';s=Store(str(source))
    with s.db:s.db.execute('INSERT INTO compressed_depth(instrument,event_us,received_us,body) VALUES(?,?,?,?)',('delta:PAXGUSD',1,1,b'original'))
    db=reader(source)
    b=source_boundary(db)
    with s.db:s.db.execute('UPDATE compressed_depth SET body=?',(b'changed',))
    with pytest.raises(ValueError,match='identity'):check_boundary(db,b)
    db.close();s.close()


def test_candidate_page_is_read_only_and_offline_runtime_never_starts_collection(tmp_path):
    with TestClient(create_app(str(tmp_path/'offline.sqlite3'),offline=True)) as client:
        r=client.get('/api/paper-candidate')
        assert r.status_code==200 and r.json()['status']=='not_enabled'
        assert not r.json()['execution_enabled']
        assert 'own portfolio' in client.get('/paper-candidate').text
        assert client.post('/api/paper-candidate',json={}).status_code==405
        assert client.app.state.paper_candidate is None


def test_metadata_without_provider_time_gets_a_stable_first_observation(monkeypatch):
    from types import SimpleNamespace
    from gold_observatory.clock import CLOCK
    monkeypatch.setattr(CLOCK,'status',lambda:{'status':'checked'})
    now=now_us();runtime=SimpleNamespace(products={MARKET:{'tick_size':'.01','contract_value':'.001'}},
        offline=False,fatal=None,clock_block=lambda:False,health={(MARKET,'book_full'):{'event_us':now,'received_us':now}})
    first=source_context(runtime,now);second=source_context(runtime,now+1_000_000)
    assert first['product']['available_us']==second['product']['available_us']==now
    assert 'First observation' in first['product']['availability_basis']
    assert 'available_us' not in runtime.products[MARKET]
    runtime.products[MARKET]['tick_size']='.1'
    assert source_context(runtime,now+2_000_000)['product']['available_us']==now+2_000_000


def test_registration_rejects_stale_loaded_worker_code(tmp_path):
    source=tmp_path/'market.sqlite3';Store(str(source)).close();path=telemetry(tmp_path)
    body=json.loads(path.read_text());body['candidate_source']['candidate_code_identity']='old-worker'
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError,match='code identity'):register(source,path,tmp_path/'p.json')
