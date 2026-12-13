import json

from gold_observatory.forecast import ForecastJournal
from gold_observatory.storage import Store


def seed(store, count, unresolved=()):
    for n in range(1,count+1):
        store.db.execute('INSERT INTO forecast_runs(id,model_version,instrument,timeframe,origin_end_us,issued_us,body) VALUES(?,?,?,?,?,?,?)',
            (str(n),'test','delta:BTCUSD','5m',n,n,json.dumps({'id':str(n)})))
        if n not in unresolved:
            store.db.execute('INSERT INTO forecast_outcomes(id,scored_us,status,body) VALUES(?,?,?,?)',(str(n),n,'resolved','{}'))
        outcome=dict(model_version='test',step=2,status='resolved',observation_mode='later_recorded_closed_candles',scores=[])
        store.db.execute('INSERT INTO forecast_targets(run_id,step,scored_us,status,body) VALUES(?,?,?,?,?)',(str(n),2,n,'resolved',json.dumps(outcome)))
    store.db.commit()


def test_recent_queries_have_bounded_work_even_when_resolved_history_is_large():
    store=Store(':memory:');journal=ForecastJournal(store);seed(store,12000,unresolved=(11999,))
    operations=[0]
    def progress():operations[0]+=100;return 0
    store.db.set_progress_handler(progress,100)
    assert journal.pending('delta:BTCUSD','5m')==[{'id':'11999'}]
    q=journal.target_summary('delta:BTCUSD','5m')
    store.db.set_progress_handler(None,0)
    assert q['recent_target_records']==400 and q['recent_issue_limit']==400
    assert operations[0]<30000
    assert store.db.execute('SELECT COUNT(*) FROM forecast_runs').fetchone()[0]==12000
    store.close()


def test_incremental_backfill_eventually_recovers_old_pending_issues_without_starving_new_ones():
    store=Store(':memory:');journal=ForecastJournal(store);seed(store,700,unresolved=(2,300,699))
    found=set()
    for _ in range(18):
        page={r['id'] for r in journal.pending('delta:BTCUSD','5m')}
        assert '699' in page
        found.update(page)
    assert found=={'2','300','699'}
    assert journal.pending('delta:PAXGUSD','5m')==[]
    store.close()
