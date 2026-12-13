import copy
import asyncio
from decimal import Decimal
import gzip
import hashlib
import json
import sqlite3
from types import SimpleNamespace

import pytest

import gold_observatory.flow_telemetry as telemetry
from gold_observatory.clock import CLOCK
from gold_observatory.flow_telemetry import BIN_US, FlowTelemetry, observe, read_prefix, top_of_book_flow
from test_core import BASE


@pytest.mark.parametrize('previous,current,expected', [
    ((100, 10, 101, 20), (100, 15, 101, 12), 13),
    ((100, 10, 101, 20), (100.5, 15, 101, 20), 15),
    ((100, 10, 101, 20), (99, 15, 101, 20), -10),
    ((100, 10, 101, 20), (100, 10, 100.5, 12), -12),
    ((100, 10, 101, 20), (100, 10, 102, 12), 20),
])
def test_published_queue_flow_price_and_size_changes(previous, current, expected):
    assert top_of_book_flow(previous, current) == expected


def checked_book(event, seq, bid_size=10, ask_size=20):
    return SimpleNamespace(bids={Decimal('100'): ('100', str(bid_size))},
        asks={Decimal('101'): ('101', str(ask_size))}, timestamp=event, sequence=seq)


def trade(event, **change):
    return dict(type='trades', sy='PAXGUSD', p='100.5', s=2, t=event, r='t', **change)


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(CLOCK, 'status', lambda: dict(status='checked', age_s=1,
        calibration=dict(id='test-clock', uncertainty_s=.1)))
    monkeypatch.setattr(telemetry, 'now_us', lambda: BASE+239_000_000)


def test_changes_inside_one_archived_interval_are_preserved_as_statistics(tmp_path, clock):
    r = FlowTelemetry(tmp_path)
    for i, (bid, ask) in enumerate(((10, 20), (30, 20), (10, 20))):
        t = BASE+(i+1)*100_000
        r.book(dict(action='snapshot' if i == 0 else 'update'), checked_book(t, i, bid, ask), t+1000)
    r.tick(BASE+BIN_US)
    row = next(row for row in r.drain() if row['kind'] == 'bin')
    assert row['book_updates'] == 3 and row['book_transitions'] == 2
    assert row['ofi_contracts'] == 0
    assert row['ofi_normalized_abs'] > 0  # The transient change survives.
    assert row['ofi_normalized'] == pytest.approx(0)


def test_identical_trade_receipts_are_flagged_and_both_kept(tmp_path, clock):
    r = FlowTelemetry(tmp_path)
    payload = trade(BASE+1_000_000)
    r.trade(payload, BASE+1_100_000)
    r.trade(payload, BASE+1_200_000)
    r.tick(BASE+BIN_US)
    row = next(row for row in r.drain() if row['kind'] == 'bin')
    assert row['trade_receipts'] == 2 and row['buy_size'] == 4
    assert row['repeated_fingerprints'] == 1
    assert 'unsequenced_identical_trade_ambiguity' in row['quality_flags']


def test_interruptions_reset_queue_flow_instead_of_fabricating_a_transition(tmp_path, clock):
    r = FlowTelemetry(tmp_path)
    r.book(dict(action='snapshot'), checked_book(BASE+1, 1), BASE+2)
    r.gap('book', 'public_depth_stream_interruption', BASE+3)
    r.book(dict(action='snapshot'), checked_book(BASE+4, 900, 999), BASE+5)
    r.tick(BASE+BIN_US)
    row = next(row for row in r.drain() if row['kind'] == 'bin')
    assert row['book_transitions'] == 0 and row['ofi_contracts'] == 0
    assert 'book_continuity_break' in row['quality_flags']


def make_prefix(tmp_path):
    r = FlowTelemetry(tmp_path)
    r.book(dict(action='snapshot'), checked_book(BASE-2, 0), BASE-1)
    r.trade(trade(BASE-2), BASE-1)
    r.tick(BASE)
    for i in range(23):
        t = BASE+i*BIN_US+1_000_000
        r.book(dict(action='update'), checked_book(t, i+1), t+1000)
        r.trade(trade(t), t+2000)
    r.tick(BASE+235_000_000)
    return r


def test_prefix_rejects_late_persistence_and_future_inputs_without_backdating(tmp_path, clock):
    r = make_prefix(tmp_path)
    payloads = r.drain()
    assert r.write_batch(payloads) == len(payloads)
    path = tmp_path/'observations.sqlite3'
    result = read_prefix(path, BASE, BASE+240_000_000)
    assert result['eligible'] and len(result['rows']) == 23
    values = telemetry.feature_values(result)
    assert len(values) == len(telemetry.FEATURE_NAMES) == 15
    assert values[3] == 1  # All received trades in the fixed fixture are buys.
    assert values[2] == pytest.approx(-1/3)
    assert not result['forward_prediction_evidence'] and not result['trade_identity_verified']
    assert result['data_end_us'] == BASE+230_000_000
    assert r.write_batch(payloads) == 0  # Idempotent, never replace a row.
    future = copy.deepcopy(payloads[-1])
    future['ofi_contracts'] = 999999
    future['start_us'] = BASE+230_000_000
    future['end_us'] = BASE+240_000_000
    future['sealed_us'] = BASE+241_000_000
    r.write_batch([future])
    assert read_prefix(path, BASE, BASE+240_000_000)['source_sha256'] == result['source_sha256']
    db = sqlite3.connect(path)
    db.execute('UPDATE observations SET persisted_us=? WHERE start_us=?',
               (BASE+240_000_001, BASE+10_000_000))
    db.commit()
    rejected = read_prefix(path, BASE, BASE+240_000_000)
    assert not rejected['eligible'] and 'missing_or_overlapping_bins' in rejected['reasons']
    with pytest.raises(ValueError, match='input checks'): telemetry.feature_values(rejected)
    db.close()


