import asyncio
from copy import deepcopy
import json
from gold_observatory.telegram_alerts import TelegramAlerts,save_config
from gold_observatory.storage import Store
from gold_observatory import market_notifications
from test_signal_review import NOW


def prepare(tmp_path,monkeypatch,enabled=True):
    clock=[NOW/1e6];store=Store(str(tmp_path/'db.sqlite3'));path=tmp_path/'private.json';sent=[]
    cfg={'enabled':True,'token':'fake-token','enabled_since_us':NOW-1,
        'owner_chat_ids':['1'],'user_chat_ids':{'owner':['1'],'client':['2'],'quiet':['3']},
        'preferences':{u:{'developing_moves':enabled,'entry_signals':False} for u in ('owner','client')}}
    save_config(path,cfg)
    class API:
        def __init__(self,token):assert token=='fake-token'
        def call(self,method,body):sent.append(body);return {'message_id':len(sent)}
    w=TelegramAlerts(store,path,API,lambda:clock[0]);current={};w.watch_signal_current=current.get
    monkeypatch.setattr(market_notifications,'notices',lambda now:[])
    return w,store,clock,current,sent


def setup():
    return dict(id='watch1',instrument='delta:BTCUSD',timeframe='15m',side='long',stage='setup_developing',
        phase='awaiting_retest',created_us=NOW,updated_us=NOW,confirmed_us=None,paper=None,geometry=None,
        boundary=100,plan=dict(trigger=101,entry_low=101,entry_high=102,stop=99,target=110),reason='Waiting for held retest')


def test_null_geometry_confirmation_cannot_jam_the_delivery_cursor(tmp_path,monkeypatch):
    w,store,clock,current,sent=prepare(tmp_path,monkeypatch,False)
    s=setup();s.update(stage='candidate',confirmed_us=NOW-1);store.save_autonomous(s)
    asyncio.run(w.tick())
    assert not sent
    cursor=store.db.execute("SELECT value FROM telegram_cursors WHERE name='autonomous_updates'").fetchone()[0]
    assert cursor==w.maximum('autonomous_updates','seq'),'The first confirmation row with null geometry must be consumed, not poison the cursor'
    store.close()


def test_optional_watch_steps_are_private_deduplicated_and_never_entry_alerts(tmp_path,monkeypatch):
    w,store,clock,current,sent=prepare(tmp_path,monkeypatch);s=setup();current[s['id']]=s
    store.save_autonomous(s);asyncio.run(w.tick());assert len(sent)==2
    assert [r['chat_id'] for r in sent]==['1','2'],'Each subscriber gets one shared watch, without duplicate owner copies'
    clock[0]+=1;s['updated_us']+=1e6;store.save_autonomous(s);asyncio.run(w.tick());assert len(sent)==2
    s.update(stage='confirmation_pending',phase='awaiting_followthrough');store.save_autonomous(s);asyncio.run(w.tick());assert len(sent)==4
    clock[0]+=1;s.update(stage='candidate',confirmed_us=NOW+2e6,updated_us=NOW+2e6);store.save_autonomous(s)
    asyncio.run(w.tick());assert len(sent)==6,'Confirmed price without geometry is a watch update only'
    clock[0]+=1;s.update(stage='invalidated',updated_us=NOW+3e6,reason='Structural invalidation crossed');store.save_autonomous(s);current.clear();asyncio.run(w.tick());assert len(sent)==8
    assert all('WATCH ONLY' in r['text'] and 'NOT AN ENTRY' in r['text'] for r in sent)
    assert 'WATCH ENDED' in sent[-1]['text'] and 'Structural invalidation' in sent[-1]['text']
    assert all('#autonomous-assistant' in r['reply_markup']['inline_keyboard'][0][0]['url'] for r in sent)
    assert not w.last_error
    store.close()


def test_pending_watch_is_cancelled_if_its_conditions_change_or_user_opts_out(tmp_path,monkeypatch):
    w,store,clock,current,sent=prepare(tmp_path,monkeypatch);s=setup();current[s['id']]=s;store.save_autonomous(s)
    w.collect(w.settings.read());s['phase']='awaiting_followthrough';asyncio.run(w.tick());assert not sent
    assert all(r[0]=='cancelled' for r in store.db.execute('SELECT status FROM alert_deliveries'))
    s['id']='watch2';s['phase']='awaiting_retest';current[s['id']]=s;store.save_autonomous(s);w.collect(w.settings.read())
    cfg=w.settings.read();cfg['preferences']['owner']['developing_moves']=False;cfg['preferences']['client']['developing_moves']=False;save_config(w.path,cfg)
    asyncio.run(w.tick());assert not sent
    store.close()


def test_economically_infeasible_watch_never_creates_a_new_watch_alert(tmp_path,monkeypatch):
    w,store,clock,current,sent=prepare(tmp_path,monkeypatch);s=setup();current[s['id']]=s
    w.watch_economics=lambda source,now:{'status':'infeasible'}
    store.save_autonomous(s);asyncio.run(w.tick());assert not sent
    assert store.db.execute("SELECT COUNT(*) FROM telegram_outbox WHERE json_extract(body,'$.kind')='signal_watch'").fetchone()[0]==0
    store.close()
