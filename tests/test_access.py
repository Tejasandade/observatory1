import asyncio
import json
from types import SimpleNamespace
from pathlib import Path
import base64
import hashlib
import re

import pytest
from fastapi.testclient import TestClient

from gold_observatory.access import AccessSettings, AccessStore, SESSION_SECONDS, WorkstationSecurity, allowed_write, session_hash, CHART_STYLE_HASH, security_headers
from gold_observatory.app import create_app


PASSWORD = 'a unique test passphrase 42!'
ORIGIN = 'https://desk.example.com'


def test_managed_origin_rotation_keeps_app_and_exact_host_security(tmp_path):
    origin_file=tmp_path/'managed-origin.txt'
    settings=AccessSettings(mode='private',origin=ORIGIN,database=str(tmp_path/'access.db'),
        local_origin='http://127.0.0.1:8765',origin_file=str(origin_file))
    store=AccessStore(settings.database);store.grant('owner@example.com',PASSWORD,'owner');store.close()
    app=create_app(str(tmp_path/'market.db'),True,settings)
    with TestClient(app,base_url=ORIGIN) as c:
        assert c.get('/login').status_code==400 # Missing managed origin fails closed.
        origin_file.write_text(ORIGIN,encoding='utf-8')
        assert c.get('/login').status_code==200
        origin_file.write_text('https://new.example.com',encoding='utf-8')
        assert c.get('/login').status_code==400
        assert c.get('https://new.example.com/login').status_code==200
        assert c.get('http://127.0.0.1:8765/login').status_code==200
        assert c.post('https://new.example.com/api/access/login',json={'username':'owner@example.com','password':PASSWORD},headers={'Origin':ORIGIN}).status_code==403
        origin_file.write_text('https://*.example.com',encoding='utf-8')
        assert c.get('https://new.example.com/login').status_code==400


@pytest.fixture
def access(tmp_path):
    settings = AccessSettings('private', ORIGIN, str(tmp_path/'access.sqlite3'), 'Client pilot')
    store = AccessStore(settings.database)
    store.grant('owner@example.com', PASSWORD, 'owner')
    store.grant('trader@example.com', PASSWORD, 'trader')
    store.grant('viewer@example.com', PASSWORD, 'viewer')
    store.close()
    app = create_app(str(tmp_path/'market.sqlite3'), True, settings)
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, app.state.access, settings


def login(client, name='trader@example.com', password=PASSWORD):
    return client.post('/api/access/login', json={'username':name, 'password':password}, headers={'Origin':ORIGIN})


@pytest.mark.parametrize('origin', ['', 'http://public.example', 'https://desk.example.com/', 'https://user:pass@desk.example.com', 'https://*.example.com', 'https://desk.example.com/path', 'https://desk.example.com?foo=1'])
def test_private_origin_configuration_fails_closed(origin):
    with pytest.raises(ValueError):
        AccessSettings('private', origin)


def test_private_startup_requires_owner(tmp_path):
    app = create_app(str(tmp_path/'market.sqlite3'), True, AccessSettings('private', ORIGIN, str(tmp_path/'access.sqlite3')))
    with pytest.raises(RuntimeError, match='requires an owner'):
        with TestClient(app, base_url=ORIGIN):
            pass


def test_alert_account_privacy_and_archive_permissions(access):
    client,_,_=access
    spec=dict(instrument='delta:PAXGUSD',label='Owner private watch',price=4100,basis='bid',direction='either')
    assert login(client,'owner@example.com').status_code==200
    owned=client.post('/api/chart-alerts',json=spec,headers={'Origin':ORIGIN}).json()
    assert owned['owner_username']=='owner@example.com'
    assert login(client).status_code==200
    assert client.get('/api/chart-alerts?instrument=all').json()['items']==[]
    assert client.post('/api/chart-alerts/'+owned['id']+'/archive',json={},headers={'Origin':ORIGIN}).status_code==404
    mine=client.post('/api/chart-alerts',json={**spec,'label':'Client watch'},headers={'Origin':ORIGIN}).json()
    assert mine['owner_username']=='trader@example.com'
    assert client.post('/api/chart-alerts',json={**spec,'owner_username':'owner@example.com'},headers={'Origin':ORIGIN}).status_code==422
    assert len(client.get('/api/chart-alerts?instrument=all').json()['items'])==1
    assert login(client,'owner@example.com').status_code==200
    assert len(client.get('/api/chart-alerts?instrument=all').json()['items'])==2


