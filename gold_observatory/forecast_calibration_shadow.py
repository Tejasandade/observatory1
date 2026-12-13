"""Pre-open prospective test of a frozen, offline forecast-calibration candidate.

The production journal is read-only. This process neither changes the chart nor
sends notifications. Old issues and reconstructed targets cannot enter the test.
"""
import argparse
import gzip
import json
import math
import random
import sqlite3
import statistics
import time
import urllib.request
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from pathlib import Path

from .forecast import MARKETS, VERSION as SOURCE_VERSION
from .forecast_calibration import apply, development, fit, mean_loss, probabilities, verified_target
from .models import FRAMES, canonical, digest
from .storage_health import unpack_raw

VERSION = 'prospective-calibration-v1'
ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / 'artifacts/calibration-shadow-20261101'
CODE = ('forecast_calibration.py', 'forecast_calibration_shadow.py', 'forecast.py',
        'multiscale_forecast.py', 'forecast_paths.py', 'models.py', 'storage_health.py')
REQUIREMENTS = dict(minimum_resolved=200, minimum_utc_days=20,
                    minimum_resolution_coverage=.95, entry_window_days=30,
                    bootstrap_resamples=10000, family_tests=168)


def hashes():
    return {n: digest((Path(__file__).parent / n).read_text(encoding='utf-8')) for n in CODE}


def checked(body, key='checksum'):
    if body.get(key) != digest({k: v for k, v in body.items() if k != key}):
        raise ValueError('Frozen artifact checksum mismatch')
    return body


@contextmanager
def source(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=2)
    db.execute('PRAGMA query_only=ON')
    try:
        yield db
    finally:
        db.close()


def clock_sample():
    """Conservative bound using the running app's corrected clock and full RTT.

    A one-second extra margin and final elapsed monotonic time count against
    admission. A stale/failed status never advances the source issue cursor.
    """
    started = time.monotonic()
    with urllib.request.urlopen('http://127.0.0.1:8765/status', timeout=3) as response:
        status = json.load(response)
    elapsed = time.monotonic() - started
    age = status.get('processing_age_s')
    if (not status.get('ready') or type(age) not in (int, float) or not math.isfinite(age)
            or not 0 <= age <= 2 or elapsed > 3 or type(status.get('updated_us')) is not int):
        raise ValueError('Fresh application clock/status unavailable')
    return {'upper_us': max(time.time_ns() // 1000,
                            status['updated_us'] + int((age + elapsed) * 1e6)) + 1_000_000,
            'monotonic': time.monotonic(), 'status_updated_us': status['updated_us'],
            'status_age_s': age, 'round_trip_s': elapsed, 'extra_margin_us': 1_000_000}


def upper_now(clock):
    return clock['upper_us'] + max(0, int((time.monotonic() - clock['monotonic']) * 1e6))


def load(directory):
    p = checked(json.loads((Path(directory) / 'protocol.json').read_text(encoding='utf-8')))
    if p.get('version') != VERSION or p['code_hashes'] != hashes():
        raise ValueError('Code changed after registration; preserve this study and register a new candidate')
    return p


