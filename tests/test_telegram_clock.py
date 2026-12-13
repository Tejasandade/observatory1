import asyncio
import json
import pytest

from gold_observatory.storage import Store
from gold_observatory.telegram_alerts import TelegramAlerts,save_config,message


class API:
    sent=[]
    def __init__(self,token):pass
    def call(self,method,body):
        assert method=='sendMessage';self.sent.append(body);return {'message_id':len(self.sent)}


def prepare(tmp_path):
    API.sent=[];store=Store(str(tmp_path/'journal.sqlite3'));path=tmp_path/'private.json'
    save_config(path,{'token':'fixture-only','enabled':True,'enabled_since_us':1,'owner_chat_ids':['1'],
        'user_chat_ids':{'owner':['1'],'client':['2']}})
    return store,path


def paper(identifier='position',stage='paper_active',stamp=1_002_100_000):
    return {'id':identifier,'instrument':'delta:PAXGUSD','timeframe':'5m','stage':stage,
        'updated_us':stamp,'reason':'Observed simulated entry' if stage=='paper_active' else 'Observed simulated exit',
        'side':'long','plan':{'entry_low':99,'entry_high':101,'stop':95,'target':110},
        'geometry':{'entry':100,'risk':5,'reward':10,'additional_cost':1.25,'scenario_net_rr':1.5,
                    'quote_event_us':stamp-1,'quote_received_us':stamp},
        'paper':{'entry':100,'entry_us':stamp-1,'risk':5,**({'exit':110,'net_r':1.4} if stage=='target_reached' else {})}}


def test_default_clock_matches_checked_application_utc_not_host(tmp_path,monkeypatch):
    store,path=prepare(tmp_path)
    # Reproduces the live host being 2.111s behind decision UTC.
    monkeypatch.setattr('gold_observatory.telegram_alerts.time.time',lambda:1000.)
    monkeypatch.setattr('gold_observatory.telegram_alerts.now_us',lambda:1_002_111_000)
    worker=TelegramAlerts(store,path,API);store.save_autonomous(paper())
    asyncio.run(worker.tick())
    assert worker.clock()==1002.111
    assert len(API.sent)==3 and any(x['chat_id']=='2' for x in API.sent)
    assert all('PAPER ENTRY' in x['text'] and x['parse_mode']=='HTML' for x in API.sent)
    store.close()


def test_future_rows_defer_without_advancing_or_losing_later_delivery(tmp_path):
    store,path=prepare(tmp_path);now=[1000.]
    worker=TelegramAlerts(store,path,API,lambda:now[0]);store.save_autonomous(paper(stamp=1_001_000_000))
    asyncio.run(worker.tick())
    assert not API.sent
    assert store.db.execute("SELECT value FROM telegram_cursors WHERE name='autonomous_updates'").fetchone()[0]==0
    now[0]=1001.1;asyncio.run(worker.tick());asyncio.run(worker.tick())
    assert len(API.sent)==3
    assert store.db.execute("SELECT value FROM telegram_cursors WHERE name='autonomous_updates'").fetchone()[0]>0
    store.close()


def test_queue_only_bridge_keeps_sole_sender_and_inflight_state(tmp_path):
    store,path=prepare(tmp_path);sender=TelegramAlerts(store,path,API,lambda:1000.)
    with store.db:store.db.execute("INSERT INTO alert_deliveries(alert_id,chat_id,status,updated) VALUES('inflight','1','sending',1)")
    collector=TelegramAlerts(store,path,API,lambda:1002.111,collector_only=True,cursor_prefix='bridge:')
    assert store.db.execute("SELECT status FROM alert_deliveries WHERE alert_id='inflight'").fetchone()[0]=='sending'
    store.save_autonomous(paper());asyncio.run(collector.tick());assert not API.sent
    assert store.db.execute("SELECT COUNT(*) FROM alert_deliveries WHERE status='queued'").fetchone()[0]==3
    asyncio.run(sender.tick());asyncio.run(sender.tick());assert len(API.sent)==3
    store.close()


def test_recovery_uses_latest_status_and_is_explicitly_delayed_and_deduplicated(tmp_path):
    store,path=prepare(tmp_path);worker=TelegramAlerts(store,path,API,lambda:1300.,collector_only=True,cursor_prefix='bridge:')
    store.save_autonomous(paper(stamp=1_000_000_000));store.save_autonomous(paper(stage='target_reached',stamp=1_001_000_000))
    config=worker.settings.read();ids=worker.recover_paper_status(config,1)
    worker.recover_paper_status(config,1)
    rows=[json.loads(r[0]) for r in store.db.execute('SELECT body FROM telegram_outbox')]
    assert len(rows)==len(ids)==2 # owner + client, only each position's latest state
    assert all(r['stage']=='delayed_paper_status' and r['original_stage']=='target_reached' for r in rows)
    assert all('DELAYED DELIVERY' in message(r) and 'NOT A NEW ENTRY' in message(r) for r in rows)
    assert store.db.execute('SELECT COUNT(*) FROM alert_deliveries').fetchone()[0]==3
    assert worker.recover_paper_status(config,1_002_000_000)==[]
    store.close()


def test_bridge_uses_recent_app_calibration_and_pauses_when_it_expires(tmp_path):
    from scripts.telegram_clock_bridge import checked_time
    store,path=prepare(tmp_path)
    store.save_clock({'id':'calibration','offset_s':2.111,'host_us':1_000_000_000,'uncertainty_s':.1,'samples':[{},{}]})
    assert checked_time(store.db,1010.)==1012.111
    with pytest.raises(ValueError,match='expired'):checked_time(store.db,2801.)
    store.close()
