import asyncio
import sqlite3
from types import SimpleNamespace

from gold_observatory.storage import Store
from gold_observatory.responsiveness import LoopWatchdog, RequestTiming


def test_exact_counters_survive_duplicates_deletes_and_reopen(tmp_path):
    from test_core import event
    from gold_observatory.features import MarketEngine
    path=tmp_path/'counts.sqlite3';store=Store(str(path));engine=MarketEngine()
    store.raw('delta','test',1,{'test':True})
    store.ingest(event(1),None,engine);store.ingest(event(1),None,engine)
    store.issue('delta','test','test')
    queries=[];store.db.set_trace_callback(queries.append)
    stats=store.stats()
    assert stats=={'raw_messages':1,'events':1,'features':1,'quality_issues':1}
    assert not any('COUNT(' in q.upper() for q in queries)
    store.db.execute('DELETE FROM quality_issues');store.db.commit()
    assert store.stats()['quality_issues']==0
    store.close()
    store=Store(str(path));assert store.stats()==Store.read_stats(str(path))
    for table,total in store.stats().items():
        assert store.db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]==total
    store.close()


def test_legacy_counter_bootstrap_is_once_and_atomic(tmp_path):
    path=tmp_path/'legacy.sqlite3';store=Store(str(path));store.raw('delta','test',1,{})
    for table in store.stats():
        store.db.execute(f'DROP TRIGGER count_{table}_insert')
        store.db.execute(f'DROP TRIGGER count_{table}_delete')
    store.db.execute('DROP TABLE journal_counters');store.db.commit();store.close()
    store=Store(str(path));assert store.stats()['raw_messages']==1
    store.raw('delta','test',2,{})
    assert Store.read_stats(str(path))['raw_messages']==2
    store.close()


def test_watchdog_reports_bounded_stack_and_recovers():
    time=[0.];perf={};watch=LoopWatchdog(perf,clock=lambda:time[0])
    assert watch.check() is None
    time[0]=3;record=watch.check();assert record['unresponsive_ms']==3000
    assert len(record['stack'])<=14
    assert watch.check() is None
    watch.beat();time[0]=4;assert watch.check() is None


def test_request_timing_never_retains_query_or_body():
    now=[0.];rt=SimpleNamespace(performance={})
    async def app(scope,receive,send):
        now[0]+=1.2
        await send({'type':'http.response.start','status':200,'headers':[]})
        await send({'type':'http.response.body','body':b'private'})
    async def send(message):pass
    scope={'type':'http','method':'GET','path':'/api/state','query_string':b'secret=value',
           'app':SimpleNamespace(state=SimpleNamespace(runtime=rt))}
    middleware=RequestTiming(app,clock=lambda:now[0])
    for _ in range(16):asyncio.run(middleware(scope,None,send))
    records=rt.performance['slow_requests'];assert len(records)==12
    assert records[-1]['elapsed_ms']==1200
    assert 'secret' not in str(records) and 'private' not in str(records)
