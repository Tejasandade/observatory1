import asyncio
import copy
import math
import time

from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.forecast import (ForecastEngine, ForecastJournal, forecast, projection,
                                       scores, states, summarize, walk_forward)
from gold_observatory.models import digest
from gold_observatory.research import export_dataset, verify_export
from gold_observatory.storage import Store
from gold_observatory.forecast_benchmark import compare, TimesFM25
from test_core import BASE


def bars(n=430):
    rows = []
    close = 4000.
    for i in range(n):
        opening = close + .2 * math.sin(i * .8)
        close = opening + math.sin(i * .7) * 2 + math.cos(i * .19)
        start = BASE + i * 60_000_000
        row = {'timeframe': '1m', 'start_us': start, 'end_us': start + 60_000_000,
               'open': opening, 'close': close, 'high': max(opening, close) + .8,
               'low': min(opening, close) - .7, 'volume': 10., 'volume_unit': 'contracts',
               'complete': True, 'price_basis': 'venue_trades', 'received_us': start + 70_000_000}
        rows.append({**row, 'event_id': digest(row)})
    return rows


def issue(rows):
    return forecast(rows, 'delta:PAXGUSD', '1m', rows[-1]['end_us'] + 12_000_000, .1)


def test_forecasts_are_coherent_and_do_not_call_opened_bar_next_candle():
    rows = bars()
    run = issue(rows)
    assert run['status'] == 'experimental' and run['first_unopened_step'] == 2
    assert not run['execution_eligible']
    assert run['points'][0]['start_us'] < run['issued_us']
    for p in run['points']:
        assert p['low'] <= min(p['open'], p['close']) <= max(p['open'], p['close']) <= p['high']
        assert p['lower'] <= p['upper']
        assert abs(sum(p['probabilities'].values()) - 1) < 1e-10
        assert abs(sum(p['candle_probabilities'].values()) - 1) < 1e-10
    assert run['input_last_received_us'] <= run['issued_us']
    assert all(t < run['origin_end_us'] for t in run['selected_origins_us'])


def test_future_data_and_unavailable_revisions_cannot_change_issued_forecast():
    rows = bars(440)
    now = rows[420]['end_us'] + 12_000_000
    original = forecast(rows[:421], 'delta:PAXGUSD', '1m', now, .1)
    other = copy.deepcopy(rows)
    for row in other[421:]:
        for field in ('open', 'high', 'low', 'close'):
            row[field] *= 2
    assert forecast(other, 'delta:PAXGUSD', '1m', now, .1) == original
    revision = {**rows[410], 'received_us': now + 1, 'close': rows[410]['high']}
    assert forecast(rows[:421] + [revision], 'delta:PAXGUSD', '1m', now, .1) == original
    # A walk-forward origin cannot use the later feature states/outcomes either.
    assert projection(rows, states(rows), 420, .1) == projection(other, states(other), 420, .1)


def test_gaps_and_small_samples_abstain_and_old_or_wrong_market_is_blocked():
    rows = bars()
    assert issue(rows[-60:])['status'] == 'warming_up'
    assert issue(rows[:-8] + rows[-3:])['status'] == 'warming_up'
    assert forecast(rows, 'delta:PAXGUSD', '1m', rows[-1]['end_us'] + 61_000_000, .1)['status'] == 'stale'
    assert forecast(rows, 'delta:PAXGUSD', '1m', rows[-1]['end_us'] + 12_000_000, 0)['status'] == 'blocked'
    assert forecast(rows, 'tiingo:XAUUSD', '1m', rows[-1]['end_us'], .1)['status'] == 'unsupported'


def test_frozen_journal_and_realized_scores_survive_revisions_and_restart(tmp_path):
    store = Store(str(tmp_path / 'forecast.sqlite3'))
    journal = ForecastJournal(store)
    run = issue(bars())
    assert journal.save(run) == run
    modified = copy.deepcopy(run)
    modified['points'][1]['close'] += 50
    assert journal.save(modified) == run
    future = bars(436)[430:]
    out = scores(run, future)
    assert out['status'] == 'resolved' and [x['step'] for x in out['scores']] == [2, 3, 6]
    assert scores(run, future[:-1])['status'] == 'unknown_gap'
    journal.resolve(run, out, future[-1]['received_us'])
    journal.resolve(run, {'status': 'unknown_gap', 'scores': []}, future[-1]['received_us'] + 1)
    assert journal.history('delta:PAXGUSD', '1m')[0]['outcome']['status'] == 'resolved'
    store.close()
    store = Store(str(tmp_path / 'forecast.sqlite3'))
    assert ForecastJournal(store).get(run['id']) == run
    assert not ForecastJournal(store).pending('delta:PAXGUSD', '1m')
    store.close()