def test_all_data_and_assets_are_private_and_no_self_registration(access):
    client, _, _ = access
    for path in ['/api/state', '/api/health', '/api/live', '/api/live-snapshot', '/owner', '/api/access/admin/users', '/api/access/me', '/openapi.json', '/static/app.js', '/api/autonomous/history', '/api/research']:
        response = client.get(path)
        assert response.status_code == 401
        assert response.headers['cache-control'] == 'no-store'
        assert 'frame-ancestors' in response.headers['content-security-policy']
    response = client.get('/', follow_redirects=False)
    assert response.status_code == 303 and response.headers['location'] == '/login'
    assert client.get('/login').status_code == 200
    assert client.get('/static/login.js').status_code == 200
    assert client.post('/api/access/register', json={}, headers={'Origin':ORIGIN}).status_code == 401
    assert client.get('/', headers={'Host':'evil.example'}).status_code == 400
    assert client.get('/api/state',headers={'Cf-Access-Authenticated-User-Email':'owner@example.com','X-Forwarded-Proto':'https','X-Forwarded-Host':'desk.example.com'}).status_code == 401


def test_secure_cookie_token_hashes_rotation_and_revocation(access):
    client, store, cfg = access
    response = login(client)
    assert response.status_code == 200 and response.json() == {'status':'signed_in'}
    assert response.headers['x-observatory-response']=='1'
    header = response.headers['set-cookie']
    assert 'HttpOnly' in header and 'Secure' in header and 'SameSite=strict' in header
    assert '__Host-observatory_session=' in header and 'Domain=' not in header
    first = client.cookies.get(cfg.cookie)
    row = store.db.execute('SELECT * FROM sessions').fetchone()
    assert row['token_hash'] == session_hash(first) and first not in str(dict(row))
    assert store.db.execute('SELECT password_hash FROM users LIMIT 1').fetchone()[0].startswith('scrypt-v1$')
    assert PASSWORD not in store.db.execute('SELECT password_hash FROM users LIMIT 1').fetchone()[0]
    assert client.get('/api/access/me').json()['role'] == 'trader'
    assert client.get('/api/state').status_code == 200
    assert login(client).status_code == 200
    assert store.authenticate(first) is None
    assert store.db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1
    store.revoke('trader@example.com', disable=True)
    assert client.get('/api/state').status_code == 401
    assert login(client).status_code == 401


def test_private_csrf_roles_and_owner_controls(access):
    client, store, _ = access
    assert login(client).status_code == 200
    body={'instrument':'delta:BTCUSD','allowance':1,'paper_enabled':False,'minimum_rr':1.5,'label':'Owner test'}
    assert client.put('/api/autonomous/cost-profile', json=body).status_code == 403
    assert client.put('/api/autonomous/cost-profile', json=body, headers={'Origin':'https://evil.example'}).status_code == 403
    assert client.put('/api/autonomous/cost-profile', json=body, headers={'Origin':ORIGIN}).status_code == 403
    level={'instrument':'delta:PAXGUSD','label':'Client zone','type':'FVG','timeframe':'4h','lower':4000,'upper':4005}
    assert client.post('/api/levels', json=level, headers={'Origin':ORIGIN}).status_code == 201
    assert login(client, 'viewer@example.com').status_code == 200
    assert client.get('/api/state').status_code == 200
    assert client.post('/api/levels', json=level, headers={'Origin':ORIGIN}).status_code == 403
    assert login(client, 'owner@example.com').status_code == 200
    assert client.put('/api/autonomous/cost-profile', json=body, headers={'Origin':ORIGIN}).status_code == 200
    assert store.db.execute("SELECT COUNT(*) FROM access_audit WHERE result='forbidden'").fetchone()[0] == 2
    assert client.post('/api/access/logout', json={}, headers={'Origin':ORIGIN}).status_code == 200
    assert client.get('/api/state').status_code == 401


def test_credentials_are_never_reflected_in_validation(access):
    client, _, _ = access
    response=login(client, password='short-secret')
    assert response.status_code == 422 and 'short-secret' not in response.text
    response=client.post('/api/access/login',json={'username':'owner@example.com','password':PASSWORD,'extra':'private'},headers={'Origin':ORIGIN})
    assert response.status_code == 422 and PASSWORD not in response.text and 'owner@example.com' not in response.text


