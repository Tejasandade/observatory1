import sqlite3
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from gold_observatory.app import create_app
from gold_observatory.access import AccessSettings, AccessStore
from gold_observatory.workspace_store import WorkspaceStore, WorkspaceError

ORIGIN='https://desk.example.com'
PASSWORD='a unique test passphrase 42!'
LAYOUT={'panes':[{'market':'delta:PAXGUSD','frame':'5m'}],'mode':'tiles','selected':0}


def test_scoped_revision_quota_and_durable_reopen(tmp_path):
    path=tmp_path/'settings.sqlite3';s=WorkspaceStore(path)
    first=s.put('alice','layouts','Gold',LAYOUT)
    with pytest.raises(WorkspaceError) as err:s.get('bob','layouts',first['id'])
    assert err.value.status==404
    with pytest.raises(WorkspaceError) as err:s.put('alice','layouts','x',LAYOUT,first['id'],2)
    assert err.value.status==409
    second=s.put('alice','layouts','Updated',LAYOUT,first['id'],1)
    assert second['revision']==2
    s.close();s=WorkspaceStore(path);assert s.get('alice','layouts',first['id'])['name']=='Updated'
    s.archive('alice','layouts',first['id'],2);assert not s.list('alice','layouts')
    s.LIMITS={**s.LIMITS,'layouts':1}
    with pytest.raises(WorkspaceError):s.put('alice','layouts','again',LAYOUT)
    s.close()


def test_private_routes_are_owned_and_viewer_cannot_write(tmp_path):
    cfg=AccessSettings('private',ORIGIN,str(tmp_path/'access.sqlite3'))
    a=AccessStore(cfg.database)
    for role in ('owner','trader','viewer'):a.grant(role+'@example.com',PASSWORD,role)
    a.close();app=create_app(str(tmp_path/'market.sqlite3'),True,cfg)
    with TestClient(app,base_url=ORIGIN) as c:
        def login(role):
            assert c.post('/api/access/login',json={'username':role+'@example.com','password':PASSWORD},headers={'Origin':ORIGIN}).status_code==200
        assert c.get('/api/workspace/layouts').status_code==401
        login('trader');created=c.post('/api/workspace/layouts',json={'name':'Gold','payload':LAYOUT},headers={'Origin':ORIGIN})
        assert created.status_code==201,created.text
        saved=created.json();assert 'owner' not in saved
        assert c.put('/api/workspace/layouts/'+saved['id'],json={'name':'Changed','revision':9,'payload':LAYOUT},headers={'Origin':ORIGIN}).status_code==409
        assert c.post('/api/workspace/layouts',json={'name':'Bad','payload':{'panes':[{'market':'invented','frame':'5m'}]}},headers={'Origin':ORIGIN}).status_code==422
        login('owner');assert c.get('/api/workspace/layouts/'+saved['id']).status_code==404
        login('viewer');assert c.get('/api/workspace/layouts').json()=={'items':[]}
        assert c.post('/api/workspace/layouts',json={'name':'Forbidden','payload':LAYOUT},headers={'Origin':ORIGIN}).status_code==403


def test_replay_source_is_frozen_and_manual_is_not_evidence(tmp_path,monkeypatch):
    import gold_observatory.workspace_api as api
    calls=[]
    def loader(*args):
        calls.append(1)
        return {'bars':[{'start_us':1,'end_us':2}], 'checksum':'frozen', 'trades':[]}
    monkeypatch.setattr(api,'load_replay',loader)
    body={'name':'Study','payload':{'input':{'instrument':'delta:PAXGUSD','before':100,'tick_size':.1},'state':{'index':0},'notes':'review','tags':['breakout']}}
    with TestClient(create_app(str(tmp_path/'market.sqlite3'),True)) as c:
        r=c.post('/api/workspace/sessions',json=body,headers={'Origin':'http://testserver'})
        assert r.status_code==201,r.text
        saved=r.json();assert saved['payload']['model_evidence_eligible'] is False
        body['revision']=1;body['payload']['notes']='updated'
        r=c.put('/api/workspace/sessions/'+saved['id'],json=body,headers={'Origin':'http://testserver'})
        assert r.status_code==200,r.text
        assert len(calls)==1 and r.json()['payload']['report']['checksum']=='frozen'
        body['revision']=2;body['payload']['input']['before']=200
        assert c.put('/api/workspace/sessions/'+saved['id'],json=body,headers={'Origin':'http://testserver'}).status_code==422
