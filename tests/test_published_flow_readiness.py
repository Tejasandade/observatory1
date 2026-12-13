import hashlib
import json
import sqlite3

import pytest

from gold_observatory.published_flow_readiness import (
    DAY, MINUTE, POLICY, available_volume, readiness, reconcile, register_policy, verify_hypothesis,
)
from gold_observatory.flow_telemetry import FEATURE_NAMES

START = 1792596600000000
CUTOFF = START+4*MINUTE


def journal(tmp_path):
    path = tmp_path/'journal.sqlite3'
    db = sqlite3.connect(path)
    db.executescript('''CREATE TABLE events(seq INTEGER PRIMARY KEY,instrument TEXT,kind TEXT,
        event_us INTEGER,received_us INTEGER,body TEXT);
        CREATE INDEX candle_history ON events(instrument,json_extract(body,'$.payload.timeframe'),
            event_us DESC,seq DESC) WHERE kind='candle';''')
    return path, db


def insert(db, start, volume, receipt=None, **changes):
    end = start+MINUTE
    received = end+100000 if receipt is None else receipt
    payload = dict(timeframe='1m', start_us=start, end_us=end, complete=True,
                   volume=volume, volume_unit='contracts')
    payload.update(changes)
    event = dict(instrument='delta:PAXGUSD', event_us=end, received_us=received, payload=payload)
    db.execute('INSERT INTO events(instrument,kind,event_us,received_us,body) VALUES(?,?,?,?,?)',
        ('delta:PAXGUSD', 'candle', end, received, json.dumps(event, sort_keys=True)))
    db.commit()


def test_volume_uses_only_prior_available_revisions_and_never_reads_target(tmp_path):
    path, db = journal(tmp_path)
    for i in range(3): insert(db, START+i*MINUTE, i+1)
    before = available_volume(path, START, CUTOFF)
    assert before['available'] and before['total'] == 6 and before['minute_count'] == 3
    insert(db, START, 999999, receipt=CUTOFF+1)
    insert(db, START+5*MINUTE, 999999)  # The actual future target.
    insert(db, START+3*MINUTE, 999999, receipt=CUTOFF)  # Fourth prefix minute is excluded.
    assert available_volume(path, START, CUTOFF) == before
    insert(db, START, 5, receipt=CUTOFF-1)
    after = available_volume(path, START, CUTOFF)
    assert after['total'] == 10 and after['source_sha256'] != before['source_sha256']
    assert after['maximum_receipt_us'] < CUTOFF
    db.close()


def test_missing_late_and_invalid_volume_fail_instead_of_using_downloaded_totals(tmp_path):
    path, db = journal(tmp_path)
    insert(db, START, 1)
    insert(db, START+MINUTE, 2)
    insert(db, START+2*MINUTE, 3, receipt=CUTOFF+1)
    assert available_volume(path, START, CUTOFF)['reason'] == 'venue_minutes_not_available_at_checkpoint'
    insert(db, START+2*MINUTE, None, receipt=CUTOFF-1)
    assert available_volume(path, START, CUTOFF)['reason'] == 'venue_volume_unavailable'
    db.close()


def test_volume_provenance_and_units_are_checked(tmp_path):
    path, db = journal(tmp_path)
    for i in range(3): insert(db, START+i*MINUTE, 1, volume_unit='ticks')
    assert available_volume(path, START, CUTOFF)['reason'] == 'price_volume_provenance_mismatch'
    db.close()


def prefix():
    return dict(start_us=START, eligible=True, reasons=[], rows=[
        dict(end_us=START+(i+1)*10_000_000, buy_size=5, sell_size=5, unknown_size=0,
             trade_receipts=2) for i in range(23)])


def test_reconciliation_compares_exactly_first_three_minutes():
    p = prefix()
    for row in p['rows'][18:]: row['buy_size'] = 999999
    result = reconcile(p, dict(available=True, total=180))
    assert result['eligible'] and result['captured'] == result['venue'] == 180
    assert not result['trade_identity_verified']
    assert not reconcile(p, dict(available=True, total=360))['eligible']
    assert not reconcile(p, dict(available=True, total=0))['eligible']
    assert reconcile(p, dict(available=False, reason='no_venue'))['reasons'] == ['no_venue']
    p['eligible'] = False; p['reasons'] = ['gap']
    assert reconcile(p, dict(available=False))['reasons'] == ['gap']


def test_counts_and_calendar_spread_are_both_required_but_do_not_establish_accuracy():
    rows = [dict(start_us=day*DAY+n*300_000_000, eligible=True, reasons=[])
            for day in range(14) for n in range(144)]
    good = readiness(rows)
    assert good['state'] == 'ready_to_freeze_development_dates'
    assert not good['accuracy_established'] and not good['training_performed']
    assert not good['price_context_validated'] and not good['test_dates_frozen']
    assert readiness(rows, complete=False)['state'] == 'collecting_inputs'
    assert readiness(rows[:500])['state'] == 'collecting_inputs'
    same_day = [dict(start_us=i, eligible=True, reasons=[]) for i in range(3000)]
    assert readiness(same_day)['state'] == 'collecting_inputs'


def test_protocol_is_immutable_and_binds_hypothesis(tmp_path):
    a = register_policy(tmp_path, 'first')
    assert a == register_policy(tmp_path, 'first')
    before = (tmp_path/'readiness-policy.json').read_bytes()
    with pytest.raises(ValueError, match='policy changed'): register_policy(tmp_path, 'changed')
    assert (tmp_path/'readiness-policy.json').read_bytes() == before


def test_hypothesis_and_controls_must_match_saved_hashes(tmp_path):
    directory = tmp_path/'hypothesis'; directory.mkdir()
    pointer = tmp_path/'minute-current.json'; pointer.write_bytes(b'fixed-control')
    plan = dict(added_features=FEATURE_NAMES, source_sha256={},
                incumbent_manifest_sha256={'minute-current.json': hashlib.sha256(pointer.read_bytes()).hexdigest()})
    raw = json.dumps(plan).encode(); digest = hashlib.sha256(raw).hexdigest()
    (directory/'hypothesis.json').write_bytes(raw)
    (directory/'registration.json').write_text(json.dumps(dict(hypothesis_sha256=digest)))
    assert verify_hypothesis(directory) == digest
    pointer.write_bytes(b'changed')
    with pytest.raises(ValueError, match='incumbent changed'): verify_hypothesis(directory)
