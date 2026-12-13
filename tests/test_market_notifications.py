import asyncio
import json
from gold_observatory import market_notifications as mn
from gold_observatory.telegram_alerts import TelegramAlerts,save_config
from gold_observatory.storage import Store
from gold_observatory.telegram_messages import payload
from test_event_awareness import AT,NOW


def prepare(tmp_path,monkeypatch,rows):
    clock=[NOW/1e6];store=Store(str(tmp_path/'market.db'));path=tmp_path/'private.json';sent=[]
    config={'token':'fake-token','enabled':True,'enabled_since_us':NOW-1e6,
        'owner_chat_ids':['1'],'user_chat_ids':{'owner':['1'],'client':['2'],'optout':['3'],'disabled':['4']},
        'preferences':{'optout':{'news_alerts':False}}}
    save_config(path,config)
    class API:
        def __init__(self,token):assert token=='fake-token'
        def call(self,method,body):
            assert method=='sendMessage';sent.append(body);return {'message_id':len(sent)}
    worker=TelegramAlerts(store,path,API,clock=lambda:clock[0]);worker.accounts=lambda:{u:{'role':'owner' if u=='owner' else 'trader','enabled':u!='disabled'} for u in config['user_chat_ids']}
    monkeypatch.setattr(mn,'notices',lambda now:rows)
    return worker,store,clock,sent


def notice(phase='upcoming',at=AT):
    return {'event_id':'ism','phase':phase,'title':'ISM <Manufacturing>','at_us':at,'source_url':'https://www.ismworld.org/schedule',
        'valid_until_us':at if phase=='upcoming' else at+300e6,'observed_us':at if phase=='published' else None}


def test_private_reminders_are_durable_deduplicated_and_separate_from_trade_filters(tmp_path,monkeypatch):
    rows=[notice()];w,store,clock,sent=prepare(tmp_path,monkeypatch,rows)
    asyncio.run(w.tick());asyncio.run(w.tick())
    assert [r['chat_id'] for r in sent]==['1','2'],'Universal news is sent once, without duplicate owner copies'
    assert all('actual figures' not in r['text'] for r in sent)
    assert '&lt;Manufacturing&gt;' in sent[0]['text']
    restarted=TelegramAlerts(store,w.path,w.api_factory,clock=lambda:clock[0]);restarted.accounts=w.accounts
    asyncio.run(restarted.tick());assert len(sent)==2
    clock[0]=AT/1e6;rows[:]=[notice('scheduled_now')];asyncio.run(restarted.tick())
    assert len(sent)==4 and all('actual figures are not confirmed' in r['text'] for r in sent[2:])
    assert all(r['reply_markup']['inline_keyboard'][0][0]['text']=='Official source ↗' for r in sent)
    store.close()


def test_install_does_not_send_old_published_or_scheduled_now(tmp_path,monkeypatch):
    rows=[notice('published',NOW-30e6),notice('scheduled_now',NOW-30e6)]
    w,store,clock,sent=prepare(tmp_path,monkeypatch,rows)
    asyncio.run(w.tick());assert not sent
    rows[:]=[notice('published',NOW+1e6)];clock[0]+=2;asyncio.run(w.tick());assert len(sent)==2
    store.close()


def test_expiry_rescheduling_and_optout_cancel_queued_news(tmp_path,monkeypatch):
    rows=[notice()];w,store,clock,sent=prepare(tmp_path,monkeypatch,rows);w.collect(w.settings.read())
    rows.clear();asyncio.run(w.tick());assert not sent
    assert dict(store.db.execute('SELECT status,COUNT(*) FROM alert_deliveries GROUP BY status'))=={'cancelled':2}
    row={'news_event_id':'ism','news_phase':'scheduled_now','news_valid_until_us':AT+300e6}
    assert mn.deliverable(row,AT+119e6,[notice('scheduled_now')])
    assert not mn.deliverable(row,AT+121e6,[notice('scheduled_now')])
    assert not mn.deliverable(row,AT+301e6,[notice('scheduled_now')])
    store.close()


def test_news_content_is_scheduled_awareness_not_a_trade_or_actual_release():
    message=payload({'kind':'news','title':'CPI','news_phase':'scheduled_now','scheduled_us':AT,'source_url':'https://www.bls.gov/calendar'})
    assert 'SCHEDULED NOW' in message['text'] and 'actual figures are not confirmed' in message['text']
    assert 'Not a trade signal' in message['text'] and 'IST' in message['text']
