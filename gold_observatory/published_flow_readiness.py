"""Label-free input readiness for the single published-flow hypothesis.

No future target candles are queried, no estimator is fitted, and no active
manifest or existing trial is modified. Counts are engineering data-readiness
guards, not statistical evidence of forecasting accuracy.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import time

from .flow_telemetry import FEATURE_NAMES, feature_values, read_prefix

MINUTE = 60_000_000
PARENT = 5*MINUTE
DAY = 1440*MINUTE
POLICY = dict(schema='candlex-published-flow-readiness-v1',
    minimum_usable_origins=2000, minimum_dates_with_50_origins=14,
    minimum_origins_per_qualifying_date=50,
    captured_to_venue_ratio_minimum=.8, captured_to_venue_ratio_maximum=1.1,
    volume_comparison_seconds=180, minimum_captured_trade_receipts=3,
    maximum_origins_per_audit=5000, maximum_audit_seconds=30,
    meaning='Enough flow inputs to freeze development dates; not permission to train on test outcomes or a directional qualification.')


def available_volume(database, start, cutoff, budget_seconds=2):
    """First three complete 1m totals, using only saved pre-cutoff revisions."""
    end = start+3*MINUTE
    began = time.monotonic()
    db = sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro', uri=True, timeout=.3)
    db.row_factory = sqlite3.Row
    db.set_progress_handler(lambda: time.monotonic()-began > budget_seconds, 1000)
    chosen = {}
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        rows = db.execute("SELECT seq,event_us,received_us,body FROM events INDEXED BY candle_history "
            "WHERE kind='candle' AND instrument='delta:PAXGUSD' "
            "AND json_extract(body,'$.payload.timeframe')='1m' "
            'AND event_us>? AND event_us<=? AND received_us<=? '
            'ORDER BY event_us DESC,received_us DESC,seq DESC LIMIT 1025', (start, end, cutoff))
        for i, record in enumerate(rows):
            if i >= 1024:
                return dict(available=False, reason='price_revision_read_limit')
            event = json.loads(record['body'])
            payload = event['payload']
            if not payload.get('complete'):
                continue
            key = payload['start_us']
            if key in chosen:
                continue
            if (event['instrument'] != 'delta:PAXGUSD' or payload['timeframe'] != '1m'
                    or payload['end_us'] != key+MINUTE or record['event_us'] != payload['end_us']
                    or event['event_us'] != record['event_us']
                    or event['received_us'] != record['received_us']
                    or payload.get('volume_unit') != 'contracts'):
                return dict(available=False, reason='price_volume_provenance_mismatch')
            volume = payload.get('volume')
            if not isinstance(volume, (int, float)) or not math.isfinite(volume) or volume < 0:
                return dict(available=False, reason='venue_volume_unavailable')
            chosen[key] = dict(volume=volume, received_us=record['received_us'],
                               sha256=hashlib.sha256(record['body'].encode()).hexdigest())
    except (sqlite3.OperationalError, json.JSONDecodeError, KeyError, TypeError):
        return dict(available=False, reason='price_volume_reader_unavailable')
    finally:
        db.close()
    if set(chosen) != {start, start+MINUTE, start+2*MINUTE}:
        return dict(available=False, reason='venue_minutes_not_available_at_checkpoint')
    fingerprint = hashlib.sha256(json.dumps(chosen, sort_keys=True).encode()).hexdigest()
    return dict(available=True, total=sum(row['volume'] for row in chosen.values()),
        maximum_receipt_us=max(row['received_us'] for row in chosen.values()),
        source_sha256=fingerprint, minute_count=3, future_target_candles_read=False)


def reconcile(prefix, venue):
    if not prefix['eligible']:
        return dict(eligible=False, reasons=list(prefix['reasons']))
    if not venue['available']:
        return dict(eligible=False, reasons=[venue['reason']])
    start = prefix['start_us']
    rows = [r for r in prefix['rows'] if r['end_us'] <= start+3*MINUTE]
    if len(rows) != 18:
        return dict(eligible=False, reasons=['missing_full_volume_comparison_bins'])
    captured = sum(r['buy_size']+r['sell_size']+r['unknown_size'] for r in rows)
    receipts = sum(r['trade_receipts'] for r in rows)
    total = venue['total']
    if total <= 0:
        return dict(eligible=False, reasons=['nonpositive_venue_volume'], captured=captured, venue=total)
    ratio = captured/total
    reasons = []
    if not POLICY['captured_to_venue_ratio_minimum'] <= ratio <= POLICY['captured_to_venue_ratio_maximum']:
        reasons.append('captured_volume_not_reconciled')
    if receipts < POLICY['minimum_captured_trade_receipts']:
        reasons.append('insufficient_captured_trade_receipts')
    return dict(eligible=not reasons, reasons=reasons, captured=captured, venue=total,
                captured_to_venue_ratio=ratio, trade_receipts=receipts,
                trade_identity_verified=False)


def readiness(rows, complete=True):
    qualified = [r for r in rows if r['eligible']]
    days = Counter(r['start_us']//DAY for r in qualified)
    qualifying = sum(n >= POLICY['minimum_origins_per_qualifying_date'] for n in days.values())
    enough = len(qualified) >= POLICY['minimum_usable_origins'] and qualifying >= POLICY['minimum_dates_with_50_origins']
    return dict(state='ready_to_freeze_development_dates' if enough and complete else 'collecting_inputs',
        checked_origins=len(rows), usable_origins=len(qualified), distinct_usable_utc_dates=len(days),
        qualifying_utc_dates=qualifying, required_origins=POLICY['minimum_usable_origins'],
        required_qualifying_dates=POLICY['minimum_dates_with_50_origins'],
        origins_required_per_date=POLICY['minimum_origins_per_qualifying_date'],
        audit_complete=complete, rejection_counts=dict(Counter(k for r in rows for k in r['reasons'])),
        training_performed=False, test_dates_frozen=False, accuracy_established=False,
        price_context_validated=False,
        next_step='Freeze disjoint development dates and validate the full 65-feature price context before fitting.' if enough and complete
            else 'Collect more inputs while online; missing/offline intervals are not reconstructed.')


def verify_hypothesis(directory):
    directory = Path(directory)
    root = Path(__file__).resolve().parents[1]
    raw = (directory/'hypothesis.json').read_bytes()
    plan = json.loads(raw)
    registration = json.loads((directory/'registration.json').read_text(encoding='utf-8'))
    if hashlib.sha256(raw).hexdigest() != registration['hypothesis_sha256']:
        raise ValueError('Frozen hypothesis changed')
    if plan['added_features'] != FEATURE_NAMES:
        raise ValueError('Frozen feature order changed')
    for name, expected in plan['source_sha256'].items():
        if hashlib.sha256((root/'gold_observatory'/name).read_bytes()).hexdigest() != expected:
            raise ValueError('Registered input source changed: '+name)
    for name, expected in plan['incumbent_manifest_sha256'].items():
        if hashlib.sha256((directory.parent/name).read_bytes()).hexdigest() != expected:
            raise ValueError('Registered incumbent changed; a new comparison must be declared')
    return registration['hypothesis_sha256']


def register_policy(directory, hypothesis_sha256):
    body = dict(policy=POLICY, hypothesis_sha256=hypothesis_sha256,
                code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    raw = json.dumps(body, sort_keys=True, separators=(',', ':')).encode()
    path = Path(directory)/'readiness-policy.json'
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError('Readiness policy changed; preserve the original and declare a new protocol')
    else:
        with path.open('xb') as target:
            target.write(raw)
    return hashlib.sha256(raw).hexdigest()


def audit(telemetry, journal, now):
    began = time.monotonic()
    db = sqlite3.connect(Path(telemetry).resolve().as_uri()+'?mode=ro', uri=True, timeout=.3)
    try:
        db.execute('PRAGMA query_only=ON')
        lo, hi = db.execute("SELECT MIN(start_us),MAX(end_us) FROM observations WHERE kind='bin' AND persisted_us>0 AND persisted_us<=?", (now,)).fetchone()
    finally:
        db.close()
    if lo is None:
        return [], dict(complete=True, total_possible_origins=0, elapsed_seconds=0.)
    first = lo//PARENT*PARENT
    last = min(hi//PARENT*PARENT, (now-4*MINUTE)//PARENT*PARENT)
    total = max(0, (last-first)//PARENT+1)
    if total > POLICY['maximum_origins_per_audit']:
        raise ValueError('History exceeds bounded single audit; preserve results and partition the availability audit before training')
    results = []
    for start in range(first, last+1, PARENT):
        if time.monotonic()-began > POLICY['maximum_audit_seconds']:
            break
        cutoff = start+4*MINUTE
        try:
            prefix = read_prefix(telemetry, start, cutoff)
            volume = available_volume(journal, start, cutoff) if prefix['eligible'] else dict(available=False)
            check = reconcile(prefix, volume)
            if check['eligible']:
                assert len(feature_values(prefix)) == len(FEATURE_NAMES)
            results.append(dict(start_us=start, cutoff_us=cutoff, **check,
                flow_source_sha256=prefix['source_sha256'],
                venue_source_sha256=volume.get('source_sha256')))
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
            results.append(dict(start_us=start, cutoff_us=cutoff, eligible=False,
                                reasons=['input_audit_unavailable']))
    return results, dict(complete=len(results)==total, total_possible_origins=total,
                         elapsed_seconds=round(time.monotonic()-began, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hypothesis', default='data/forecast-research/published-flow-157f2a37f613632fd4cd')
    parser.add_argument('--telemetry', default='data/flow-telemetry/observations.sqlite3')
    parser.add_argument('--journal', default='data/observatory.sqlite3')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise ValueError('Preserve prior readiness reports; use a new output path')
    digest = verify_hypothesis(args.hypothesis)
    policy_sha256 = register_policy(args.hypothesis, digest)  # Before the volume audit; never reads labels.
    now = time.time_ns()//1000
    rows, details = audit(args.telemetry, args.journal, now)
    report = dict(schema=POLICY['schema'], created_us=now, hypothesis_sha256=digest,
        policy_sha256=policy_sha256, audit=details, summary=readiness(rows, details['complete']),
        rows=rows, source_availability='Original pre-checkpoint receipts, no downloaded future revisions.',
        limits='Volume reconciliation is not a complete-tape certificate. This audit does not validate price context or future performance.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as target:
        json.dump(report, target, sort_keys=True, indent=2, allow_nan=False)
    print(json.dumps({k: v for k, v in report.items() if k != 'rows'}))


if __name__ == '__main__':
    main()
