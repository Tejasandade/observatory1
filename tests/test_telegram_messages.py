import asyncio
import json
from types import SimpleNamespace

from gold_observatory.models import iso_us
from gold_observatory.storage import Store
from gold_observatory.telegram_alerts import TelegramAlerts,TelegramError,save_config
from gold_observatory.telegram_messages import payload,plain_message
from gold_observatory.telegram_presentation import TelegramPresentation

STAMP=iso_us('2026-10-30T13:00:06Z')


def event(**changes):
    return {'id':'paper-1','kind':'signal','owner_username':'owner','instrument':'delta:PAXGUSD','timeframe':'5m','side':'short',
        'stage':'paper_active','reason':'Internal quote and risk details that do not belong in every notification','updated_us':STAMP,
        'plan':{'entry_low':3961.22,'entry_high':3963.09,'stop':3968.34,'target':3944.2},
        'geometry':{'entry':3962.3,'scenario_net_rr':2.311385459533669,'additional_cost':1.25,'risk':6.04,'reward':18.1},
        'paper':{'entry':3962.3,'entry_us':STAMP},**changes}


def test_entry_is_scannable_rounded_local_time_and_chart_button():
    body=payload(event());text=plain_message(event())
    assert 'PAPER ENTRY' in body['text'] and '<b>PAXGUSD (Delta) · 5m · SHORT</b>' in body['text']
    for label in ('Paper entry: 3,962.30','Stop loss: 3,968.34','Take profit: 3,944.20','Net R:R (scenario): 2.31 : 1','30 Oct 2026, 06:30:06 PM IST'):
        assert label in text
    assert '2.311385' not in text and 'Internal quote' not in text
    assert '\n\n' in body['text'] and body['parse_mode']=='HTML'
    assert 'https://' not in body['text']
    button=body['reply_markup']['inline_keyboard'][0][0]
    assert button['text']=='Open chart ↗' and 'instrument=delta%3APAXGUSD' in button['url'] and 'timeframe=5m' in button['url']


def test_delayed_closed_result_is_not_presented_as_a_new_entry():
    row=event(stage='delayed_paper_status',original_stage='target_reached',original_updated_us=STAMP,
        paper={'entry':3962.3,'exit':3944.2,'net_r':2.311385459533669})
    text=plain_message(row)
    assert 'DELAYED PAPER STATUS' in text and 'NOT A NEW ENTRY' in text
    assert 'Recorded status: Target reached' in text and 'Paper exit: 3,944.20' in text
    assert 'Result (scenario): +2.31 R' in text and 'Recorded: 30 Oct' in text


def test_user_text_is_escaped_and_missing_values_are_not_printed():
    row=event(kind='setup',label='<b>Client & watch</b>',reason='A <script> must remain text',plan={},geometry={})
    body=payload(row)
    assert '&lt;b&gt;Client &amp; watch&lt;/b&gt;' in body['text']
    assert '<script>' not in body['text'] and '&lt;script&gt;' in body['text']
    text=plain_message(event(plan={'stop':None,'target':None},geometry={},paper={}))
    assert 'None' not in text and 'Stop loss:' not in text and 'Net R:R' not in text


def context(tmp_path,api_factory):
    store=Store(str(tmp_path/'journal.sqlite3'));path=tmp_path/'private.json';now=[STAMP/1e6+1]
    save_config(path,{'token':'fixture-only','enabled':True,'enabled_since_us':STAMP-1,'owner_chat_ids':['1'],'user_chat_ids':{'owner':['1']}})
    worker=TelegramAlerts(store,path,api_factory,lambda:now[0]);return store,worker,now


def test_both_subscribed_markets_and_different_frames_without_chart_context(tmp_path):
    sent=[]
    class API:
        def __init__(self,token):pass
        def call(self,method,body):assert method=='sendMessage';sent.append(body);return {'message_id':len(sent)}
    store,worker,now=context(tmp_path,API)
    store.save_autonomous(event())
    store.save_autonomous(event(id='btc-1h',instrument='delta:BTCUSD',timeframe='1h'))
    asyncio.run(worker.tick())
    assert len(sent)==2
    assert any('PAXGUSD' in x['text'] and '5m' in x['text'] for x in sent)
    assert any('BTCUSD' in x['text'] and '1h' in x['text'] for x in sent)
    store.close()


def test_live_presentation_edits_existing_message_once_without_sending(tmp_path):
    calls=[]
    class API:
        def __init__(self,token):pass
        def call(self,method,body):calls.append((method,body));return {'message_id':body['message_id']}
    store,worker,now=context(tmp_path,API);c=worker.settings.read();row=event()
    with store.db:
        worker.enqueue(row,c)
        store.db.execute("UPDATE alert_deliveries SET status='delivered',message_id=42")
    editor=TelegramPresentation(worker)
    assert editor.tick(c)['status']=='formatted' and editor.tick(c)['status']=='idle'
    assert len(calls)==1 and calls[0][0]=='editMessageText' and calls[0][1]['message_id']==42
    assert calls[0][1]['parse_mode']=='HTML'
    store.close()


def test_disconnected_recipient_is_never_edited_and_uncertain_edits_retry_safely(tmp_path):
    calls=[]
    class API:
        def __init__(self,token):pass
        def call(self,method,body):
            calls.append(method)
            if len(calls)==1:raise TelegramError('Response uncertain',uncertain=True)
            return {'message_id':body['message_id']}
    store,worker,now=context(tmp_path,API);c=worker.settings.read()
    with store.db:
        worker.enqueue(event(),c);store.db.execute("UPDATE alert_deliveries SET status='delivered',message_id=42")
    editor=TelegramPresentation(worker)
    assert editor.tick(c)['status']=='retry';assert editor.tick(c)['status']=='idle'
    now[0]+=11;assert editor.tick(c)['status']=='formatted'
    assert calls==['editMessageText','editMessageText']
    with store.db:
        worker.enqueue(event(id='disconnected'),c);store.db.execute("UPDATE alert_deliveries SET status='delivered',message_id=43 WHERE alert_id='disconnected'")
    c['owner_chat_ids']=[];c['user_chat_ids']={}
    assert editor.tick(c)['status']=='cancelled' and len(calls)==2
    store.close()
