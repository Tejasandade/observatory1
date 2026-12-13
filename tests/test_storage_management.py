import gzip
import hashlib
import json
import sqlite3
import zipfile
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from gold_observatory.models import canonical
from gold_observatory.storage import Store
from gold_observatory.storage_health import StorageHealth, pack_raw, unpack_raw
from gold_observatory.research import export_dataset, verify_export
from gold_observatory.features import MarketEngine
from scripts.backup import backup


def test_raw_compression_preserves_unicode_quarantine_and_small_payloads():
    for body in ({'small': 1}, {'levels': ['₹金' * 30] * 100}, {'bad': float('nan')}):
        text = json.dumps(body, sort_keys=True, separators=(',', ':'))
        assert unpack_raw(pack_raw(text)) == text
    text = canonical({'levels': ['12345'] * 1000})
    assert isinstance(pack_raw(text), bytes)
    assert len(pack_raw(text)) < len(text) // 2
    with pytest.raises((gzip.BadGzipFile, EOFError)):
        unpack_raw(b'corrupted')


def test_mixed_legacy_and_compressed_raw_exports_are_original_audit_text(tmp_path):
    path = tmp_path / 'journal.sqlite3'
    store = Store(str(path))
    payload = {'rows': [{'price': '4000', 'size': '20'}] * 1000}
    text = json.dumps(payload, sort_keys=True, separators=(',', ':'))
    store.raw('delta', 'unknown', 1, payload, 'delta:PAXGUSD')
    store.db.execute("INSERT INTO raw_messages(source,channel,received_us,body,body_hash) VALUES(?,?,?,?,?)",
                     ('legacy', 'unknown', 2, text, hashlib.sha256(text.encode()).hexdigest()))
    store.db.commit()
    assert isinstance(store.db.execute('SELECT body FROM raw_messages WHERE id=1').fetchone()[0], bytes)
    store.close()
    target = tmp_path / 'export'
    export_dataset(str(path), str(target))
    records = [json.loads(line) for line in (target / 'raw_messages.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [row['body'] for row in records] == [text, text]
    assert all(hashlib.sha256(r['body'].encode()).hexdigest() == r['body_hash'] for r in records)
    assert verify_export(str(target))['status'] == 'verified'


def test_indexed_live_replay_keeps_candle_corrections_and_receipt_order():
    from test_core import event, BASE
    from gold_observatory.models import Event, Quote
    store = Store(':memory:')
    engine = MarketEngine()
    for i in range(30):
        store.ingest(event(i), None, engine)
        quote = Event(instrument='delta:PAXGUSD', event_us=BASE+i*60_000_000,
                      received_us=BASE+i*60_000_000+1000, channel='quote',
                      payload=Quote(bid=4000+i, ask=4001+i))
        store.ingest(quote, None, engine)
    store.ingest(event(20, close=4021, received=BASE+31*60_000_000), None, engine)
    live = store.replay(MarketEngine(), bounded_live=True)
    full = store.replay(MarketEngine())
    assert live.fingerprint() == full.fingerprint() == engine.fingerprint()
    assert live.latest == full.latest
    store.close()


def test_bounded_candle_hash_cache_is_identical_after_corrections(monkeypatch):
    from test_core import event, BASE
    from gold_observatory import features
    rows = [event(i) for i in range(30)]
    cached = features.analyze(rows[-21:])
    assert features.candle_identity(rows[-1]) == rows[-1].identity()
    rows[-1] = event(29, close=4031, received=BASE+32*60_000_000)
    corrected = features.analyze(rows[-21:])
    monkeypatch.setattr(features, 'candle_identity', lambda e: e.identity())
    assert features.analyze(rows[-21:]) == corrected
    original_rows = [event(i) for i in range(30)]
    assert features.analyze(original_rows[-21:]) == cached


def test_storage_telemetry_is_cached_and_wal_reset_does_not_fake_growth(tmp_path, monkeypatch):
    path = tmp_path / 'journal.sqlite3'
    path.write_bytes(b'0' * 1000)
    wal = tmp_path / 'journal.sqlite3-wal'
    wal.write_bytes(b'0' * 10000)
    clock = [0]
    monkeypatch.setattr('gold_observatory.storage_health.time.monotonic', lambda: clock[0])
    monkeypatch.setattr('gold_observatory.storage_health.shutil.disk_usage', lambda _: SimpleNamespace(total=100*1024**3, free=8*1024**3))
    health = StorageHealth(str(path))
    first = health.snapshot()
    assert first['status'] == 'warning' and first['growth_bytes_per_hour'] is None
    assert health.snapshot() is first
    wal.write_bytes(b'')
    path.write_bytes(b'0' * 2000)
    clock[0] = 600
    result = health.snapshot()
    assert result['journal_bytes'] == 2000
    assert result['growth_bytes_per_hour'] == 6000


def test_backup_includes_nested_databases_and_excludes_private_test_trees(tmp_path):
    models = tmp_path / 'data' / 'forecast-research' / 'study-example'
    models.mkdir(parents=True)
    (models / 'report.json').write_text('{"shadow_only": true}', encoding='utf-8')
    (models / '5m.json.gz').write_bytes(gzip.compress(b'{"numeric_model": []}'))
    for name in ('observatory.sqlite3', 'candle-downloads/history-cache.sqlite3'):
        path = tmp_path / 'data' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE evidence(value TEXT)')
            db.execute('INSERT INTO evidence VALUES(?)', ('preserve' * 1000,))
    (tmp_path / 'code.py').write_text('print(1)', encoding='utf-8')
    for name in ('.secrets', 'artifacts', 'tmp'):
        p = tmp_path / name
        p.mkdir()
        (p / 'private.txt').write_text('excluded', encoding='utf-8')
    result = backup(tmp_path)
    dest = Path(result['backup'])
    assert json.loads((dest / 'VERIFIED.json').read_text())['verified']
    with zipfile.ZipFile(dest / 'forecast-research.zip') as archive:
        assert set(archive.namelist()) == {'study-example/report.json', 'study-example/5m.json.gz'}
        assert json.loads(archive.read('study-example/report.json'))['shadow_only']
    with zipfile.ZipFile(dest / 'source.zip') as archive:
        assert archive.namelist() == ['code.py']
    metadata = json.loads((dest / 'DATABASES.json').read_text())
    with zipfile.ZipFile(dest / 'journals.zip') as archive:
        assert set(archive.namelist()) == {'observatory.sqlite3', 'candle-downloads/history-cache.sqlite3'}
        for name in archive.namelist():
            body = archive.read(name)
            assert hashlib.sha256(body).hexdigest() == metadata[name]['sha256']
            restored = tmp_path / ('restored-' + name.replace('/', '-'))
            restored.write_bytes(body)
            with sqlite3.connect(restored) as db:
                assert db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
                assert db.execute('SELECT value FROM evidence').fetchone()[0] == 'preserve' * 1000


@pytest.mark.skipif(os.name != 'nt', reason='Native Windows housekeeping policy')
def test_native_retention_preserves_live_data_secrets_and_baselines(tmp_path):
    root = tmp_path / 'project'
    for name in ('scripts', 'artifacts', 'backups', 'data', '.secrets/pilot'):
        (root / name).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).resolve().parents[1] / 'scripts/Manage-Storage.ps1',
                    root / 'scripts/Manage-Storage.ps1')
    (root / 'data/live.sqlite3').write_bytes(b'live-data-sentinel')
    (root / '.secrets/pilot/credentials.txt').write_text('private-sentinel')
    baseline = root / 'backups/baseline-v01'
    baseline.mkdir()
    (baseline / 'original.txt').write_text('baseline')
    for stamp in ('20261001T010000Z', '20261002T010000Z', '20261003T010000Z'):
        p = root / 'backups' / ('observatory-' + stamp)
        p.mkdir()
        with sqlite3.connect(p / 'observatory.sqlite3') as db:
            db.execute('CREATE TABLE retained(value TEXT)')
        db.close()
        with zipfile.ZipFile(p / 'source.zip', 'w') as archive:
            archive.writestr('code.py', 'original')
        hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in p.iterdir() if f.is_file()}
        (p / 'SHA256.json').write_text(json.dumps(hashes))
    script = root / 'scripts/Manage-Storage.ps1'
    cmd = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script), '-BackupsOnly']
    subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    assert len(list((root / 'backups').glob('observatory-*'))) == 3  # Preview cannot delete.
    subprocess.run(cmd + ['-Apply'], check=True, capture_output=True, timeout=60)
    assert sorted(p.name for p in (root / 'backups').glob('observatory-*')) == [
        'observatory-20261002T010000Z', 'observatory-20261003T010000Z']
    assert (root / 'data/live.sqlite3').read_bytes() == b'live-data-sentinel'
    assert (root / '.secrets/pilot/credentials.txt').read_text() == 'private-sentinel'
    assert (baseline / 'original.txt').read_text() == 'baseline'