def test_write_allowlist_restricts_future_endpoints():
    assert allowed_write('owner', 'DELETE', '/api/future-administration')
    assert not allowed_write('trader', 'POST', '/api/future-administration')
    assert not allowed_write('trader', 'POST', '/api/levels/anything/another/action')
    assert not allowed_write('viewer', 'PUT', '/api/drawings/123')
    assert allowed_write('trader', 'POST', '/api/drawings/123/archive')
    assert allowed_write('viewer', 'POST', '/api/access/logout')


def test_rate_limit_persists_and_failure_is_generic(access):
    client, store, cfg = access
    for _ in range(6):
        assert login(client, password='the wrong test passphrase').json()['detail'] == 'Sign-in failed'
    store2 = AccessStore(cfg.database)
    try:
        assert store2.login('trader@example.com', PASSWORD) == (None, 'limited')
    finally:
        store2.close()
    response = login(client)
    assert response.status_code == 429 and response.headers['Retry-After'] == '900'
    assert store.db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
    audit = json.dumps([dict(r) for r in store.db.execute('SELECT * FROM access_audit')])
    assert PASSWORD not in audit and 'the wrong test passphrase' not in audit


def test_expiry_reset_disable_and_last_owner(tmp_path):
    now=[10000.0]
    store=AccessStore(str(tmp_path/'access.sqlite3'), clock=lambda:now[0])
    try:
        store.grant('owner', PASSWORD, 'owner')
        token, _ = store.login('owner', PASSWORD)
        now[0]+=SESSION_SECONDS
        assert store.authenticate(token) is None
        now[0]=20000.0
        token, _ = store.login('owner', PASSWORD)
        now[0]-=120
        assert store.authenticate(token) is None # clock rollback cannot extend a new session
        now[0]=20001.0
        with pytest.raises(ValueError, match='last owner'):
            store.revoke('owner', disable=True)
        with pytest.raises(ValueError, match='last owner'):
            store.grant('owner', PASSWORD, 'trader', replace=True)
        store.grant('owner', PASSWORD+' rotated', 'owner', replace=True)
        assert store.authenticate(token) is None
        assert store.login('owner', PASSWORD)[1] == 'denied'
    finally:
        store.close()


def test_invalid_identity_cannot_alias_a_real_account(tmp_path):
    store=AccessStore(str(tmp_path/'access.sqlite3'))
    try:
        store.grant('invalid-identity',PASSWORD,'trader')
        assert store.login('!!!',PASSWORD)==(None,'denied')
        assert store.login('invalid-identity',PASSWORD)[1]=='ok'
    finally:
        store.close()


def test_only_bundled_chart_style_is_allowlisted():
    source=(Path(__file__).parents[1]/'gold_observatory/static/lightweight-charts.js').read_text()
    encoded=re.search(r'kp\.innerText=("(?:\\.|[^"\\])*")',source).group(1)
    css=json.loads(encoded)
    actual='sha256-'+base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
    assert actual==CHART_STYLE_HASH
    policy=security_headers(AccessSettings())['Content-Security-Policy']
    assert "'unsafe-inline'" not in policy and "script-src 'self'" in policy
    assert actual in policy


def test_open_live_stream_stops_on_owner_revocation(access):
    client, store, cfg = access
    assert login(client).status_code == 200
    token = client.cookies.get(cfg.cookie)
    async def disconnected():
        return False
    request = SimpleNamespace(app=client.app, is_disconnected=disconnected,
                              state=SimpleNamespace(access_session_hash=session_hash(token)))
    endpoint = next(route.endpoint for route in client.app.routes if getattr(route, 'path', '') == '/api/live')
    async def run():
        response = await endpoint(request, 'delta:BTCUSD', '1m')
        iterator = response.body_iterator
        assert (await anext(iterator)).startswith('data: ')
        store.revoke('trader@example.com')
        assert 'access-revoked' in await anext(iterator)
        with pytest.raises(StopAsyncIteration):
            await anext(iterator)
    asyncio.run(run())