def test_payload_integrity_and_unfinalized_rows_fail_closed(tmp_path, clock):
    r = make_prefix(tmp_path)
    r.write_batch(r.drain())
    path = tmp_path/'observations.sqlite3'
    db = sqlite3.connect(path)
    db.execute('UPDATE observations SET sha256=? WHERE start_us=?', ('bad', BASE+10_000_000))
    db.commit()
    with pytest.raises(ValueError, match='integrity'): read_prefix(path, BASE, BASE+240_000_000)
    db.execute('UPDATE observations SET persisted_us=0 WHERE start_us=?', (BASE+10_000_000,))
    db.commit()
    assert not read_prefix(path, BASE, BASE+240_000_000)['eligible']
    db.close()


def test_buffer_disk_budget_and_observer_failures_do_not_escape_to_feed(tmp_path, clock, monkeypatch):
    r = FlowTelemetry(tmp_path)
    monkeypatch.setattr(telemetry, 'MAX_QUEUE', 2)
    r.gap('book', 'one', BASE)
    r.gap('book', 'two', BASE)
    assert r.disabled and len(r.ready) == 2 and r.error == 'buffer_limit'
    r = FlowTelemetry(tmp_path/'size')
    r.directory.mkdir()
    (r.directory/'observations.sqlite3').write_bytes(b'x'*100)
    with pytest.raises(OSError, match='size cap'): r.write_batch([], maximum_bytes=100)
    r = FlowTelemetry(tmp_path/'bad')
    observe(r, 'trade', dict(sy='WRONG'), BASE)
    assert r.disabled and r.error == 'observer_error'


def test_unverified_clock_and_shutdown_are_explicit(tmp_path, monkeypatch):
    monkeypatch.setattr(CLOCK, 'status', lambda: dict(status='unchecked', age_s=None, calibration=None))
    r = FlowTelemetry(tmp_path)
    r.trade(trade(BASE+1), BASE+2)
    r.seal(BASE+1000)
    row = next(row for row in r.drain() if row['kind'] == 'bin')
    assert row['partial_bin'] and 'utc_clock_unverified' in row['quality_flags']
    r.closed = True
    r.save_status()
    assert json.loads((tmp_path/'status.json').read_text())['state'] == 'stopped'


def test_initialization_failure_is_isolated(monkeypatch, tmp_path):
    def fail(*args):
        raise OSError('read-only directory')
    monkeypatch.setattr(telemetry, 'FlowTelemetry', fail)
    assert telemetry.create_recorder(tmp_path, 'delta:PAXGUSD') is None


def test_provider_only_observes_checked_depth_and_trade_failure_keeps_queue(monkeypatch, tmp_path, clock):
    from gold_observatory import providers
    from test_full_depth import snapshot
    good = dict(snapshot(t=BASE), sy='PAXGUSD')
    bad = dict(good, action='update', seq=good['seq']+1, cs=0)

    class Socket:
        def __init__(self, messages): self.messages = iter(messages)
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
        async def send(self, message): pass
        async def recv(self):
            value = next(self.messages, None)
            if value is None: raise asyncio.CancelledError()
            return json.dumps(value)

    async def cancel_sleep(*args): raise asyncio.CancelledError()
    monkeypatch.setattr(providers, 'now_us', lambda: BASE+1000)
    monkeypatch.setattr(providers.asyncio, 'sleep', cancel_sleep)

    async def scenario():
        errors = []
        runtime = SimpleNamespace(queue=asyncio.Queue(),
            feed_error=lambda *a: errors.append(a), record_issue=lambda *a, **k: None)
        recorder = FlowTelemetry(tmp_path/'depth')
        monkeypatch.setattr(providers.websockets, 'connect', lambda *a, **k: Socket([good, bad]))
        with pytest.raises(asyncio.CancelledError):
            await providers.delta_depth_stream(runtime, 'delta:PAXGUSD', recorder)
        assert recorder.events == 1  # The corrupt update never enters telemetry.
        assert runtime.queue.qsize() == 1 and errors
        recorder = FlowTelemetry(tmp_path/'trade')
        def broken(*args): raise RuntimeError('telemetry only')
        monkeypatch.setattr(recorder, 'trade', broken)
        monkeypatch.setattr(providers.websockets, 'connect', lambda *a, **k: Socket([trade(BASE)]))
        with pytest.raises(asyncio.CancelledError):
            await providers.delta_stream(runtime, 'delta:PAXGUSD', recorder)
        assert recorder.disabled and runtime.queue.qsize() == 2
        assert (await runtime.queue.get()).channel == 'book_full'
        assert (await runtime.queue.get()).channel == 'trades'
    asyncio.run(scenario())
