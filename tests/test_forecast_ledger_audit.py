import copy
import gzip
import json
import sqlite3

from gold_observatory.forecast_ledger_audit import PARENT, MINUTE, audit, record_errors, summarize


def fixture():
    parent = 1792668600000000
    p = {'down': .52, 'flat': .02, 'up': .46}
    base = {'down': .48, 'flat': .02, 'up': .5}
    target = {'start_us': parent + PARENT, 'end_us': parent + 2 * PARENT,
              'probabilities': p, 'baseline': base, 'frequency_baseline': base}
    run = {'id': 'run', 'study_id': 'study', 'parent_start_us': parent,
        'completed_minutes': 4, 'as_of_us': parent + 4 * MINUTE,
        'issued_us': parent + 4 * MINUTE + 8_000_000,
        'input_last_received_us': parent + 4 * MINUTE + 7_000_000,
        'targets': {'next': target}}
    loss = lambda prob: sum((prob[k] - int(k == 'up')) ** 2 for k in prob)
    out = {'target': 'next', 'phase': 4, 'study_id': 'study', 'status': 'resolved',
        'observation_mode': 'forward', 'issued_us': run['issued_us'], 'end_us': target['end_us'],
        'actual': 'up', 'predicted': 'down', 'correct': False, 'selected': False,
        'brier': loss(p), 'baseline_brier': loss(base), 'frequency_brier': loss(base)}
    return run, out


def test_actual_miss_is_not_reclassified_as_a_success():
    r, o = fixture()
    assert record_errors(r, o) == []
    result = summarize([(r, o)])
    row = result['checkpoints'][0]
    assert row['accuracy'] == 0
    assert row['checkpoint_baseline_accuracy'] == 1
    assert row['existing_70pct_calls'] == 0
    assert result['directional_reliability_established'] is False


def test_future_receipts_or_wrong_target_cannot_enter_the_record():
    r, o = fixture(); r['input_last_received_us'] = r['issued_us'] + 1
    assert 'input_received_after_issue' in record_errors(r, o)
    r, o = fixture(); r['targets']['next']['start_us'] -= PARENT
    assert 'next_target_boundary_mismatch' in record_errors(r, o)
    assert summarize([(r, o)])['checkpoints'] == []


def test_changed_scores_and_duplicate_candles_are_detected():
    r, o = fixture(); o['correct'] = True; o['brier'] = 0
    assert set(record_errors(r, o)) == {'incorrect_hit_score', 'incorrect_brier'}
    r, o = fixture(); result = summarize([(r, o), (r, o)])
    assert result['checkpoints'][0]['targets'] == 1
    assert result['defects'][0]['errors'] == ['duplicate_parent_checkpoint']


def test_missing_restart_and_other_checkpoints_never_inflate_accuracy():
    r, o = fixture(); r2, o2 = copy.deepcopy((r, o))
    r2['id'] = 'two'; r2['completed_minutes'] = 3
    r2['as_of_us'] -= MINUTE; r2['issued_us'] -= MINUTE
    r2['input_last_received_us'] -= MINUTE; o2['phase'] = 3; o2['issued_us'] -= MINUTE
    r3, o3 = copy.deepcopy((r, o)); r3['id'] = 'three'
    r3['parent_start_us'] += PARENT; r3['as_of_us'] += PARENT
    r3['issued_us'] += PARENT; r3['input_last_received_us'] += PARENT
    r3['targets']['next']['start_us'] += PARENT; r3['targets']['next']['end_us'] += PARENT
    o3['issued_us'] += PARENT; o3['end_us'] += PARENT
    o3['observation_mode'] = 'after_restart_reconstruction'
    result = summarize([(r, o), (r2, o2), (r3, o3)])
    assert [row['targets'] for row in result['checkpoints']] == [1, 1]
    assert result['excluded'] == {'restart_reconstruction': 1}
    result = summarize([(r, None)])
    assert not result['checkpoints'] and result['excluded'] == {'unresolved': 1}


def test_database_audit_is_read_only_and_filters_the_requested_model(tmp_path):
    path = tmp_path / 'journal.sqlite3'; r, o = fixture()
    pack = lambda v: gzip.compress(json.dumps(v).encode())
    with sqlite3.connect(path) as db:
        db.executescript('''CREATE TABLE minute_forecasts(seq INTEGER PRIMARY KEY,
            id TEXT,study_id TEXT,body BLOB);
            CREATE TABLE minute_forecast_outcomes(run_id TEXT,target TEXT,body BLOB);''')
        db.execute('INSERT INTO minute_forecasts VALUES(1,?,?,?)', ('run', 'study', pack(r)))
        db.execute('INSERT INTO minute_forecasts VALUES(2,?,?,?)', ('other', 'other', pack(r)))
        db.execute('INSERT INTO minute_forecast_outcomes VALUES(?,?,?)', ('run', 'next', pack(o)))
    before = path.read_bytes()
    result = audit(path, 'study')
    assert result['forecast_seq_high_water'] == 2
    assert result['records_checked'] == 1
    assert result['checkpoints'][0]['correct'] == 0
    assert path.read_bytes() == before
