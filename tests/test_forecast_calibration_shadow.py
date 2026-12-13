import gzip
import json
import sqlite3
import time
from contextlib import closing
from copy import deepcopy

import pytest

from gold_observatory import forecast_calibration_shadow as shadow
from gold_observatory.forecast import scores
from gold_observatory.forecast_calibration import development
from gold_observatory.models import canonical, digest

SECOND = 1_000_000
DURATION = 300 * SECOND


def sample(at):
    return {'upper_us': at, 'monotonic': time.monotonic(), 'extra_margin_us': SECOND}


def run(origin, identifier):
    p = {'up': .9, 'flat': .01, 'down': .09}
    baseline = {'up': .49, 'flat': .02, 'down': .49}
    return {'id': identifier, 'model_version': 'multiscale-ohlc-v2',
            'instrument': 'delta:BTCUSD', 'timeframe': '5m', 'issued_us': origin + 1,
            'origin_end_us': origin, 'reference_close': 100., 'scale': 1., 'tick_size': .1,
            'first_unopened_step': 2, 'context_selection': {'chosen': 'synthetic'},
            'points': [dict(step=s, close=100. + s, lower=95., upper=110.,
                            start_us=origin + (s - 1) * DURATION, end_us=origin + s * DURATION,
                            unopened_at_issue=s >= 2, candle_deadband=0,
                            probabilities=p, candle_probabilities=p,
                            baseline_probabilities=baseline, baseline_candle_probabilities=baseline)
                       for s in range(1, 7)]}


def outcome(r, step, mode='later_recorded_closed_candles'):
    point = r['points'][step - 1]
    bars = [dict(open=100., close=100.5 if step == 2 else 101.,
                 end_us=point['end_us'], received_us=point['end_us'] + SECOND,
                 event_id='event-' + r['id'] + '-' + str(step))]
    value = scores({**r, 'points': [point]}, bars)
    value.update(run_id=r['id'], model_version=r['model_version'], step=step,
                 scored_us=point['end_us'] + 2 * SECOND, observation_mode=mode)
    return value


def save_target(db,r,step):
    value=outcome(r,step);s=value['scores'][0];point=r['points'][step-1]
    event={'instrument':r['instrument'],'event_us':point['end_us'],'received_us':s['received_us'],
           'historical':False,'payload':{'kind':'candle','timeframe':r['timeframe'],
           'start_us':point['start_us'],'end_us':point['end_us'],'complete':True,
           'open':100.,'close':s['close'],'high':102.,'low':99.}}
    db.execute('INSERT INTO events VALUES(?,?)',(s['event_id'],canonical(event)))
    db.execute('INSERT INTO forecast_targets VALUES(?,?,?)',
               (r['id'],step,gzip.compress(canonical(value).encode())))


def save(db, r, *, labels=False):
    db.execute('INSERT INTO forecast_runs(id,model_version,instrument,timeframe,issued_us,body) VALUES(?,?,?,?,?,?)',
               (r['id'], r['model_version'], r['instrument'], r['timeframe'], r['issued_us'],
                gzip.compress(canonical(r).encode())))
    if labels:
        for step in (2, 6):
            save_target(db,r,step)


@pytest.fixture
def study(tmp_path, monkeypatch):
    source = tmp_path / 'source.sqlite3'
    with sqlite3.connect(source) as db:
        db.executescript('''
            CREATE TABLE forecast_runs(seq INTEGER PRIMARY KEY,id TEXT UNIQUE,model_version TEXT,
               instrument TEXT,timeframe TEXT,issued_us INTEGER,body BLOB);
            CREATE INDEX forecast_market ON forecast_runs(instrument,timeframe,seq DESC);
            CREATE TABLE forecast_targets(run_id TEXT,step INTEGER,body BLOB,PRIMARY KEY(run_id,step));
            CREATE TABLE events(id TEXT PRIMARY KEY,body TEXT);
        ''')
        for i in range(400):
            save(db, run((i + 1) * DURATION, str(i)), labels=True)
    monkeypatch.setattr(shadow, 'MARKETS', ('delta:BTCUSD',))
    monkeypatch.setattr(shadow, 'FRAMES', {'5m': 300})
    directory = tmp_path / 'study'
    protocol = shadow.register(directory, source, sample_clock=lambda: sample(410 * DURATION))
    assert protocol['candidates']['delta:BTCUSD/5m']['status'] == 'frozen_shadow_candidate'
    return directory, source, protocol


