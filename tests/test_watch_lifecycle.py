from copy import deepcopy
import asyncio
from types import SimpleNamespace

import pytest

from gold_observatory.watch_lifecycle import WatchLifecycle,ObservedAutonomous
from gold_observatory.workspace_store import WorkspaceStore
from gold_observatory.developing_alerts import rows,phase
from test_signal_review import NOW,source,service


def watch():
    return source()|{'id':'watch','created_us':NOW-10_000_000,'updated_us':NOW-10_000_000,
                     'stage':'setup_developing','confirmed_us':None,'paper':None,'phase':'awaiting_retest'}


def q(price=103.):
    return {'bid':price,'ask':price+.1,'event_us':NOW-100_000,'received_us':NOW-50_000,'input_event_id':'target-quote'}


def test_objective_before_entry_is_persistent_once_and_never_a_win(tmp_path):
    path=tmp_path/'workspace.sqlite3';ws=WorkspaceStore(str(path));tracker=WatchLifecycle(ws);s=watch();before=deepcopy(s);notices=[]
    tracker.notify=lambda item,now:notices.append(item)
    r=tracker.observe(s,q(),NOW)
    assert s==before and r['trade_outcome'] is None and r['paper_entry'] is False
    assert r['quote_event_id']=='target-quote' and len(notices)==1
    assert tracker.observe(s,q(110),NOW+1) is None
    ws.close();restored=WorkspaceStore(str(path));again=WatchLifecycle(restored)
    assert again.get(s,NOW)==r and again.get(s,NOW-1) is None
    assert again.current(s,NOW)['watch_observation']==r
    restored.close()


@pytest.mark.parametrize('alter', [lambda s,quote:s.update(paper={'entry':100}),
    lambda s,quote:s.update(stage='expired'),lambda s,quote:quote.update(event_us=NOW+1),
    lambda s,quote:quote.update(received_us=NOW-6_000_000),lambda s,quote:quote.update(bid=102.9),
    lambda s,quote:quote.update(bid=float('nan')),lambda s,quote:quote.update(bid=104,ask=103)])
def test_old_future_unreached_or_paper_quotes_cannot_end_a_watch(alter):
    ws=WorkspaceStore(':memory:');tracker=WatchLifecycle(ws);s=watch();quote=q();alter(s,quote)
    assert tracker.observe(s,quote,NOW) is None
    ws.close()


def test_short_objective_uses_ask_and_notification_failure_does_not_lose_observation():
    ws=WorkspaceStore(':memory:');tracker=WatchLifecycle(ws);s=watch();s.update(side='short',plan={'target':98,'stop':104})
    assert tracker.observe(s,q(97.95),NOW) is None
    tracker.notify=lambda *_:(_ for _ in ()).throw(OSError('fake queue error'))
    assert tracker.observe(s,q(97.8),NOW) and tracker.last_error
    assert phase(tracker.current(s,NOW))=='ended'
    ws.close()


def test_retired_watch_cannot_reserve_or_become_a_client_entry_later(tmp_path):
    svc,_=service(tmp_path);s=source();s.update(created_us=NOW-10_000_000,paper=None)
    svc.watch_lifecycle.observe(s,q(),NOW-1)
    reservations=[];svc.policy.admit=lambda *a,**k:reservations.append(1)
    result=svc.admit('alice',s,NOW)
    assert not reservations and not result['paper_entry_eligible']
    assert result['state']=='watch_objective_observed'
    assert result['readiness']['step']=='objective_before_entry'
    assert result['readiness']['verdict']=='WATCH ENDED'
    assert result['readiness']['watch_observation']['trade_outcome'] is None
    svc.policy.workspace.close()


def test_objective_end_notice_only_reaches_subscribers_who_received_watch(tmp_path,monkeypatch):
    from test_developing_alerts import prepare,setup
    w,store,clock,current,sent=prepare(tmp_path,monkeypatch);s=setup();current[s['id']]=s
    store.save_autonomous(s);asyncio.run(w.tick());assert len(sent)==2
    workspace=WorkspaceStore(':memory:');tracker=WatchLifecycle(workspace)
    w.watch_signal_current=lambda identifier:tracker.current(current.get(identifier),int(clock[0]*1e6))
    def notify(item,now):
        for row in rows(w,{**item,'updated_us':now},w.settings.read()):w.enqueue(row,w.settings.read())
    tracker.notify=notify;clock[0]+=1
    quote=q(110);quote.update(event_us=NOW+900_000,received_us=NOW+950_000)
    tracker.observe(s,quote,NOW+1_000_000);asyncio.run(w.tick())
    assert len(sent)==4 and 'WATCH ENDED' in sent[-1]['text'] and 'no trade or profit was recorded' in sent[-1]['text']
    tracker.observe(s,quote,NOW+1_000_001);asyncio.run(w.tick());assert len(sent)==4
    workspace.close();store.close()


def test_adapter_delegates_original_quote_and_isolates_observer_failure():
    from test_chart_workbench import quote
    called=[];s=watch();before=deepcopy(s)
    producer=SimpleNamespace(items={s['id']:s},clock=lambda:NOW,
        on_quote=lambda *args:called.append(args),profile=lambda _: {'original':True})
    ws=WorkspaceStore(':memory:');tracker=WatchLifecycle(ws);adapter=ObservedAutonomous(producer,tracker)
    event=quote(NOW,103);adapter.on_quote(event,None)
    assert len(called)==1 and s==before and adapter.profile('BTC')['original']
    assert tracker.get(s,NOW)
    tracker.observe=lambda *_:(_ for _ in ()).throw(OSError('fake storage failure'))
    adapter.on_quote(event,None)
    assert len(called)==2 and tracker.last_error and s==before
    ws.close()
