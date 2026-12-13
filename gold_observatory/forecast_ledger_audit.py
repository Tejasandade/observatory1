"""Read-only audit of issued next-candle forecasts, never a model promotion.

One parent candle is counted once within each fixed minute checkpoint. Forming
candle scores, restart reconstructions and missing outcomes are not successes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

MINUTE = 60_000_000
PARENT = 5 * MINUTE
SIDES = ('down', 'flat', 'up')


def decode(body):
    if len(body) > 256 * 1024:
        raise ValueError('Record exceeds the audit read budget')
    import io
    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('Expanded record exceeds the audit read budget')
    return json.loads(raw)


def probability(value):
    return (isinstance(value, dict) and set(value) == set(SIDES)
            and all(isinstance(value[k], (int, float)) and math.isfinite(value[k])
                    and 0 <= value[k] <= 1 for k in SIDES)
            and abs(sum(value.values()) - 1) < 1e-6)


def record_errors(run, outcome):
    errors = []
    parent = run['parent_start_us']; phase = run['completed_minutes']
    target = run['targets']['next']
    if (parent % PARENT or phase not in (1, 2, 3, 4)
            or run['as_of_us'] != parent + phase * MINUTE
            or not run['as_of_us'] <= run['issued_us'] < parent + PARENT):
        errors.append('issue_checkpoint_mismatch')
    if not run['input_last_received_us'] <= run['issued_us']:
        errors.append('input_received_after_issue')
    if (target['start_us'] != parent + PARENT
            or target['end_us'] != parent + 2 * PARENT):
        errors.append('next_target_boundary_mismatch')
    for key in ('probabilities', 'baseline', 'frequency_baseline'):
        if not probability(target[key]):
            errors.append('invalid_' + key)
    if not outcome:
        return errors
    if (outcome['target'] != 'next' or outcome['phase'] != phase
            or outcome['study_id'] != run['study_id']
            or outcome['issued_us'] != run['issued_us']
            or outcome['end_us'] != target['end_us']):
        errors.append('outcome_identity_mismatch')
    if outcome['status'] != 'resolved' or any(e.startswith('invalid_') for e in errors):
        return errors
    actual = outcome['actual']
    if actual not in SIDES:
        return errors + ['invalid_actual_colour']
    p = target['probabilities']; side = max(p, key=p.get)
    if outcome['predicted'] != side or outcome['correct'] != (side == actual):
        errors.append('incorrect_hit_score')
    for field, source in (('brier', 'probabilities'), ('baseline_brier', 'baseline'),
                          ('frequency_brier', 'frequency_baseline')):
        expected = sum((target[source][k] - int(k == actual)) ** 2 for k in SIDES)
        if not math.isfinite(outcome[field]) or abs(outcome[field] - expected) > 1e-10:
            errors.append('incorrect_' + field)
    if outcome['selected'] != (side != 'flat' and p[side] >= .7):
        errors.append('incorrect_existing_70pct_selection')
    return errors


def summarize(records):
    groups = defaultdict(list); seen = set(); defects = []; excluded = defaultdict(int)
    for run, outcome in records:
        key = (run['study_id'], run['parent_start_us'], run['completed_minutes'])
        errors = record_errors(run, outcome)
        if key in seen:
            errors.append('duplicate_parent_checkpoint')
        seen.add(key)
        if errors:
            defects.append({'id': run['id'], 'errors': errors})
            continue
        if not outcome:
            excluded['unresolved'] += 1; continue
        if outcome['status'] != 'resolved':
            excluded['unknown_or_missing'] += 1; continue
        if outcome['observation_mode'] != 'forward':
            excluded['restart_reconstruction'] += 1; continue
        groups[(run['study_id'], run['completed_minutes'])].append((run, outcome))
    summaries = []
    for (study, phase), pairs in sorted(groups.items()):
        n = len(pairs); outcomes = [o for _, o in pairs]
        base_hits = lambda key: sum(max(r['targets']['next'][key],
            key=r['targets']['next'][key].get) == o['actual'] for r, o in pairs)
        mean = lambda name: sum(o[name] for o in outcomes) / n
        selected = [o for o in outcomes if o['selected']]
        days = sorted({datetime.fromtimestamp(o['end_us'] / 1e6, timezone.utc).date().isoformat()
                       for o in outcomes})
        summaries.append({'study_id': study, 'checkpoint_minutes': phase,
            'targets': n, 'correct': sum(o['correct'] for o in outcomes),
            'accuracy': mean('correct'), 'checkpoint_baseline_accuracy': base_hits('baseline') / n,
            'frequency_baseline_accuracy': base_hits('frequency_baseline') / n,
            'brier': mean('brier'), 'baseline_brier': mean('baseline_brier'),
            'frequency_brier': mean('frequency_brier'), 'utc_dates': days,
            'existing_70pct_calls': len(selected),
            'existing_70pct_correct': sum(o['correct'] for o in selected),
            'directional_reliability_established': False})
    return {'checkpoints': summaries, 'defects': defects, 'excluded': dict(excluded),
        'records_checked': len(records), 'integrity_checks_passed': not defects,
        'directional_reliability_established': False,
        'basis': 'Issued next-unopened 5m colour vs its own open; each checkpoint separate. '
                 'Integrity is not predictive reliability. No model was fitted or promoted.'}


def audit(database, study_id, limit=6000):
    if not 1 <= limit <= 6000:
        raise ValueError('Audit limit must be between 1 and 6000 records')
    uri = Path(database).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
        high_water = db.execute('SELECT MAX(seq) FROM minute_forecasts').fetchone()[0]
        rows = db.execute("""SELECT f.body,o.body FROM minute_forecasts f
            LEFT JOIN minute_forecast_outcomes o ON o.run_id=f.id AND o.target='next'
            WHERE f.study_id=? ORDER BY f.seq DESC LIMIT ?""", (study_id, limit)).fetchall()
    result = summarize([(decode(r), decode(o) if o else None) for r, o in rows])
    result.update(schema='candlex-issued-next-audit-v1', study_id=study_id,
        forecast_seq_high_water=high_water, limit=limit, window='most recent bounded issue records',
        generated_utc=datetime.now(timezone.utc).isoformat())
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/observatory.sqlite3')
    p.add_argument('--manifest', default='data/forecast-research/minute-current.json')
    p.add_argument('--output', required=True)
    args = p.parse_args()
    path = Path(args.manifest); manifest = json.loads(path.read_text(encoding='utf-8'))
    report = audit(args.database, manifest['study_id'])
    report['manifest_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    output = Path(args.output)
    if output.exists():
        raise ValueError('Use a new output filename; prior audits are retained')
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps(report, allow_nan=False))


if __name__ == '__main__':
    main()
