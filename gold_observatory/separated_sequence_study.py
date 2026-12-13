"""Correct the UTC-boundary grid overlap in sequence v1 without retuning it."""
import argparse
import gc
import hashlib
import json
import os
from importlib.metadata import version
from pathlib import Path
from . import sequence_forecast_study as base
from .models import canonical, now_us

CONFIG = {**base.CONFIG, 'version': 'sequence-colour-close-grid-v2',
    'origin_sampling': 'Original day-rotated third-parent grid, greedily exclude origins less than ten minutes after the last retained origin; selection uses timestamps only',
    'correction': 'V1 had five six-minute grid overlaps at UTC boundaries in its final test. Retain v1 artifacts; change only input/target sampling, never tune to scores.'}


def read_sources_bounded(paths):
    """Read the same ordered caches without three full-array sort/copy buffers."""
    import itertools
    import sqlite3
    import numpy as np
    names = ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume')
    dtype = [(n, 'i8' if n.endswith('_us') else 'f8') for n in names]
    connections = []; audits = []
    try:
        counts = []
        for path in paths:
            db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True, timeout=5)
            connections.append(db); db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
            counts.append(db.execute("SELECT count(*) FROM candles WHERE instrument='delta:PAXGUSD' AND frame='1m'").fetchone()[0])
        result = np.empty(sum(counts), dtype=dtype); offset = 0
        for path, db, count in zip(paths, connections, counts):
            cursor = db.execute("SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument='delta:PAXGUSD' AND frame='1m' ORDER BY start_s")
            start = offset; digest = hashlib.sha256()
            while True:
                batch = list(itertools.islice(cursor, 1024))
                if not batch: break
                arr = np.fromiter(((s*1_000_000, s*1_000_000+base.MINUTE, o, h, l, c,
                    float('nan') if v is None else v) for s, o, h, l, c, v in batch), dtype=dtype, count=len(batch))
                result[offset:offset+len(arr)] = arr; offset += len(arr); digest.update(arr.tobytes())
            if offset-start != count: raise ValueError('Cache changed inside read snapshot')
            audits.append(dict(path=str(Path(path)), rows=count, source_sha256=digest.hexdigest(),
                first_us=int(result['start_us'][start]) if count else None,
                last_us=int(result['end_us'][offset-1]) if count else None))
        if len(result) < 250 or (np.diff(result['start_us']) <= 0).any():
            raise ValueError('Require nonoverlapping caches supplied in chronological order')
        return result, audits
    finally:
        for db in connections: db.close()


def separated_mask(origins):
    import numpy as np
    keep = np.zeros(len(origins), dtype=bool); last = None
    for i, origin in enumerate(origins):
        if last is None or origin-last >= 2*base.PARENT:
            keep[i] = True; last = int(origin)
    return keep


def dataset(rows):
    data = base.dataset(rows)
    keep = separated_mask(data['origins'])
    result = {k: v[keep] for k, v in data.items() if k not in ('parts', 'rejected')}
    result['parts'] = base.partitions(result['origins'], result['origins']+2*base.PARENT)
    result['rejected'] = data['rejected']
    result['overlapping_origins_removed'] = int((~keep).sum())
    return result


def main():
    import numpy as np
    import psutil
    from threadpoolctl import threadpool_limits
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--register-only', action='store_true')
    args = parser.parse_args()
    if os.name == 'nt': psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    base.resources()
    rows, sources = read_sources_bounded(base.PATHS)
    rows = rows[:np.searchsorted(rows['end_us'], base.iso_us(CONFIG['test_end']), side='right')]
    protected = {n: hashlib.sha256((base.ROOT/n).read_bytes()).hexdigest() for n in base.PROTECTED}
    names = ('separated_sequence_study.py', 'sequence_forecast_study.py', 'advanced_minute_study.py',
        'advanced_minute_features.py', 'historical_direction.py', 'price_range_study.py',
        'forecast_study.py', 'minute_comparison.py')
    plan = dict(config=CONFIG, sources=sources, protected_manifests=protected,
        source_fingerprints={n: hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names},
        dependencies={n: version(n) for n in ('numpy', 'xgboost', 'scikit-learn')})
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = base.ROOT/('sequence-'+identifier); directory.mkdir(parents=True, exist_ok=True)
    path = directory/'plan.json'
    if path.exists():
        old = json.loads(path.read_text()); old.pop('registered_us')
        if old != plan: raise ValueError('Corrected protocol changed')
    else:
        with path.open('x', encoding='utf-8') as f: f.write(canonical({**plan, 'registered_us': now_us()}))
    print(canonical(dict(stage='registered', study_id=identifier, directory=str(directory))), flush=True)
    if args.register_only: return
    if any((directory/n).exists() for n in ('report.json', 'aggregate_control.json', 'sequence.json', 'close-grid.json')):
        raise ValueError('Do not overwrite fitted experiments')
    with threadpool_limits(limits=1):
        data = dataset(rows); del rows; gc.collect()
        removed = data['overlapping_origins_removed']
        print(canonical(dict(stage='dataset', counts={k: len(v) for k, v in data['parts'].items()}, overlaps_removed=removed)), flush=True)
        report, arrays, calibration = base.evaluate(data, directory)
    np.savez_compressed(directory/'predictions.npz', **arrays)
    (directory/'calibration.json').write_text(canonical(calibration), encoding='utf-8')
    report.update(study_id=identifier, config=CONFIG, overlapping_origins_removed=removed,
        artifact_hashes={n: hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in
            ('aggregate_control.json', 'sequence.json', 'close-grid.json', 'predictions.npz', 'calibration.json')},
        protected_manifests_unchanged=all(hashlib.sha256((base.ROOT/n).read_bytes()).hexdigest() == h for n, h in protected.items()))
    with (directory/'report.json').open('x', encoding='utf-8') as f: f.write(canonical(report))
    print(canonical(dict(stage='complete', study_id=identifier, direction=report['direction'], path=report['path'])), flush=True)


if __name__ == '__main__': main()
