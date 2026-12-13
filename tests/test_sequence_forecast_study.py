import numpy as np
import pytest

from gold_observatory import sequence_forecast_study as study


def minutes(n=500):
    names = ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume')
    rows = np.zeros(n, dtype=[(k, 'i8' if k.endswith('_us') else 'f8') for k in names])
    rows['start_us'] = study.iso_us('2026-08-01T00:00:00Z') + np.arange(n, dtype='int64')*study.MINUTE
    rows['end_us'] = rows['start_us']+study.MINUTE
    rows['open'] = 4000 + .2*np.sin(np.arange(n)/5)
    rows['close'] = rows['open'] + .05*np.cos(np.arange(n)/3)
    rows['high'] = np.maximum(rows['open'], rows['close'])+.1
    rows['low'] = np.minimum(rows['open'], rows['close'])-.1
    rows['volume'] = 100+np.arange(n)%20
    return rows


def test_future_cannot_change_features_or_scaling(monkeypatch):
    monkeypatch.setattr(study, 'resources', lambda *a: 1024)
    rows = minutes(); data = study.dataset(rows)
    origin = data['origins'][0]; i = int(np.searchsorted(rows['start_us'], origin))
    changed = rows.copy()
    for k in ('open', 'high', 'low', 'close'):
        changed[k][i+4:i+10] += np.arange(6)*3+5
    altered = study.dataset(changed)
    np.testing.assert_array_equal(data['x'][0], altered['x'][0])
    assert data['mark'][0] == altered['mark'][0]
    assert data['scale'][0] == altered['scale'][0]
    assert not np.array_equal(data['actual_path'][0], altered['actual_path'][0])


def test_exact_next_own_open_target_and_six_closes(monkeypatch):
    monkeypatch.setattr(study, 'resources', lambda *a: 1024)
    rows = minutes(); original = study.dataset(rows); origin = original['origins'][0]
    i = int(np.searchsorted(rows['start_us'], origin))
    # Next body is green even though the next close is below the known mark.
    rows['open'][i+5:i+10] = 3990
    rows['close'][i+5:i+10] = 3991
    rows['high'][i+5:i+10] = 3992
    rows['low'][i+5:i+10] = 3989
    result = study.dataset(rows)
    assert result['targets'][0] == 2
    assert result['actual_path'][0, -1] < result['mark'][0]
    np.testing.assert_array_equal(result['actual_path'][0], rows['close'][i+4:i+10])
    assert result['x'].shape[1] == len(study.FEATURE_NAMES)


def test_gaps_are_excluded_not_interpolated(monkeypatch):
    monkeypatch.setattr(study, 'resources', lambda *a: 1024)
    rows = minutes(); clean = study.dataset(rows)
    damaged = study.dataset(np.delete(rows, 248))
    assert damaged['rejected'] > 0
    assert len(damaged['origins']) < len(clean['origins'])


def test_missing_volume_remains_explicit():
    rows = minutes(244)[None, :]
    rows['volume'][0, -1] = np.nan
    features = study.sequence_features(rows, np.array([.2])).reshape(1, 24, 6)
    assert np.isfinite(features).all()
    assert features[0, -1, -1] == 1
    assert features[0, -1, -2] == 0
    with pytest.raises(ValueError):
        study.sequence_features(rows[:, :-1], np.array([.2]))


def test_purge_and_reserved_dates_are_excluded():
    edge = study.iso_us(study.CONFIG['fit_end'])
    starts = np.array([edge-3*study.PARENT, edge-2*study.PARENT, edge,
                       study.iso_us('2026-10-22T00:00:00Z')])
    result = study.partitions(starts, starts+2*study.PARENT)
    assert result['fit'].tolist() == [0]
    assert result['probability_calibration'].tolist() == [2]
    assert not any(3 in v for v in result.values())


def test_whole_grid_coverage_is_not_marginal_coverage():
    q = np.tile([-1., 0., 1.], (20, 6, 1))
    actual = np.zeros((20, 6)); actual[:, -1] = 2
    scores = study.path_scores(q, actual)
    assert scores['joint_coverage'].mean() == 0
    assert scores['marginal_coverage'].mean() == pytest.approx(5/6)
    offset = study.correction(q, actual)
    assert offset == 1
    assert study.path_scores(study.corrected(q, offset), actual)['joint_coverage'].mean() == 1


def test_midnight_grid_shift_cannot_overlap_targets():
    from gold_observatory.separated_sequence_study import separated_mask
    midnight = study.iso_us('2026-10-02T00:00:00Z')
    starts = midnight + np.array([-20, -5, 0, 15, 30], dtype='int64')*study.MINUTE
    keep = separated_mask(starts)
    assert keep.tolist() == [True, True, False, True, True]
    assert (np.diff(starts[keep]) >= 10*study.MINUTE).all()


def test_bounded_reader_preserves_data_and_hashes(tmp_path):
    import sqlite3
    import hashlib
    from gold_observatory.separated_sequence_study import read_sources_bounded
    rows = minutes(300); path = tmp_path/'history.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE candles (instrument TEXT,frame TEXT,start_s INTEGER,open REAL,high REAL,low REAL,close REAL,volume REAL)')
        db.executemany('INSERT INTO candles VALUES (?,?,?,?,?,?,?,?)',
            [('delta:PAXGUSD', '1m', int(r['start_us']//1_000_000), *[float(r[k]) for k in ('open', 'high', 'low', 'close', 'volume')]) for r in rows])
    actual, audit = read_sources_bounded([path])
    np.testing.assert_array_equal(actual, rows)
    assert audit[0]['source_sha256'] == hashlib.sha256(rows.tobytes()).hexdigest()
    with pytest.raises(ValueError, match='nonoverlapping'):
        read_sources_bounded([path, path])