def add_future(source, identifier='future', origin=420 * DURATION):
    r = run(origin, identifier)
    with sqlite3.connect(source) as db:
        save(db, r)
    return r


def test_real_sqlite_pipeline_freezes_before_open_then_scores_same_outcomes(study):
    directory, source, p = study
    r = add_future(source)
    assert shadow.collect(directory, sample_clock=lambda: sample(r['issued_us'] + SECOND)) == {'sealed': 1}
    # No hindsight scoring or fabricated outcomes when labels have not arrived.
    assert shadow.score(directory)['pending'] == 2
    with sqlite3.connect(source) as db:
        for step in (2, 6):
            save_target(db,r,step)
    assert shadow.score(directory) == {'resolved': 2}
    assert shadow.score(directory) == {}
    report = shadow.report(directory, sample_clock=lambda: sample(430 * DURATION))
    assert sum(c['resolved'] for c in report['cohorts']) == 2
    assert all(c['status'] == 'not_established' for c in report['cohorts'])
    assert report['promotion_allowed'] is False and report['execution_enabled'] is False
    assert report['reliable_full_path_established'] is False
    for c in report['cohorts']:
        assert c['metrics']['raw_brier'] != c['metrics']['calibrated_brier']
        assert c['metrics']['calibrated_coverage'] in (0, 1)
    # The recorder cannot append to or alter the production journal.
    with sqlite3.connect(source) as db:
        assert db.execute('SELECT COUNT(*) FROM forecast_runs').fetchone()[0] == 401
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='predictions'").fetchone()


def test_late_and_backdated_issues_cannot_enter_a_new_holdout(study):
    directory, source, p = study
    r = add_future(source)
    add_future(source, 'backdated', 409 * DURATION)
    result = shadow.collect(directory, sample_clock=lambda: sample(r['points'][1]['start_us'] + SECOND))
    assert result == {'late_or_future_issue': 1, 'before_registration': 1}
    with closing(shadow.ledger(directory, p)) as db:
        assert db.execute('SELECT COUNT(*) FROM predictions').fetchone()[0] == 0


def test_failed_clock_preserves_cursor_and_prediction_resume_is_idempotent(study):
    directory, source, p = study
    r = add_future(source)
    def failed():
        raise ValueError('stale application clock')
    with pytest.raises(ValueError, match='stale'):
        shadow.collect(directory, sample_clock=failed)
    with closing(shadow.ledger(directory, p)) as db:
        assert int(db.execute("SELECT value FROM state WHERE key='source_seq'").fetchone()[0]) == p['cutoff_seq']
    shadow.collect(directory, sample_clock=lambda: sample(r['issued_us'] + SECOND))
    with closing(shadow.ledger(directory, p)) as db:
        old = db.execute('SELECT body FROM predictions').fetchone()[0]
        with db:
            db.execute("UPDATE state SET value=? WHERE key='source_seq'", (str(p['cutoff_seq']),))
        with pytest.raises(sqlite3.IntegrityError, match='Frozen'):
            db.execute("UPDATE predictions SET body='{}'")
    result = shadow.collect(directory, sample_clock=lambda: sample(r['issued_us'] + 2 * SECOND))
    assert result == {'already_recorded': 1}
    with closing(shadow.ledger(directory, p)) as db:
        assert db.execute('SELECT body FROM predictions').fetchone()[0] == old
        assert db.execute('SELECT COUNT(*) FROM seals').fetchone()[0] == 1


def test_disk_stall_after_calculation_does_not_become_a_preopen_prediction(study, monkeypatch):
    directory, source, p = study
    r = add_future(source); start = r['points'][1]['start_us']
    times = iter([r['issued_us'] + SECOND, r['issued_us'] + SECOND, start + SECOND])
    monkeypatch.setattr(shadow, 'upper_now', lambda _: next(times))
    assert shadow.collect(directory, sample_clock=lambda: sample(0)) == {'late_seal': 1}
    monkeypatch.undo()
    report = shadow.report(directory, sample_clock=lambda: sample(430 * DURATION))
    assert sum(c['sealed_predictions'] for c in report['cohorts']) == 0