def test_chunked_body_bound_and_security_headers():
    called=[]
    async def downstream(scope, receive, send):
        called.append(True)
    app=WorkstationSecurity(downstream, AccessSettings())
    messages=[]
    chunks=iter([{'type':'http.request','body':b'x'*5000,'more_body':True},
                 {'type':'http.request','body':b'x'*5000,'more_body':False}])
    async def receive():
        return next(chunks)
    async def send(message):
        messages.append(message)
    scope={'type':'http','method':'POST','path':'/api/levels','raw_path':b'/api/levels','query_string':b'',
           'scheme':'http','headers':[(b'host',b'localhost'),(b'content-type',b'application/json')],
           'server':('localhost',80),'app':SimpleNamespace(state=SimpleNamespace(access=None))}
    asyncio.run(app(scope,receive,send))
    assert not called and messages[0]['status']==413
    assert (b'cache-control',b'no-store') in messages[0]['headers']


def test_owner_grant_reset_disable_and_client_denial(access):
    client, store, _ = access
    login(client)
    assert client.get('/owner').status_code == 403
    assert client.get('/api/access/admin/users').status_code == 403
    body={'username':'new-client', 'password':PASSWORD, 'role':'trader'}
    assert client.post('/api/access/admin/users',json=body,headers={'Origin':ORIGIN}).status_code == 403
    login(client,'owner@example.com')
    assert client.get('/owner').status_code == 200
    assert client.post('/api/access/admin/users',json=body,headers={'Origin':ORIGIN}).status_code == 201
    token,_=store.login('new-client',PASSWORD)
    body['password']=PASSWORD+' rotated'
    assert client.put('/api/access/admin/users',json=body,headers={'Origin':ORIGIN}).status_code == 200
    assert store.authenticate(token) is None
    token,_=store.login('new-client',body['password'])
    assert client.post('/api/access/admin/action',json={'username':'new-client','action':'disable'},headers={'Origin':ORIGIN}).status_code == 200
    assert store.authenticate(token) is None
    assert store.login('new-client',body['password'])[1] == 'denied'
    assert client.post('/api/access/admin/action',json={'username':'owner@example.com','action':'disable'},headers={'Origin':ORIGIN}).status_code == 400
    result=client.get('/api/access/admin/users')
    assert PASSWORD not in result.text and 'password_hash' not in result.text and token not in result.text
    assert any(a['action']=='manage_user' and a['subject']=='owner@example.com' for a in result.json()['audit'])
    body['password']='private-short'
    response=client.put('/api/access/admin/users',json=body,headers={'Origin':ORIGIN})
    assert response.status_code==422 and 'private-short' not in response.text


def test_polling_snapshot_and_exact_local_cookie_boundary(tmp_path):
    local='http://127.0.0.1:8765'
    cfg=AccessSettings('private',ORIGIN,str(tmp_path/'access.sqlite3'),'Pilot','poll',local)
    store=AccessStore(cfg.database);store.grant('owner',PASSWORD,'owner');store.close()
    app=create_app(str(tmp_path/'market.sqlite3'),True,cfg)
    with TestClient(app,base_url=ORIGIN) as client:
        remote=login(client,'owner')
        assert 'Secure' in remote.headers['set-cookie']
        token=client.cookies.get(cfg.cookie)
        assert client.get('/api/state').json()['delivery']['live_transport']=='poll'
        assert client.get('/api/live-snapshot').json()['instrument']=='delta:PAXGUSD'
        assert client.get('/api/live-snapshot?timeframe=bad').status_code==400
        assert client.get(local+'/api/state',headers={'Cookie':cfg.cookie+'='+token}).status_code==401
        response=client.post(local+'/api/access/login',json={'username':'owner','password':PASSWORD},headers={'Origin':ORIGIN})
        assert response.status_code==403 # public origin cannot write through loopback
        response=client.post(local+'/api/access/login',json={'username':'owner','password':PASSWORD},headers={'Origin':local})
        assert response.status_code==200 and 'Secure' not in response.headers['set-cookie']
        assert 'observatory_local_session=' in response.headers['set-cookie']
        local_token=response.cookies.get('observatory_local_session')
        assert client.get('/api/state',headers={'Cookie':'observatory_local_session='+local_token}).status_code==401
        assert client.get(local+'/api/state',headers={'Cookie':'observatory_local_session='+local_token}).status_code==200
        assert client.get('/api/state',headers={'Host':'127.0.0.1:9999'}).status_code==400


@pytest.mark.parametrize('local',['http://localhost:8765','https://127.0.0.1:8765','http://127.0.0.1','http://127.0.0.1:8765/','http://0.0.0.0:8765'])
def test_local_exception_rejects_other_origins(local):
    with pytest.raises(ValueError):AccessSettings('private',ORIGIN,local_origin=local)
