import asyncio
import hashlib
import json
from urllib.parse import urlparse,parse_qs

import pytest
from fastapi.testclient import TestClient

from gold_observatory.telegram_settings import TelegramSettings
from gold_observatory.telegram_alerts import TelegramAlerts,save_config,message
from gold_observatory.storage import Store
from gold_observatory.models import canonical


TOKEN='123456:'+('x'*36)


class API:
    updates=[]
    webhook=''
    sent=[]
    def __init__(self,token):self.token=token
    def call(self,method,body=None):
        if method=='getMe':return {'is_bot':True,'username':'fixture_bot'}
        if method=='getWebhookInfo':return {'url':self.webhook}
        if method=='getUpdates':return [x for x in self.updates if x['update_id']>=(body or {}).get('offset',0)]
        self.sent.append(body);return {'message_id':len(self.sent)}


@pytest.fixture(autouse=True)
def reset_api():
    API.updates=[];API.webhook='';API.sent=[]


def start(code,chat=10,kind='private',index=1):
    return {'update_id':index,'message':{'chat':{'id':chat,'type':kind},'text':'/start '+code}}


def code(manager,user='client',role='trader'):
    return parse_qs(urlparse(manager.pair(user,role)['url']).query)['start'][0]


def test_private_single_use_pairing_expiry_identity_and_rotation(tmp_path):
    now=[1000];manager=TelegramSettings(tmp_path/'private.json',API,lambda:now[0]);manager.configure(TOKEN)
    owner=code(manager,'owner','owner');client=code(manager)
    stored=manager.read();assert owner not in json.dumps(stored) and client not in json.dumps(stored)
    accounts={'owner':{'role':'owner','enabled':True},'client':{'role':'trader','enabled':True}}
    API.updates=[start(owner,10,'group'),start(client,20,index=2),start(owner,10,index=3)]
    assert manager.poll_pairings(accounts)==['client','owner']
    assert manager.read()['owner_chat_ids']==['10']
    assert manager.read()['user_chat_ids']=={'owner':['10'],'client':['20']}
    API.updates=[start(client,30,index=4)];assert manager.poll_pairings(accounts)==[]
    assert manager.read()['user_chat_ids']['client']==['20']
    stale=code(manager,'disabled');now[0]+=901
    API.updates=[start(stale,40,index=5)];assert manager.poll_pairings(accounts)==[]
    other=code(manager,'other');API.updates=[start(other,20,index=6)]
    assert manager.poll_pairings({'other':{'enabled':True,'role':'trader'}})==[] # one chat cannot cross accounts
    assert TOKEN not in json.dumps(manager.status('client'))
    manager.configure(TOKEN);assert manager.status('client')['paired']
    manager.configure('222:'+('z'*36));assert not manager.status('client')['paired']


def test_webhook_and_disabled_account_are_not_taken_over(tmp_path):
    manager=TelegramSettings(tmp_path/'private.json',API);API.webhook='https://existing.example/hook'
    with pytest.raises(ValueError,match='webhook'):manager.configure(TOKEN)
    assert not manager.path.exists()
    API.webhook='';manager.configure(TOKEN);secret=code(manager)
    API.updates=[start(secret)];assert manager.poll_pairings({'client':{'enabled':False,'role':'trader'}})==[]
    assert not manager.status('client')['paired']


def signal(identifier,stage='candidate',stamp=1000_000_001,qualified=True):
    value={'id':identifier,'stage':stage,'reason':'fixture qualified quote','instrument':'delta:PAXGUSD','timeframe':'5m','updated_us':stamp,
        'side':'long','confirmed_us':stamp-2,'plan':{'entry_low':99,'entry_high':102,'stop':95,'target':110}}
    if qualified:value['geometry']={'entry':100,'risk':5,'reward':10,'scenario_net_rr':1.8,'additional_cost':.1,'quote_event_us':stamp-1}
    if stage!='candidate':value['paper']={'entry':100,'risk':5}
    return value


def test_live_signal_gates_cursor_restart_and_owner_client_isolation(tmp_path):
    store=Store(str(tmp_path/'db.sqlite3'));store.db.execute('CREATE TABLE IF NOT EXISTS autonomous_updates(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT,body TEXT)')
    # Store already defines a wider autonomous journal. Use its real save method.
    old=signal('old');store.save_autonomous(old)
    path=tmp_path/'private.json';save_config(path,{'token':TOKEN,'enabled':True,'enabled_since_us':1,
        'owner_chat_ids':['1'],'user_chat_ids':{'owner':['1'],'client':['2'],'other':['3']},
        'preferences':{'other':{'entry_signals':False,'trade_updates':False}}})
    worker=TelegramAlerts(store,path,API,lambda:1001)
    worker.accounts=lambda:{u:{'enabled':True,'role':'owner' if u=='owner' else 'trader'} for u in ('owner','client','other')}
    store.save_autonomous(signal('unqualified',qualified=False));store.save_autonomous(signal('good'));store.save_autonomous(signal('good',stamp=1000_000_002))
    store.save_autonomous(signal('paper','paper_active'))
    asyncio.run(worker.tick());asyncio.run(worker.tick())
    assert len(API.sent)==6 # own + client-and-owner for candidate and paper entry
    assert all(x['chat_id']!='3' and 'unqualified' not in x['text'] for x in API.sent)
    assert sum(x['chat_id']=='2' for x in API.sent)==2
    assert all('No live order placed' in x['text'] for x in API.sent)
    restarted=TelegramAlerts(store,path,API,lambda:1001);restarted.accounts=worker.accounts
    asyncio.run(restarted.tick());assert len(API.sent)==6
    worker.accounts=lambda:{'owner':{'enabled':False,'role':'owner'},'client':{'enabled':True,'role':'trader'}}
    assert worker.owner_targets(worker.settings.read())==[]
    store.close()


