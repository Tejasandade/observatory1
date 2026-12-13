from fastapi.testclient import TestClient
from gold_observatory.app import create_app
from gold_observatory.access import AccessSettings,AccessStore
from test_signal_policy import settings,state

ORIGIN='https://policy.example.test'
PASSWORD='policy test passphrase long enough 42!'


def test_private_profile_routes_scope_csrf_validation_and_callback(tmp_path):
    cfg=AccessSettings('private',ORIGIN,str(tmp_path/'access.db'))
    access=AccessStore(cfg.database)
    access.grant('admin',PASSWORD,'owner');access.grant('alice',PASSWORD,'trader');access.grant('bob',PASSWORD,'viewer');access.close()
    app=create_app(str(tmp_path/'market.db'),True,cfg)
    with TestClient(app,base_url=ORIGIN) as client:
        assert client.get('/signal-settings').status_code==401
        assert client.get('/reliability').status_code==401
        assert client.get('/api/reliability').status_code==401
        assert client.get('/api/signal-policy/decisions').status_code==401
        assert client.get('/api/autonomous/history?instrument=delta:BTCUSD&scope=paper').status_code==401
        def login(name):
            assert client.post('/api/access/login',json={'username':name,'password':PASSWORD},headers={'Origin':ORIGIN}).status_code==200
        login('alice')
        assert client.get('/api/autonomous/history?instrument=delta:BTCUSD&scope=paper').status_code==200
        assert client.get('/signal-settings').status_code==200
        assert client.get('/settings').status_code==200
        assert client.get('/api/reliability').status_code==200
        assert client.get('/api/signal-policy/decisions').json()['items']==[]
        assert client.get('/api/settings/overview').json()['can_configure_paper'] is False
        assert client.get('/api/signal-policy').json()['settings']['mode']=='normal'
        body={'revision':0,'settings':settings()}
        assert client.put('/api/signal-policy',json=body,headers={'Origin':'https://other.test'}).status_code==403
        r=client.put('/api/signal-policy',json=body,headers={'Origin':ORIGIN});assert r.status_code==200,r.text
        raw={k:v for k,v in state().items() if k not in ('observed_us','trading_day','profile_hash')}
        r=client.post('/api/signal-policy/account',json={'revision':1,'profile_id':'test','state':raw},headers={'Origin':ORIGIN});assert r.status_code==200,r.text
        assert client.get('/api/signal-policy/review').json()['assessment']['mode']=='prop'
        assert client.get('/api/economic-calendar').status_code==200
        assert client.post('/api/economic-calendar/refresh',json={},headers={'Origin':ORIGIN}).status_code==403
        assert client.get('/signal-results').status_code==200
        results=client.get('/api/entry-results').json()
        assert results['execution_enabled'] is False and results['forward']['summary']['total']==0
        assert client.get('/api/signal-policy/connection').json()['live_connected'] is False
        assert app.state.runtime.telegram.signal_policy is not None
        from test_entry_rollout import export
        from gold_observatory.models import now_us
        from gold_observatory.signal_policy import trading_day
        payload=export(now=now_us());payload['reset_day']=trading_day(settings()['profiles'][0],now_us())
        imported=client.post('/api/signal-policy/account/import',json={'revision':2,'profile_id':'test','snapshot':payload},headers={'Origin':ORIGIN})
        assert imported.status_code==200,imported.text
        assert imported.json()['accounts']['test']['observed_us']==payload['observed_us']
        login('bob')
        assert client.get('/api/signal-policy').json()['settings']['mode']=='normal'
        assert client.put('/api/signal-policy',json={'revision':0,'settings':settings(),'owner_username':'alice'},headers={'Origin':ORIGIN}).status_code==422
        assert client.put('/api/signal-policy',json=body,headers={'Origin':ORIGIN}).status_code==200
        assert client.get('/api/signal-policy').json()['accounts']=={}
        assert client.get('/api/settings/overview').json()['can_configure_paper'] is False
        login('admin')
        overview=client.get('/api/settings/overview').json()
        assert overview['can_configure_paper'] is True and len(overview['cost_profiles'])==3
        assert overview['mode']=='normal' and overview['profiles']==0
