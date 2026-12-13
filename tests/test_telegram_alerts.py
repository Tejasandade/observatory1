import asyncio
import json

from gold_observatory.storage import Store
from gold_observatory.chart_alerts import ChartAlerts
from gold_observatory.telegram_alerts import TelegramAlerts,TelegramError,save_config
from test_core import BASE
from test_chart_workbench import quote


def test_slow_pairing_request_cannot_hold_up_delivery_ticks(tmp_path):
    import threading
    store,_,path=prepare(tmp_path);worker=TelegramAlerts(store,path,api_factory=lambda *_:None);gate=threading.Event();ticks=[]
    worker.settings.poll_pairings=lambda *_:gate.wait(3)
    async def trial():
        twice=asyncio.Event()
        async def tick():
            ticks.append(1)
            if len(ticks)>=2:twice.set()
        worker.tick=tick
        task=asyncio.create_task(worker.run())
        try:
            await asyncio.wait_for(twice.wait(),1.5)
            assert not gate.is_set() and len(ticks)>=2
        finally:
            gate.set();task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    try:asyncio.run(trial())
    finally:worker.store.close()


def prepare(tmp_path,owners=('1',),users=None):
    store=Store(str(tmp_path/'db.sqlite3'));alerts=ChartAlerts(store)
    path=tmp_path/'private.json'
    save_config(path,dict(token='test-token',enabled=True,owner_chat_ids=list(owners),user_chat_ids=users or {},enabled_since_us=BASE))
    return store,alerts,path


def fire(alerts,owner='owner',label='Cross'):
    stamp=BASE+len(alerts.rows())*3_000_000
    row=alerts.create(dict(instrument='delta:BTCUSD',label=label,price=100,basis='bid',direction='up',owner_username=owner),stamp)
    alerts.observe(quote(stamp,99),stamp);alerts.observe(quote(stamp+1_000_000,101),stamp+1_000_000)
    return row


def test_durable_delivery_and_account_routing(tmp_path):
    store,alerts,path=prepare(tmp_path,users={'client':['2'],'other':['3']});sent=[]
    class API:
        def __init__(self,token):assert token=='test-token'
        def call(self,method,body):sent.append(body);return {'message_id':len(sent)}
    owner=fire(alerts);client=fire(alerts,'client');worker=TelegramAlerts(store,path,API)
    asyncio.run(worker.tick());asyncio.run(worker.tick())
    assert len(sent)==3
    assert [r['chat_id'] for r in sent if owner['id'] in r['text']]==['1']
    assert [r['chat_id'] for r in sent if client['id'] in r['text']]==['1','2']
    assert all(r['disable_notification'] is False for r in sent)
    assert all('test-token' not in r['text'] for r in sent)
    assert worker.deliveries([owner['id']])[owner['id']][0]['status']=='delivered'
    restarted=TelegramAlerts(store,path,API);asyncio.run(restarted.tick());assert len(sent)==3
    assert 'token' not in json.dumps(worker.status())
    store.close()


def test_rate_limit_retry_and_uncertain_no_duplicate(tmp_path):
    store,alerts,path=prepare(tmp_path);row=fire(alerts);now=[1000];calls=[]
    class API:
        def __init__(self,token):pass
        def call(self,method,body):
            calls.append(1)
            if len(calls)==1:raise TelegramError('Telegram rate limited',retry_after=30)
            raise TelegramError('Telegram network response uncertain',uncertain=True)
    worker=TelegramAlerts(store,path,API,clock=lambda:now[0]);asyncio.run(worker.tick())
    assert worker.deliveries([row['id']])[row['id']][0]['status']=='retry'
    asyncio.run(worker.tick());assert len(calls)==1
    now[0]+=31;asyncio.run(worker.tick());assert len(calls)==2
    assert worker.deliveries([row['id']])[row['id']][0]['status']=='uncertain'
    now[0]+=60;asyncio.run(worker.tick());assert len(calls)==2
    with store.db:store.db.execute("UPDATE alert_deliveries SET status='sending'")
    restarted=TelegramAlerts(store,path,API,clock=lambda:now[0]);asyncio.run(restarted.tick());assert len(calls)==2
    store.close()


def test_pairing_pending_and_old_triggers_not_replayed(tmp_path):
    store,alerts,path=prepare(tmp_path);fire(alerts)
    config=json.loads(path.read_text());config['enabled_since_us']=BASE+2_000_000;save_config(path,config)
    class API:
        def __init__(self,token):raise AssertionError('Old trigger sent')
    worker=TelegramAlerts(store,path,API);asyncio.run(worker.tick())
    assert not worker.deliveries([r['id'] for r in alerts.rows()])
    config['enabled']=False;save_config(path,config);assert not worker.status()['connected']
    store.close()


def test_setup_notification_delivery_keeps_owner_out_of_client_chat(tmp_path):
    from gold_observatory.setup_alerts import SetupAlerts
    from gold_observatory.models import canonical
    store,_,path=prepare(tmp_path,users={'client':['2'],'other':['3']});SetupAlerts(store);sent=[]
    class API:
        def __init__(self,token):assert token=='test-token'
        def call(self,method,body):sent.append(body);return {'message_id':len(sent)}
    for who in ('owner','client'):
        row={'id':'setup-'+who,'kind':'setup','owner_username':who,'instrument':'delta:PAXGUSD','timeframe':'4h',
             'label':who+' watch','stage':'entry_candidate','reason':'Risk checks qualify','updated_us':BASE+1}
        with store.db:store.db.execute('INSERT INTO setup_notifications VALUES(?,?,?,?)',(row['id'],who,row['updated_us'],canonical(row)))
    worker=TelegramAlerts(store,path,API);asyncio.run(worker.tick());asyncio.run(worker.tick())
    assert [r['chat_id'] for r in sent if 'owner watch' in r['text']]==['1']
    assert [r['chat_id'] for r in sent if 'client watch' in r['text']]==['1','2']
    assert all('timeframe=4h' in r['reply_markup']['inline_keyboard'][0][0]['url'] and 'instrument=delta%3APAXGUSD' in r['reply_markup']['inline_keyboard'][0][0]['url'] for r in sent)
    assert len(sent)==3
    store.close()