def test_reconstructed_labels_bad_receipts_and_mismatched_scores_are_unknown(study):
    directory, source, p = study; r = add_future(source)
    shadow.collect(directory, sample_clock=lambda: sample(r['issued_us'] + SECOND))
    with closing(shadow.ledger(directory, p)) as db:
        body, captured = db.execute('SELECT p.body,s.captured_us FROM predictions p JOIN seals s USING(run_id)').fetchone()
    record = json.loads(body)
    assert shadow.score_record(record, outcome(r, 2, 'restart_reconstruction'), 2, captured)['status'] == 'unknown'
    bad = outcome(r, 2); bad['scores'][0]['received_us'] = captured
    assert shadow.score_record(record, bad, 2, captured)['reason'] == 'target_receipt_or_label_invalid'
    bad = outcome(r, 2); bad['scores'][0]['candle_brier'] += .1
    assert shadow.score_record(record, bad, 2, captured)['reason'] == 'source_score_mismatch'


def test_cannot_refit_relabel_or_change_frozen_code(study, monkeypatch):
    directory, source, p = study
    with pytest.raises(ValueError, match='already registered'):
        shadow.register(directory, source)
    monkeypatch.setattr(shadow, 'hashes', lambda: {'different': 'code'})
    with pytest.raises(ValueError, match='Code changed'):
        shadow.load(directory)
    monkeypatch.undo()
    broken = deepcopy(p); broken['cutoff_seq'] = 0
    (directory / 'protocol.json').write_text(json.dumps(broken), encoding='utf-8')
    with pytest.raises(ValueError, match='checksum'):
        shadow.load(directory)


def test_development_ignores_future_labels_and_missing_receipt_provenance(study):
    _, source, p = study
    result = development(source, 'delta:BTCUSD', '5m', cutoff_seq=400, asof_us=100 * DURATION)
    assert len(result['records']) < 100
    assert all(r['label_scored_us'] <= 100 * DURATION for r in result['records'])
    with sqlite3.connect(source) as db:
        blob = db.execute("SELECT body FROM forecast_targets WHERE run_id='0' AND step=2").fetchone()[0]
        target = json.loads(gzip.decompress(blob)); target['scores'][0]['event_id'] = None
        db.execute("UPDATE forecast_targets SET body=? WHERE run_id='0' AND step=2", (gzip.compress(canonical(target).encode()),))
    result = development(source, 'delta:BTCUSD', '5m')
    assert result['excluded']['missing_or_invalid_receipt_provenance'] == 1
    assert '0' not in {r['id'] for r in result['records']}


def test_wrong_source_ledger_cannot_resume(study):
    directory, source, p = study
    with sqlite3.connect(source) as db:
        db.execute('UPDATE forecast_runs SET id=? WHERE seq=?', ('different-history', p['cutoff_seq']))
    with pytest.raises(ValueError, match='identity changed'):
        shadow.collect(directory, sample_clock=lambda: sample(430 * DURATION))


def test_original_candle_market_and_colour_override_self_reported_score(study):
    directory, source, p=study;r=add_future(source)
    shadow.collect(directory,sample_clock=lambda:sample(r['issued_us']+SECOND))
    with sqlite3.connect(source) as db:
        save_target(db,r,2)
        event=json.loads(db.execute('SELECT body FROM events WHERE id=?',('event-future-2',)).fetchone()[0])
        event['instrument']='delta:PAXGUSD'
        db.execute('UPDATE events SET body=? WHERE id=?',(canonical(event),'event-future-2'))
    assert shadow.score(directory)=={'unknown':1,'pending':1}
    with closing(shadow.ledger(directory,p)) as db:
        assert json.loads(db.execute('SELECT body FROM outcomes').fetchone()[0])['reason']=='original_candle_or_label_mismatch'
