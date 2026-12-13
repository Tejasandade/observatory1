"""Archive and independently verify the small prospective calibration study.

The verifier uses the Python standard library and archived inputs only. This is
research-evidence recovery, not a backup of Candlex's market/account databases.
"""
import argparse
import gzip
import hashlib
import json
import math
import sqlite3
import tempfile
import zipfile
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def equal(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def verify(archive):
    """Restore into a temporary directory; do not open the production journal."""
    verified = 0
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read('SHA256.json'))
        if sum(i.file_size for i in z.infolist()) > 128 * 1024 * 1024:
            raise ValueError('Research archive exceeds verification memory budget')
        for name, checksum in manifest.items():
            if hashlib.sha256(z.read(name)).hexdigest() != checksum:
                raise ValueError('Archive member checksum mismatch: ' + name)
        p = json.loads(z.read('protocol.json'))
        if digest({k: v for k, v in p.items() if k != 'checksum'}) != p['checksum']:
            raise ValueError('Invalid archived protocol')
        for name, checksum in p['code_hashes'].items():
            text = z.read('code/' + name).decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
            if digest(text) != checksum:
                raise ValueError('Frozen code mismatch')
        for name, checksum in p['development_files'].items():
            if digest(json.loads(gzip.decompress(z.read(name)))) != checksum:
                raise ValueError('Development-input checksum mismatch')
        evidence = json.loads(gzip.decompress(z.read('evidence.json.gz')))
        with tempfile.TemporaryDirectory(prefix='calibration-restore-') as temp:
            snapshot = Path(temp) / 'shadow.sqlite3'
            snapshot.write_bytes(z.read('shadow.sqlite3'))
            db = sqlite3.connect(snapshot)
            try:
                if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise ValueError('Restored study database failed quick_check')
                binding = db.execute("SELECT value FROM state WHERE key='protocol'").fetchone()
                if not binding or binding[0] != p['checksum']:
                    raise ValueError('Restored ledger/protocol mismatch')
                for run_id, step, body in db.execute("SELECT run_id,step,body FROM outcomes WHERE status='resolved'"):
                    key = run_id + '/' + str(step); original = json.loads(body)
                    source = evidence[key]; event = source['event']; target = source['target']
                    raw, checksum, captured, sealed_checksum = db.execute('''
                        SELECT p.body,p.checksum,s.captured_us,s.checksum FROM predictions p
                        JOIN seals s USING(run_id) WHERE p.run_id=?''', (run_id,)).fetchone()
                    record = json.loads(raw); run = record['run']; shadow = record['shadow']
                    point = next(x for x in run['points'] if x['step'] == step)
                    if (digest(record) != checksum or sealed_checksum != checksum
                            or record['protocol_checksum'] != p['checksum']
                            or record['source_seq'] <= p['cutoff_seq'] or run['issued_us'] <= p['registered_us']
                            or captured >= next(x['start_us'] for x in run['points'] if x['step'] == 2)):
                        raise ValueError('Prediction was altered or not sealed before its target opened')
                    candidate = p['candidates'][run['instrument'] + '/' + run['timeframe']]
                    if candidate['trained_through_us'] >= run['issued_us']:
                        raise ValueError('Training labels postdate the forecast issue')
                    b = event['payload']; s = target['scores'][0]
                    provenance = original['provenance']
                    if (digest(event) != provenance['event_checksum'] or digest(target) != provenance['outcome_checksum']
                            or target['run_id'] != run_id or target['step'] != step or s['step'] != step
                            or target['status'] != 'resolved' or target['observation_mode'] != 'later_recorded_closed_candles'
                            or event['instrument'] != run['instrument'] or b['timeframe'] != run['timeframe']
                            or not b['complete'] or b['start_us'] != point['start_us'] or b['end_us'] != point['end_us']
                            or not point['end_us'] <= event['received_us'] == s['received_us'] <= target['scored_us']
                            or b['close'] != s['close']):
                        raise ValueError('Original target evidence mismatch')
                    # Recompute the candidate directly from its frozen weights;
                    # do not trust the saved calibrated probabilities or scores.
                    name = 'colour' if step == 2 else 'direction'; h = candidate['heads'][name]
                    raw_p = point['candle_probabilities'] if step == 2 else point['probabilities']
                    base = point['baseline_candle_probabilities'] if step == 2 else point['baseline_probabilities']
                    calibrated = {k: h['weight'] * raw_p[k] + (1 - h['weight']) * h['prior'][k] for k in ('up', 'flat', 'down')}
                    if not equal(calibrated, shadow[name]):
                        raise ValueError('Stored candidate probabilities do not match frozen weights')
                    classify = lambda x, band: 'up' if x > band else 'down' if x < -band else 'flat'
                    actual = (classify(b['close'] - b['open'], 0) if step == 2 else
                              classify(b['close'] - run['reference_close'], point.get('direction_deadband', run['tick_size'])))
                    if actual != original['actual']:
                        raise ValueError('Actual direction label mismatch')
                    for prefix, probs in (('raw', raw_p), ('baseline', base), ('calibrated', calibrated)):
                        loss = sum((probs[k] - int(k == actual)) ** 2 for k in ('up', 'flat', 'down'))
                        # The frozen ledger serializes keys canonically. Keep
                        # its deterministic tie order when recomputing hits.
                        correct = int(max(sorted(probs), key=probs.get) == actual)
                        if not equal(loss, original[prefix + '_brier']) or correct != original[prefix + '_correct']:
                            raise ValueError('Independent probability score mismatch')
                    params = candidate['paths'][str(step)]
                    centre = run['reference_close'] + params['weight'] * (point['close'] - run['reference_close'])
                    path = {k: max(1e-8, centre + run['scale'] * params[v]) for k, v in
                            (('close', 'bias'), ('lower', 'lower_residual'), ('upper', 'upper_residual'))}
                    if not equal(path, shadow['paths'][str(step)]):
                        raise ValueError('Candidate range does not match frozen weights')
                    for prefix, values in (('raw', point), ('calibrated', path)):
                        loss = abs(values['close'] - b['close'])
                        coverage = int(values['lower'] <= b['close'] <= values['upper'])
                        interval = values['upper'] - values['lower'] + 10 * max(values['lower'] - b['close'], 0) + 10 * max(b['close'] - values['upper'], 0)
                        if (not equal(loss, original[prefix + '_mae']) or coverage != original[prefix + '_coverage']
                                or not equal(interval, original[prefix + '_interval_score'])):
                            raise ValueError('Independent range score mismatch')
                    if not equal(abs(run['reference_close'] - b['close']), original['naive_mae']):
                        raise ValueError('Naive price baseline mismatch')
                    for metric, (a, other) in {
                            'brier_vs_raw': ('raw_brier', 'calibrated_brier'),
                            'brier_vs_baseline': ('baseline_brier', 'calibrated_brier'),
                            'accuracy_vs_raw': ('calibrated_correct', 'raw_correct'),
                            'accuracy_vs_baseline': ('calibrated_correct', 'baseline_correct'),
                            'mae_vs_raw': ('raw_mae', 'calibrated_mae'),
                            'mae_vs_naive': ('naive_mae', 'calibrated_mae'),
                            'interval_score_vs_raw': ('raw_interval_score', 'calibrated_interval_score')}.items():
                        if not equal(original[a] - original[other], original[metric]):
                            raise ValueError('Paired improvement score mismatch')
                    verified += 1
            finally:
                db.close()
    if not verified:
        raise ValueError('No resolved prospective outcomes to verify')
    return {'verified': True, 'resolved_endpoints_verified': verified,
            'protocol_checksum': p['checksum'], 'production_database_opened_by_verifier': False,
            'full_candlex_database_backup': False}


