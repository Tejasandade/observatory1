import gzip
import json
import sqlite3

import pytest

from scripts import study_extended_entries as study
from gold_observatory.models import iso_us


def cache(path, rows):
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE candles(instrument,frame,start_s,open,high,low,close,volume,received_us)')
    db.executemany('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?,?)', rows)
    db.commit()
    db.close()


def test_inputs_are_native_bounded_receipt_causal_and_latest_revision(tmp_path, monkeypatch):
    monkeypatch.setattr(study, 'ROOT', tmp_path)
    start = iso_us('2026-01-01T00:00:00Z') // 1_000_000
    def row(i, close=100, receipt=1):
        return ('delta:PAXGUSD', '5m', start + i * 300, 100, 102, 98, close, 10, receipt)
    cache(tmp_path / 'a.db', [row(i) for i in range(5)])
    cutoff = (start + 4 * 300) * 1_000_000
    cache(tmp_path / 'b.db', [row(2, close=101, receipt=2), row(3, close=99, receipt=cutoff + 1)])
    bars, sources = study.load_bars(['a.db', 'b.db'], 'delta:PAXGUSD', '5m', cutoff, 2)
    assert [b['start_us'] for b in bars] == [(start + i * 300) * 1_000_000 for i in (2, 3)]
    assert [b['close'] for b in bars] == [101, 100]
    assert sources == {'b.db': 1, 'a.db': 1}
    assert all(b['end_us'] <= cutoff for b in bars)
    assert sqlite3.connect(tmp_path / 'a.db').execute('SELECT COUNT(*) FROM candles').fetchone()[0] == 5


def test_frozen_inputs_cannot_be_overwritten_or_changed(tmp_path):
    bars = [{'start_us': 1, 'end_us': 2, 'close': 100}, {'start_us': 2, 'end_us': 3, 'close': 101}]
    row = study.freeze(tmp_path, 'delta:PAXGUSD', '5m', bars, {'fixture': 2})
    assert study.read_frozen(tmp_path, row) == bars and row['gaps'] == 0
    with pytest.raises(FileExistsError):
        study.freeze(tmp_path, 'delta:PAXGUSD', '5m', bars, {'fixture': 2})
    with gzip.open(tmp_path / row['path'], 'wt') as f:
        f.write(json.dumps({'close': 1000}) + '\n')
    with pytest.raises(ValueError, match='changed'):
        study.read_frozen(tmp_path, row)