def test_self_service_auth_csrf_secret_redaction_and_delivery_scope(tmp_path,monkeypatch):
    import gold_observatory.access as access_module
    from gold_observatory.access import AccessSettings,AccessStore
    from gold_observatory.app import create_app
    monkeypatch.setattr(access_module,'PASSWORD_PARAMETERS',(1<<12,8,1))
    monkeypatch.setenv('GOLD_TELEGRAM_CONFIG',str(tmp_path/'private.json'))
    settings=AccessSettings('private','https://desk.example.com',str(tmp_path/'access.db'))
    access=AccessStore(settings.database)
    for user,role in [('owner','owner'),('client','trader'),('viewer','viewer')]:access.grant(user,'private fixture passphrase',role)
    access.close();app=create_app(str(tmp_path/'market.sqlite3'),True,settings);headers={'Origin':settings.origin}
    with TestClient(app,base_url=settings.origin) as client:
        assert client.get('/notifications').status_code in (401,303)
        def login(user):assert client.post('/api/access/login',json={'username':user,'password':'private fixture passphrase'},headers=headers).status_code==200
        login('owner');worker=app.state.runtime.telegram;worker.settings.api_factory=API;worker.api_factory=API
        assert client.get('/notifications').status_code==200
        assert client.post('/api/telegram/admin/configure',json={'token':TOKEN},headers=headers).status_code==200
        assert TOKEN not in client.get('/api/telegram/me').text
        assert TOKEN not in client.post('/api/telegram/admin/configure',json={'token':TOKEN+'<bad>'},headers=headers).text
        login('client')
        assert client.get('/api/telegram/admin').status_code==403
        assert client.post('/api/telegram/admin/configure',json={'token':TOKEN},headers=headers).status_code==403
        assert client.post('/api/telegram/pair',json={},headers={'Origin':'https://evil.example'}).status_code==403
        paired=client.post('/api/telegram/pair',json={'username':'owner'},headers=headers)
        # Body identity is ignored: the signed-in client is always paired.
        secret=parse_qs(urlparse(paired.json()['url']).query)['start'][0]
        assert 'client' in worker.settings.read()['pairings'] and 'owner' not in worker.settings.read()['pairings']
        API.updates=[start(secret,20)];worker.settings.poll_pairings(worker.account_map())
        test=client.post('/api/telegram/test',json={},headers=headers).json();assert test['queued']
        assert client.get('/api/telegram/delivery/'+test['id']).status_code==200
        assert client.post('/api/telegram/test',json={},headers=headers).status_code==400
        login('viewer');assert client.get('/api/telegram/delivery/'+test['id']).status_code==404
        prefs={'price_alerts':True,'setup_updates':True,'entry_signals':False,'trade_updates':True,'instruments':['delta:PAXGUSD'],'timeframes':['5m']}
        assert client.put('/api/telegram/preferences',json=prefs,headers=headers).status_code==200
        assert client.get('/api/telegram/me').json()['preferences']['news_alerts'] is True
        assert client.put('/api/telegram/preferences',json={**prefs,'news_alerts':False},headers=headers).status_code==200
        assert client.put('/api/telegram/preferences',json=prefs,headers=headers).status_code==200
        assert client.get('/api/telegram/me').json()['preferences']['news_alerts'] is False # older clients preserve the opt-out
        assert client.get('/api/telegram/me').json()['preferences']['developing_moves'] is False
        assert client.put('/api/telegram/preferences',json={**prefs,'developing_moves':True},headers=headers).status_code==200
        assert client.put('/api/telegram/preferences',json=prefs,headers=headers).status_code==200
        assert client.get('/api/telegram/me').json()['preferences']['developing_moves'] is True # older clients preserve the optional watch choice
        assert client.post('/api/telegram/pair',json={},headers=headers).status_code==200
        assert client.put('/api/telegram/preferences',json={**prefs,'timeframes':['unsupported']},headers=headers).status_code==422


def test_pending_delivery_revoked_by_unlink_bot_rotation_and_expiry(tmp_path):
    store=Store(str(tmp_path/'db.sqlite3'));path=tmp_path/'private.json';now=[1001]
    config={'token':TOKEN,'enabled':True,'enabled_since_us':1,'owner_chat_ids':['1'],'user_chat_ids':{'owner':['1'],'client':['2']}}
    save_config(path,config);worker=TelegramAlerts(store,path,API,lambda:now[0])
    first=worker.connection_test('client');worker.settings.unlink('client');asyncio.run(worker.tick())
    assert all(x['chat_id']!='2' for x in API.sent) # owner audit copy may remain
    save_config(path,config);worker.connection_test('owner');worker.settings.configure('222:'+('z'*36));asyncio.run(worker.tick())
    assert all(x['status']=='cancelled' for x in worker.deliveries([first['id']]).get(first['id'],[]) if x['status']!='delivered')
    save_config(path,config);rows=worker.signal_rows(signal('expires'),config)
    with store.db:
        for row in rows:worker.enqueue(row,config)
    before=len(API.sent);now[0]+=200;asyncio.run(worker.tick());assert len(API.sent)==before
    statuses=[x['status'] for r in rows for x in worker.deliveries([r['id']])[r['id']]]
    assert statuses and set(statuses)=={'cancelled'}
    store.close()
