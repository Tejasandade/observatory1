import asyncio
import copy
import time

import pytest
from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.features import MarketEngine
from gold_observatory.forecast import ForecastEngine, ForecastJournal
from gold_observatory.live_forecast import VERSION, estimate, prepare
from gold_observatory.models import Candle, Event
from gold_observatory.storage import Store
from test_forecast import bars, issue


def live_for(context, mark=None, fraction=.55):
    start = context['origin_end_us']
    now = start + int(context['duration_us'] * fraction)
    mark = mark if mark is not None else context['reference_close']
    return now, {'instrument': context['instrument'], 'timeframe': context['timeframe'], 'status': 'forming',
                 'forming': {'start_us': start, 'end_us': start + context['duration_us'],
                             'open': context['reference_close'], 'close': mark, 'received_us': now,
                             'rest_received_us': now, 'last_trade_us': now},
                 'last_trade': {'price': mark, 'event_us': now, 'received_us': now}}


def test_live_estimate_responds_to_price_but_frozen_forecast_and_inputs_do_not_change():
    rows = bars()
    original = issue(rows)
    before = copy.deepcopy(original)
    context = prepare(rows, original, original['issued_us'])
    saved_context = copy.deepcopy(context)
    now, live = live_for(context)
    a = estimate(context, live, now)
    _, other = live_for(context, context['reference_close'] + .8)
    b = estimate(context, other, now)
    assert a['status'] == b['status'] == 'experimental'
    assert a['points'][1]['candle_probabilities'] != b['points'][1]['candle_probabilities']
    assert a['id'] == b['id'] and a['mark'] != b['mark']
    assert original == before and context == saved_context
    assert not a['execution_eligible'] and a['effective_sample_count'] >= 8
    for point in b['points']:
        assert point['low'] <= min(point['open'], point['close']) <= max(point['open'], point['close']) <= point['high']
        assert point['lower'] <= point['upper']
        assert sum(point['candle_probabilities'].values()) == pytest.approx(1)
    # Appended future bars cannot alter the prepared as-of context.
    assert prepare(bars(440), original, original['issued_us']) == context


def test_live_estimate_abstains_on_stale_future_mismatched_or_extreme_inputs():
    run = issue(bars());context = prepare(bars(), run, run['issued_us'])
    now, live = live_for(context)
    assert estimate(context, live, now + 16_000_000)['status'] == 'unavailable'
    assert estimate(context, live, now - 1)['status'] == 'unavailable'
    live['forming']['start_us'] -= 60_000_000
    assert estimate(context, live, now)['status'] == 'unavailable'
    now, live = live_for(context, run['reference_close'] * 2)
    assert estimate(context, live, now)['status'] == 'unavailable'
    assert estimate(None, live, now)['status'] == 'unavailable'


def test_live_checkpoint_is_once_per_origin_and_model_version_is_preserved():
    store = Store(':memory:');clock = [issue(bars())['issued_us']]
    worker = ForecastEngine(store, clock=lambda: clock[0])
    asyncio.run(worker.update('delta:PAXGUSD', '1m', bars(), .1))
    context = worker.live_context[('delta:PAXGUSD', '1m')]
    clock[0], live = live_for(context)
    worker.checkpoint('delta:PAXGUSD', '1m', live)
    history = worker.journal.history('delta:PAXGUSD', '1m')
    assert len(history) == 2
    checkpoint = history[0]['forecast']
    assert checkpoint['model_version'] == VERSION and checkpoint['checkpoint']
    clock[0], changed = live_for(context, context['reference_close'] + .5, .6)
    worker.checkpoint('delta:PAXGUSD', '1m', changed)
    assert worker.journal.history('delta:PAXGUSD', '1m')[0]['forecast'] == checkpoint
    assert len(worker.journal.history('delta:PAXGUSD', '1m')) == 2
    store.close()


def test_worker_recovers_same_input_after_transient_failure(monkeypatch):
    import gold_observatory.forecast as module
    store = Store(':memory:');worker = ForecastEngine(store, clock=lambda: issue(bars())['issued_us'])
    actual = module.forecast
    monkeypatch.setattr(module, 'forecast', lambda *args: (_ for _ in ()).throw(RuntimeError('transient')))
    with pytest.raises(RuntimeError):
        asyncio.run(worker.update('delta:PAXGUSD', '1m', bars(), .1))
    monkeypatch.setattr(module, 'forecast', actual)
    asyncio.run(worker.update('delta:PAXGUSD', '1m', bars(), .1))
    assert worker.snapshot('delta:PAXGUSD', '1m')['status'] == 'experimental'
    store.close()


def test_chart_requests_do_not_count_archive_and_readonly_statistics_remain_exact(tmp_path, monkeypatch):
    path = tmp_path / 'stats.sqlite3'
    with TestClient(create_app(path, offline=True)) as client:
        store = client.app.state.runtime.store
        monkeypatch.setattr(store, 'stats', lambda: (_ for _ in ()).throw(AssertionError('archive scan in request')))
        for _ in range(3):
            assert client.get('/api/state').status_code == 200
        assert 'loop_lag_ms' in client.get('/api/health').json()['performance']
        assert Store.read_stats(path)['events'] == 0


def test_series_version_invalidates_cached_views_for_middle_candle_revisions():
    engine = MarketEngine();rows = bars(30)
    def event(row):
        return Event(instrument='delta:PAXGUSD', channel='candles:1m', event_us=row['end_us'],
                     received_us=row['received_us'], payload=Candle.model_validate({k: v for k, v in row.items() if k not in ('event_id', 'received_us')}))
    for row in rows:
        engine.apply(event(row))
    key = ('delta:PAXGUSD', '1m');version = engine.series_versions[key]
    engine.apply(event(rows[-1]));assert engine.series_versions[key] == version
    changed = {**rows[10], 'high': rows[10]['high'] + 1, 'received_us': rows[-1]['received_us']}
    engine.apply(event(changed));assert engine.series_versions[key] == version + 1