def create(directory, destination):
    from gold_observatory.forecast_calibration_shadow import load, source
    from gold_observatory.storage_health import unpack_raw
    directory = Path(directory); destination = Path(destination); p = load(directory)
    if destination.exists():
        raise ValueError('Evidence archives are immutable; use a new timestamped destination')
    evidence = {}; files = {}
    with tempfile.TemporaryDirectory(prefix='calibration-snapshot-') as temp:
        snapshot = Path(temp) / 'shadow.sqlite3'
        reader = sqlite3.connect((directory / 'shadow.sqlite3').resolve().as_uri() + '?mode=ro', uri=True)
        copied = sqlite3.connect(snapshot)
        try:
            reader.backup(copied)
        finally:
            reader.close(); copied.close()
        db = sqlite3.connect(snapshot)
        try:
            with source(p['source_database']) as live:
                for run_id, step, body in db.execute("SELECT run_id,step,body FROM outcomes WHERE status='resolved'"):
                    result = json.loads(body)
                    target = live.execute('SELECT body FROM forecast_targets WHERE run_id=? AND step=?', (run_id, step)).fetchone()
                    event = live.execute('SELECT body FROM events WHERE id=?', (result['event_id'],)).fetchone()
                    if not target or not event:
                        raise ValueError('Original candle evidence is unavailable; archive is incomplete')
                    evidence[run_id + '/' + str(step)] = {'target': json.loads(unpack_raw(target[0])), 'event': json.loads(unpack_raw(event[0]))}
        finally:
            db.close()
        files['shadow.sqlite3'] = snapshot.read_bytes()
    files['protocol.json'] = (directory / 'protocol.json').read_bytes()
    files['evidence.json.gz'] = gzip.compress(canonical(evidence).encode(), mtime=0)
    for name in p['development_files']:
        files[name] = (directory / name).read_bytes()
    package = Path(__file__).resolve().parents[1] / 'gold_observatory'
    for name in p['code_hashes']:
        files['code/' + name] = (package / name).read_bytes()
    files['verify_calibration_archive.py'] = Path(__file__).read_bytes()
    files['README.txt'] = ("Verify with standard-library Python only:\n"
                         "python verify_calibration_archive.py --verify PATH_TO_THIS_ZIP\n"
                         "The verifier never opens the live market/account databases.\n"
                         "This restores research evidence only; it is not a full Candlex backup.\n").encode()
    manifest = {name: hashlib.sha256(body).hexdigest() for name, body in files.items()}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, body in files.items(): z.writestr(name, body)
        z.writestr('SHA256.json', json.dumps(manifest, indent=2))
    proof = verify(destination)
    proof['archive_sha256'] = hashlib.sha256(destination.read_bytes()).hexdigest()
    proof['archive_bytes'] = destination.stat().st_size
    destination.with_suffix('.verified.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.verify:
        result = verify(args.verify)
    elif args.study and args.output:
        # Direct-script execution needs the repository import root only while
        # creating an archive. The standalone verifier needs no project imports.
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        result = create(args.study, args.output)
    else:
        parser.error('Use --verify ARCHIVE or --study DIRECTORY --output ARCHIVE')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
