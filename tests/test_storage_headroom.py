from types import SimpleNamespace
from gold_observatory.runtime import Runtime


def test_low_disk_blocks_capture_before_any_journal_write(tmp_path, monkeypatch):
    runtime=Runtime(tmp_path/'journal.sqlite3',offline=True)
    monkeypatch.setattr('gold_observatory.runtime.shutil.disk_usage',lambda _:SimpleNamespace(free=100*1024*1024))
    before=runtime.store.db.execute('SELECT COUNT(*) FROM raw_messages').fetchone()[0]
    runtime.accept(object())  # No packet fields should be read while storage is paused.
    assert 'less than 512 MB free' in runtime.fatal
    assert runtime.store.db.execute('SELECT COUNT(*) FROM raw_messages').fetchone()[0]==before
    monkeypatch.setattr('gold_observatory.runtime.shutil.disk_usage',lambda _:SimpleNamespace(free=4*1024**3))
    assert runtime.storage_block()  # Restart is needed; do not silently resume an unknown path.
    runtime.store.close()


def test_memory_journal_does_not_require_disk_capacity(monkeypatch):
    runtime=Runtime(':memory:',offline=True)
    monkeypatch.setattr('gold_observatory.runtime.shutil.disk_usage',lambda _:(_ for _ in ()).throw(AssertionError('disk check')))
    assert not runtime.storage_block()
    runtime.store.close()


def test_remaining_days_converts_second_rate_to_days(tmp_path,monkeypatch):
    from gold_observatory.storage_health import StorageHealth
    path=tmp_path/'sizing.db';path.write_bytes(b'')
    clock=[1000.]
    monkeypatch.setattr('gold_observatory.storage_health.time.monotonic',lambda:clock[0])
    monkeypatch.setattr('gold_observatory.storage_health.shutil.disk_usage',lambda _:SimpleNamespace(free=60*86400,total=100*1024**3))
    health=StorageHealth(str(path));assert health.snapshot()['estimated_days_remaining'] is None
    path.write_bytes(b'x'*36000);clock[0]+=600
    value=health.snapshot()
    assert value['growth_bytes_per_hour']==216000
    assert value['estimated_days_remaining']==1