def ledger(directory, protocol):
    db = sqlite3.connect(Path(directory) / 'shadow.sqlite3', timeout=2)
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''
        CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS predictions(
            seq INTEGER PRIMARY KEY, run_id TEXT UNIQUE NOT NULL, body TEXT NOT NULL,
            checksum TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS seals(
            run_id TEXT PRIMARY KEY REFERENCES predictions(run_id),
            captured_us INTEGER NOT NULL, checksum TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS outcomes(
            run_id TEXT NOT NULL REFERENCES predictions(run_id), step INTEGER NOT NULL,
            status TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(run_id,step));
        CREATE TABLE IF NOT EXISTS exclusions(reason TEXT PRIMARY KEY, count INTEGER NOT NULL);
        CREATE TRIGGER IF NOT EXISTS predictions_no_update BEFORE UPDATE ON predictions
          BEGIN SELECT RAISE(ABORT,'Frozen prediction'); END;
        CREATE TRIGGER IF NOT EXISTS predictions_no_delete BEFORE DELETE ON predictions
          BEGIN SELECT RAISE(ABORT,'Frozen prediction'); END;
        CREATE TRIGGER IF NOT EXISTS outcomes_no_update BEFORE UPDATE ON outcomes
          BEGIN SELECT RAISE(ABORT,'Frozen outcome'); END;
        CREATE TRIGGER IF NOT EXISTS outcomes_no_delete BEFORE DELETE ON outcomes
          BEGIN SELECT RAISE(ABORT,'Frozen outcome'); END;
        CREATE TRIGGER IF NOT EXISTS seals_no_update BEFORE UPDATE ON seals
          BEGIN SELECT RAISE(ABORT,'Frozen seal'); END;
        CREATE TRIGGER IF NOT EXISTS seals_no_delete BEFORE DELETE ON seals
          BEGIN SELECT RAISE(ABORT,'Frozen seal'); END;
    ''')
    identity = db.execute("SELECT value FROM state WHERE key='protocol'").fetchone()
    if identity and identity[0] != protocol['checksum']:
        db.close()
        raise ValueError('Ledger belongs to a different protocol')
    with db:
        db.execute("INSERT OR IGNORE INTO state VALUES('protocol',?)", (protocol['checksum'],))
        db.execute("INSERT OR IGNORE INTO state VALUES('source_seq',?)", (str(protocol['cutoff_seq']),))
        db.execute("INSERT OR IGNORE INTO state VALUES('score_seq','0')")
    return db


def register(directory, database, *, sample_clock=clock_sample):
    directory = Path(directory)
    if (directory / 'protocol.json').exists():
        raise ValueError('Protocol already registered; cannot refit or reset its evidence boundary')
    clock = sample_clock()
    with source(database) as db:
        high = db.execute('SELECT COALESCE(MAX(seq),0) FROM forecast_runs').fetchone()[0]
    directory.mkdir(parents=True, exist_ok=True)
    candidates = {}; development_files = {}
    for market in MARKETS:
        for frame in FRAMES:
            key = market + '/' + frame
            data = development(database, market, frame, cutoff_seq=high, asof_us=clock['upper_us'])
            candidate = fit(data['records'], market, frame)
            candidates[key] = candidate
            name = market.replace(':', '-') + '-' + frame + '-development.json.gz'
            with gzip.open(directory / name, 'wt', encoding='utf-8') as f:
                json.dump(data, f, allow_nan=False)
            development_files[name] = digest(data)
    clock = sample_clock()
    with source(database) as db:
        anchor = db.execute('SELECT seq,id FROM forecast_runs ORDER BY seq DESC LIMIT 1').fetchone()
    cutoff, identifier = anchor if anchor else (0, None)
    registered = upper_now(clock)
    p = {'version': VERSION, 'registered_us': registered,
         'entry_window_end_us': registered + REQUIREMENTS['entry_window_days'] * 86400_000_000,
         'source_database': str(Path(database).resolve()), 'source_model': SOURCE_VERSION,
         'cutoff_seq': cutoff, 'cutoff_id': identifier, 'code_hashes': hashes(),
         'development_files': development_files, 'candidates': candidates,
         'requirements': REQUIREMENTS,
         'targets': {'2': 'Next unopened candle colour and its close range',
                     '6': 'Six-bar terminal direction and close range'},
         'scope': 'Paired prospective base-model calibration only. Not the live-conditioned or joint-trajectory heads. Endpoint ranges do not establish a reliable intrabar or multi-step path.',
         'execution_enabled': False, 'promotion_allowed': False}
    p['checksum'] = digest(p)
    with (directory / 'protocol.json').open('x', encoding='utf-8') as f:
        json.dump(p, f, indent=2, allow_nan=False)
    with closing(ledger(directory, p)):
        pass
    return p


def issue_reason(run, seq, p, candidate, captured):
    if seq <= p['cutoff_seq'] or run['issued_us'] <= p['registered_us']:
        return 'before_registration'
    if run['issued_us'] >= p['entry_window_end_us']:
        return 'outside_fixed_window'
    if candidate.get('status') != 'frozen_shadow_candidate':
        return 'insufficient_development'
    points = {x['step']: x for x in run['points']}
    if (run.get('model_version') != p['source_model'] or not run.get('context_selection')
            or run.get('first_unopened_step') != 2 or set((2, 6)) - points.keys()
            or points[2].get('candle_deadband') != 0):
        return 'different_target_or_implementation'
    for step in (2, 6):
        point = points[step]
        if (not point.get('unopened_at_issue') or run['issued_us'] >= point['start_us']
                or not probabilities(point.get('probabilities'))
                or not probabilities(point.get('candle_probabilities'))):
            return 'invalid_issue'
    if captured >= points[2]['start_us'] or run['issued_us'] > captured:
        return 'late_or_future_issue'
    if candidate['trained_through_us'] >= run['issued_us']:
        return 'training_after_issue'
    return None


def collect(directory, *, sample_clock=clock_sample, limit=200):
    p = load(directory); clock = sample_clock(); counts = Counter()
    with closing(ledger(directory, p)) as out, source(p['source_database']) as db:
        if p['cutoff_id'] is not None:
            anchor = db.execute('SELECT id FROM forecast_runs WHERE seq=?', (p['cutoff_seq'],)).fetchone()
            if not anchor or anchor[0] != p['cutoff_id']:
                raise ValueError('Production source ledger identity changed')
        cursor = int(out.execute("SELECT value FROM state WHERE key='source_seq'").fetchone()[0])
        rows = db.execute('SELECT seq,model_version,body FROM forecast_runs WHERE seq>? ORDER BY seq LIMIT ?', (cursor, limit)).fetchall()
        for seq, version, body in rows:
            cursor = seq
            if version != p['source_model']:
                counts['other_model'] += 1; continue
            run = json.loads(unpack_raw(body)); key = run['instrument'] + '/' + run['timeframe']
            if key not in p['candidates']:
                counts['unsupported_cohort'] += 1; continue
            candidate = p['candidates'][key]; captured = upper_now(clock)
            reason = issue_reason(run, seq, p, candidate, captured)
            if reason:
                counts[reason] += 1; continue
            shadow = apply(candidate, run, captured)
            if shadow['status'] != 'shadow_only':
                counts['unavailable_candidate'] += 1; continue
            record = {'run': run, 'source_seq': seq, 'shadow': shadow, 'clock': clock,
                      'calculated_us': upper_now(clock), 'protocol_checksum': p['checksum']}
            checksum = digest(record)
            with out:
                inserted = out.execute('INSERT OR IGNORE INTO predictions(run_id,body,checksum) VALUES(?,?,?)',
                                       (run['id'], canonical(record), checksum)).rowcount
            if not inserted:
                counts['already_recorded'] += 1
                continue
            # Timestamp after the prediction transaction commits. A stalled disk
            # write cannot masquerade as a prediction recorded before the open.
            sealed = upper_now(clock)
            with out:
                out.execute('INSERT OR IGNORE INTO seals VALUES(?,?,?)', (run['id'], sealed, checksum))
            counts['sealed' if sealed < next(x['start_us'] for x in run['points'] if x['step'] == 2) else 'late_seal'] += 1
        with out:
            out.execute("UPDATE state SET value=? WHERE key='source_seq'", (str(cursor),))
            for reason, count in counts.items():
                out.execute('INSERT INTO exclusions VALUES(?,?) ON CONFLICT(reason) DO UPDATE SET count=count+excluded.count', (reason, count))
    return dict(counts)


def interval_score(lower, upper, actual):
    return upper - lower + 10 * max(lower - actual, 0) + 10 * max(actual - upper, 0)


def score_record(record, target, step, captured):
    run = record['run']; point = next(x for x in run['points'] if x['step'] == step)
    if (target.get('run_id') != run['id'] or target.get('model_version') != run['model_version']
            or target.get('step') != step or target.get('status') != 'resolved'
            or target.get('observation_mode') != 'later_recorded_closed_candles'
            or len(target.get('scores', [])) != 1):
        return {'status': 'unknown', 'reason': 'nonprospective_or_invalid_target'}
    s = target['scores'][0]; received = s.get('received_us', 0)
    if (s.get('step') != step or not s.get('event_id')
            or not captured < point['start_us'] < point['end_us'] <= received <= target['scored_us']
            or s.get('actual') not in ('up', 'flat', 'down') or s.get('candle_actual') not in ('up', 'flat', 'down')
            or type(s.get('close')) not in (int, float) or not math.isfinite(s['close']) or s['close'] <= 0):
        return {'status': 'unknown', 'reason': 'target_receipt_or_label_invalid'}
    colour = step == 2; head = 'colour' if colour else 'direction'
    actual = s['candle_actual'] if colour else s['actual']
    raw = point['candle_probabilities'] if colour else point['probabilities']
    baseline = point['baseline_candle_probabilities'] if colour else point['baseline_probabilities']
    calibrated = record['shadow'][head]; path = record['shadow']['paths'][str(step)]
    raw_brier = mean_loss(raw, actual)
    recorded = s['candle_brier'] if colour else s['brier']
    if not math.isclose(raw_brier, recorded, rel_tol=1e-8, abs_tol=1e-8):
        return {'status': 'unknown', 'reason': 'source_score_mismatch'}
    result = {'status': 'resolved', 'run_id': run['id'], 'instrument': run['instrument'],
              'timeframe': run['timeframe'], 'step': step, 'origin_end_us': run['origin_end_us'],
              'target_end_us': point['end_us'], 'event_id': s['event_id'], 'received_us': received,
              'actual': actual, 'raw_brier': raw_brier, 'baseline_brier': mean_loss(baseline, actual),
              'calibrated_brier': mean_loss(calibrated, actual),
              'raw_correct': int(max(raw, key=raw.get) == actual),
              'baseline_correct': int(max(baseline, key=baseline.get) == actual),
              'calibrated_correct': int(max(calibrated, key=calibrated.get) == actual),
              'raw_mae': abs(point['close'] - s['close']),
              'calibrated_mae': abs(path['close'] - s['close']),
              'naive_mae': abs(run['reference_close'] - s['close']),
              'raw_coverage': int(point['lower'] <= s['close'] <= point['upper']),
              'calibrated_coverage': int(path['lower'] <= s['close'] <= path['upper']),
              'raw_interval_score': interval_score(point['lower'], point['upper'], s['close']),
              'calibrated_interval_score': interval_score(path['lower'], path['upper'], s['close'])}
    for name, (a, b) in {'brier_vs_raw': ('raw_brier', 'calibrated_brier'),
                         'brier_vs_baseline': ('baseline_brier', 'calibrated_brier'),
                         'accuracy_vs_raw': ('calibrated_correct', 'raw_correct'),
                         'accuracy_vs_baseline': ('calibrated_correct', 'baseline_correct'),
                         'mae_vs_raw': ('raw_mae', 'calibrated_mae'),
                         'mae_vs_naive': ('naive_mae', 'calibrated_mae'),
                         'interval_score_vs_raw': ('raw_interval_score', 'calibrated_interval_score')}.items():
        result[name] = result[a] - result[b]
    return result


def score(directory, *, limit=200):
    p = load(directory); counts = Counter()
    with closing(ledger(directory, p)) as out, source(p['source_database']) as db:
        cursor = int(out.execute("SELECT value FROM state WHERE key='score_seq'").fetchone()[0])
        rows = out.execute('SELECT p.seq,p.body,p.checksum,s.captured_us,s.checksum FROM predictions p JOIN seals s ON s.run_id=p.run_id WHERE p.seq>? ORDER BY p.seq LIMIT ?', (cursor, limit)).fetchall()
        for seq, body, checksum, captured, sealed_checksum in rows:
            record = json.loads(body); run = record['run']
            if digest(record) != checksum or sealed_checksum != checksum:
                raise ValueError('Frozen prediction integrity check failed')
            if captured >= next(x['start_us'] for x in run['points'] if x['step'] == 2):
                continue
            for step in (2, 6):
                if out.execute('SELECT 1 FROM outcomes WHERE run_id=? AND step=?', (run['id'], step)).fetchone():
                    continue
                target = db.execute('SELECT body FROM forecast_targets WHERE run_id=? AND step=?', (run['id'], step)).fetchone()
                if not target:
                    counts['pending'] += 1; continue
                target = json.loads(unpack_raw(target[0]))
                point = next(x for x in run['points'] if x['step'] == step)
                provenance = verified_target(db, run, point, target)
                result = (score_record(record, target, step, captured) if provenance else
                          {'status': 'unknown', 'reason': 'original_candle_or_label_mismatch'})
                if result['status'] == 'resolved': result['provenance'] = provenance
                with out:
                    out.execute('INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?)', (run['id'], step, result['status'], canonical(result)))
                counts[result['status']] += 1
        with out:
            out.execute("UPDATE state SET value=? WHERE key='score_seq'", (str(rows[-1][0]) if len(rows) == limit else '0',))
    return dict(counts)


METRICS = ('raw_brier', 'baseline_brier', 'calibrated_brier', 'raw_correct', 'baseline_correct',
           'calibrated_correct', 'raw_mae', 'calibrated_mae', 'naive_mae', 'raw_coverage',
           'calibrated_coverage', 'raw_interval_score', 'calibrated_interval_score',
           'brier_vs_raw', 'brier_vs_baseline', 'accuracy_vs_raw', 'accuracy_vs_baseline',
           'mae_vs_raw', 'mae_vs_naive', 'interval_score_vs_raw')


def bounds(days, metric, seed, requirements):
    if len(days) < requirements['minimum_utc_days']:
        return None
    blocks = list(days.values()); rng = random.Random(seed); means = []
    for _ in range(requirements['bootstrap_resamples']):
        selected = [blocks[rng.randrange(len(blocks))] for _ in blocks]
        means.append(sum(x[metric] for x in selected) / sum(x['n'] for x in selected))
    means.sort(); tail = max(0, int(len(means) * .025 / requirements['family_tests']) - 1)
    return [means[tail], means[-tail - 1]]


def report(directory, *, sample_clock=clock_sample):
    p = load(directory); clock = sample_clock(); now = upper_now(clock)
    groups = {}; denominator = Counter(); unknown = Counter()
    with closing(ledger(directory, p)) as db:
        for body, captured in db.execute('SELECT p.body,s.captured_us FROM predictions p JOIN seals s ON s.run_id=p.run_id'):
            r = json.loads(body); run = r['run']
            if captured >= next(x['start_us'] for x in run['points'] if x['step'] == 2):
                continue
            for step in (2, 6):
                key = run['instrument'] + '/' + run['timeframe'] + '/' + str(step)
                denominator[key] += 1
        for status, body in db.execute('SELECT status,body FROM outcomes'):
            r = json.loads(body)
            if status != 'resolved':
                unknown[r['reason']] += 1; continue
            key = r['instrument'] + '/' + r['timeframe'] + '/' + str(r['step'])
            g = groups.setdefault(key, {'n': 0, 'days': defaultdict(Counter), 'sums': Counter()})
            g['n'] += 1; day = r['origin_end_us'] // 86400_000_000
            g['days'][day]['n'] += 1
            for metric in METRICS:
                g['sums'][metric] += r[metric]; g['days'][day][metric] += r[metric]
        exclusions = dict(db.execute('SELECT reason,count FROM exclusions'))
        drafts = db.execute('SELECT COUNT(*) FROM predictions p WHERE NOT EXISTS(SELECT 1 FROM seals s WHERE s.run_id=p.run_id)').fetchone()[0]
    cohorts = []
    for candidate_key, c in p['candidates'].items():
        for step in (2, 6):
            key = candidate_key + '/' + str(step); g = groups.get(key)
            n = g['n'] if g else 0; total = denominator[key]; days = len(g['days']) if g else 0
            reasons = []; intervals = {}
            if c['status'] != 'frozen_shadow_candidate': reasons.append('Insufficient development observations for this asset/interval')
            if n < p['requirements']['minimum_resolved'] or days < p['requirements']['minimum_utc_days']: reasons.append('Insufficient prospective origins or independent calendar coverage')
            if not total or n / total < p['requirements']['minimum_resolution_coverage']: reasons.append('Resolved coverage below 95%')
            if now < p['entry_window_end_us']: reasons.append('Fixed observation window still open')
            if g and n >= p['requirements']['minimum_resolved']:
                for metric in METRICS[13:]:
                    intervals[metric] = bounds(g['days'], metric, digest([p['checksum'], key, metric]), p['requirements'])
                if any(v is None or v[0] <= 0 for v in intervals.values()): reasons.append('Adjusted paired bounds do not establish improvement on every declared endpoint metric')
            else:
                reasons.append('No established prospective improvement')
            cohorts.append({'cohort': key, 'sealed_predictions': total, 'resolved': n, 'utc_days': days,
                            'status': 'research_endpoint_gate_passed' if not reasons else 'not_established',
                            'reasons': reasons, 'metrics': {k: g['sums'][k] / n for k in METRICS} if n else {},
                            'adjusted_day_bounds': intervals})
    result = {'version': VERSION, 'created_us': now, 'protocol_checksum': p['checksum'],
              'cohorts': cohorts, 'exclusions': exclusions, 'unknown_outcome_reasons': dict(unknown),
              'unsealed_drafts': drafts, 'scope': p['scope'], 'execution_enabled': False,
              'promotion_allowed': False, 'reliable_full_path_established': False}
    result['checksum'] = digest(result)
    path = Path(directory) / 'report.json'; temporary = path.with_suffix('.new.json')
    temporary.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(path)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=DEFAULT)
    parser.add_argument('--database', type=Path, default=ROOT / 'data/observatory.sqlite3')
    parser.add_argument('--register', action='store_true')
    parser.add_argument('--watch-seconds', type=float, default=0)
    args = parser.parse_args()
    if args.register:
        p = register(args.root, args.database)
        print(json.dumps({'registered': True, 'checksum': p['checksum'], 'cohorts':
                          {k: v['status'] for k, v in p['candidates'].items()}}), flush=True)
        return
    until = time.monotonic() + args.watch_seconds; last_report = 0
    while True:
        try:
            captured = collect(args.root); scored = score(args.root)
            print(json.dumps({'capture': captured, 'score': scored}), flush=True)
            if time.monotonic() - last_report >= 60 or args.watch_seconds <= 0:
                r = report(args.root); last_report = time.monotonic()
                print(json.dumps({'report': str(args.root / 'report.json'),
                                  'resolved_endpoints': sum(c['resolved'] for c in r['cohorts']),
                                  'promotion_allowed': False}), flush=True)
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(json.dumps({'waiting_or_failed': str(exc)}), flush=True)
            if args.watch_seconds <= 0: raise
        if time.monotonic() >= until: break
        time.sleep(min(10, max(0, until - time.monotonic())))


if __name__ == '__main__':
    main()
