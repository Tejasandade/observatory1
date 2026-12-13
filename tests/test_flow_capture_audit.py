import copy
import json
import sqlite3

import pytest

from gold_observatory.flow_capture_audit import (
    MINUTE, distribution, grid_windows, read_window, summarize, venue_volume,
)
from test_microstructure import START, book, database
from gold_observatory.microstructure import checked_top


def sample(seq, offset):
    t = START+offset
    return checked_top(book(t, seq), 'delta:PAXGUSD', t, t+100000)


def test_sampling_gaps_are_measured_without_claiming_complete_events():
    books = [sample(100, 0), sample(150, 5_000_000), sample(201, 10_000_000)]
    result = summarize(books, [], [], START, START+15_000_000)
    assert result['published_sequence_steps_between_saved_states'] == 101
    assert result['published_updates_absent_between_saved_states'] == 99
    assert result['sampled_depth_coverage'] > .99
    assert not result['full_published_book_path_available']
    assert not result['trade_identity_verified']
    assert result['book_receipt_gap_seconds']['median'] == 5


def test_late_inputs_cannot_rewrite_cutoff_and_equal_trades_are_not_removed():
    end = START+15_000_000
    trade = {'id': 'a', 'event_us': START+1_000_000, 'received_us': START+1_100_000,
             'price': 100., 'size': 2., 'side': 'buy'}
    late = dict(trade, id='late', received_us=end+1, size=999999)
    books = [sample(1, 0)]
    expected = summarize(books, [trade, dict(trade, id='b')], [], START, end)
    actual = summarize(books+[dict(books[0], received_us=end+1)],
                       [trade, dict(trade, id='b'), late],
                       [{'received_us': end+1}], START, end)
    assert actual == expected
    assert actual['trade_volume'] == 4
    assert actual['identical_trade_fingerprint_excess'] == 1
    assert 'identical_trade_fingerprint_ambiguity' in actual['quality_flags']


def test_resets_and_negative_clocks_are_not_continuous_flow():
    trades = [{'id': 'clock', 'event_us': START+1_000_000,
               'received_us': START+999999, 'price': 100, 'size': 1, 'side': 'unknown'}]
    result = summarize([sample(100, 0), sample(1, 5_000_000)], trades,
                       [{'received_us': START+2_000_000}], START, START+15_000_000)
    assert result['book_sequence_reset_or_nonmonotonic_time'] == 1
    assert result['published_sequence_steps_between_saved_states'] == 0
    assert result['trade_ahead_of_receipt'] == 1
    assert result['unknown_side_volume'] == 1
    assert 'recorded_stream_interruptions' in result['quality_flags']


def test_grid_includes_offline_windows_and_has_fixed_bounds():
    windows = grid_windows(0, 1440*MINUTE)
    assert windows == [(s*MINUTE, (s+15)*MINUTE) for s in (0, 360, 720, 1080)]
    with pytest.raises(ValueError): grid_windows(1, 1440*MINUTE)
    with pytest.raises(ValueError): grid_windows(0, 1440*MINUTE, step=10*MINUTE)
    empty = summarize([], [], [], 0, 15*MINUTE)
    assert empty['sampled_depth_coverage'] == 0
    assert empty['book_receipt_gap_seconds']['n'] == 0
    assert 'sparse_sampled_depth' in empty['quality_flags']


def test_read_only_reader_keeps_provenance_and_detects_corruption(tmp_path):
    path = tmp_path/'journal.sqlite3'
    db = database(path)
    before = db.total_changes
    end = START+4*MINUTE
    result = read_window(path, START, end)
    assert not result['truncated'] and result['invalid_books'] == 0
    assert result['books'] > 0 and result['trade_receipts'] > 0
    assert db.total_changes == before
    late = ('late', START+MINUTE, end+1, 100., 99., 'buy', 'delta:PAXGUSD')
    db.execute('INSERT INTO chart_trade_receipts VALUES(?,?,?,?,?,?,?)', late)
    db.commit()
    after = read_window(path, START, end)
    assert after['source_rows_sha256'] == result['source_rows_sha256']
    assert after['trade_volume'] == result['trade_volume']
    db.execute('UPDATE compressed_depth SET body=? WHERE event_us=?', (b'corrupt', START))
    db.commit()
    assert read_window(path, START, end)['invalid_books'] == 1
    db.close()
    with pytest.raises(ValueError): read_window(path, START, START+16*MINUTE)


def test_volume_requires_every_minute_and_rejects_overlap(tmp_path):
    path = tmp_path/'cache.sqlite3'
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE candles(instrument TEXT,frame TEXT,start_s INTEGER,volume REAL)')
    start = START//MINUTE*MINUTE
    db.execute('INSERT INTO candles VALUES(?,?,?,?)', ('delta:PAXGUSD', '1m', start//1000000, 5))
    db.commit()
    assert venue_volume([path], start, start+MINUTE, 'delta:PAXGUSD') == 5
    assert venue_volume([path], start, start+2*MINUTE, 'delta:PAXGUSD') is None
    with pytest.raises(ValueError, match='Overlapping'):
        venue_volume([path, path], start, start+MINUTE, 'delta:PAXGUSD')
    db.close()


def test_distribution_handles_empty_and_interpolates():
    assert distribution([])['median'] is None
    assert distribution([1, 3])['median'] == 2