def test_each_target_scores_before_full_path_finishes_and_stays_immutable():
    store=Store(':memory:');now=[bars()[-1]['end_us']+12_000_000]
    worker=ForecastEngine(store,clock=lambda:now[0])
    asyncio.run(worker.update('delta:PAXGUSD','1m',bars(),.1))
    run=worker.snapshot('delta:PAXGUSD','1m')
    now[0]=bars(433)[-1]['end_us']+40_000_000
    asyncio.run(worker.update('delta:PAXGUSD','1m',bars(433),.1))
    saved=store.db.execute('SELECT step,body FROM forecast_targets WHERE run_id=? ORDER BY step',(run['id'],)).fetchall()
    assert [r[0] for r in saved]==[2,3]
    assert store.db.execute('SELECT 1 FROM forecast_outcomes WHERE id=?',(run['id'],)).fetchone() is None
    quality=worker.forward_quality('delta:PAXGUSD','1m')
    assert quality['by_model'][run['model_version']]['2']['scored_targets']==1
    changed=bars(433);changed[-2]['close']+=.1
    asyncio.run(worker.update('delta:PAXGUSD','1m',changed,.1))
    assert [tuple(r) for r in store.db.execute('SELECT step,body FROM forecast_targets WHERE run_id=? ORDER BY step',(run['id'],))]==[tuple(r) for r in saved]
    store.close()


def test_research_direction_scores_use_the_declared_neutral_band():
    run=issue(bars());point=run['points'][1];point['direction_deadband']=10
    future=bars(436)[430:];future[1].update(close=run['reference_close']+1,high=run['reference_close']+2,low=run['reference_close']-2)
    result=scores({**run,'points':[point]},future)
    assert result['scores'][0]['actual']=='flat'


def test_worker_retries_when_product_metadata_arrives_and_scores_as_reconstruction():
    store = Store(':memory:')
    now = [bars()[-1]['end_us'] + 12_000_000]
    worker = ForecastEngine(store, clock=lambda: now[0])
    asyncio.run(worker.update('delta:PAXGUSD', '1m', bars(), 0))
    assert worker.snapshot('delta:PAXGUSD', '1m')['status'] == 'blocked'
    asyncio.run(worker.update('delta:PAXGUSD', '1m', bars(), .1))
    run = worker.snapshot('delta:PAXGUSD', '1m')
    assert run['status'] == 'experimental'
    now[0] = bars(438)[-1]['received_us']
    worker = ForecastEngine(store, clock=lambda: now[0])
    asyncio.run(worker.update('delta:PAXGUSD', '1m', bars(438), .1))
    outcome = worker.journal.history('delta:PAXGUSD', '1m')[1]['outcome']
    assert outcome['status'] == 'resolved' and outcome['observation_mode'] == 'after_restart_reconstruction'
    assert summarize([outcome])['scored_targets'] == 3
    store.close()


def test_fixed_walk_forward_is_finite_and_compares_to_baseline():
    started = time.monotonic()
    diagnostic = walk_forward(bars(), .1)
    assert diagnostic['origins'] > 10 and not diagnostic['promoted']
    m = diagnostic['metrics']
    assert m['scored_targets'] == diagnostic['origins'] * 3
    assert 0 <= m['brier'] <= 2 and 0 <= m['interval_coverage'] <= 1
    assert m['baseline_brier'] >= 0 and len(m['by_step']) == 3
    assert sum(x['count'] for x in m['calibration_bins']) == m['scored_targets']
    assert time.monotonic() - started < 10


def test_forecast_exports_preserve_compressed_records_and_api_has_no_execution(tmp_path):
    path = tmp_path / 'journal.sqlite3'
    with TestClient(create_app(path, offline=True)) as client:
        worker = client.app.state.runtime.forecasts
        run = issue(bars())
        worker.journal.save(run)
        worker.cache[('delta:PAXGUSD', '1m')] = run
        value = client.get('/api/quant').json()
        assert not value['execution']['live_orders_enabled']
        assert not value['execution']['forecast_controls_paper']
        assert len(client.get('/api/forecasts/history').json()['items']) == 1
        assert client.get('/api/forecasts/history?limit=200').status_code == 400
        assert client.get('/api/quant?timeframe=9z').status_code == 400
        assert client.post('/api/quant/execute', json={}).status_code == 404
    manifest = export_dataset(str(path), str(tmp_path / 'export'))
    assert manifest['files']['forecast_runs.jsonl']['rows'] == 1
    verify_export(str(tmp_path / 'export'))


def test_optional_benchmark_uses_only_past_inputs_without_loading_model_weights():
    rows = bars()

    class Candidate:
        calls = []

        def predict(self, closes):
            self.calls.append(closes)
            return [closes[-1]] * 6, [[closes[-1] - 5, closes[-1] + 5]] * 6

    candidate = Candidate()
    report = compare(rows, .1, candidate, origins=3)
    assert report['origins'] == len(candidate.calls) == 3
    assert not report['promoted'] and not report['execution_eligible']
    for closes, origin in zip(candidate.calls, sorted({r['origin_end_us'] for r in report['rows']})):
        assert closes == [b['close'] for b in rows if b['end_us'] <= origin][-512:]
    assert report['metrics']['candidate_error'] == report['metrics']['naive_error']
    import pytest
    with pytest.raises(ValueError, match='immutable'):
        TimesFM25('main', 'unused')
