"""Reconstruct inspected targets and verify against archived native Delta candles.

Produces a new target dataset, not a fitted model or a qualification decision.
Does not inspect the reserved future test window or rewrite original results.
"""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, body):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(body, stream, indent=2, sort_keys=True, allow_nan=False)


def main():
    import numpy as np
    from gold_observatory import forecast_error_analysis as audit
    from gold_observatory import delta_research_targets as targets
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', default='data/forecast-research/reference-f93b1fcf6bf4f17e773b')
    parser.add_argument('--native', default='artifacts/forecast-native-target-audit-20261024')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    study, native_dir, output = map(Path, (args.study, args.native, args.output))
    if output.exists(): raise ValueError('Choose a new output directory')
    plan = audit.verify_study(study)
    with np.load(study / 'predictions.npz', allow_pickle=False) as saved:
        origins = saved['origins'].copy()
        old_labels = saved['targets'].copy()
        frozen = saved['frozen'].copy()
        baseline = saved['frequency'].copy()
    lower, upper = int(origins.min()) + 5*audit.MINUTE, int(origins.max()) + 10*audit.MINUTE
    allowed_end = int(datetime(2026, 10, 21, 8, tzinfo=timezone.utc).timestamp()*1e6)
    if lower < int(datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp()*1e6) or upper >= allowed_end:
        raise ValueError('Refuse data outside the previously inspected period')
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'protocol.json', dict(version=targets.VERSION, created_utc=datetime.now(timezone.utc).isoformat(),
        target_code_sha256=digest(targets.__file__), runner_sha256=digest(__file__),
        predictions_sha256=digest(study/'predictions.npz'), native_report_sha256=digest(native_dir/'report.json'),
        scope='Correct targets on previously examined history; no model fitting, selection or promotion',
        target_definitions={'body_sign_label':'Literal close versus own opening; equal is flat',
                            'one_tick_label':'Legacy comparison target; within +/-0.01 is flat'},
        restriction='Final revised candles, not a receipt-time replay; no untouched-window outcomes'))
    native_report = json.loads((native_dir/'report.json').read_text(encoding='utf-8'))
    native = {}
    for page in native_report['pages']:
        raw = gzip.decompress((native_dir/page['file']).read_bytes())
        if hashlib.sha256(raw).hexdigest() != page['uncompressed_sha256']:
            raise ValueError('Native source page changed')
        for row in json.loads(raw)['result']:
            stamp = int(row['time'])*1_000_000
            if lower <= stamp < upper:
                if stamp in native and native[stamp] != row: raise ValueError('Conflicting native candles')
                native[stamp] = row
    rows, sources = audit.read_history([p['path'] for p in plan['price_sources']], lower, upper)
    records, mismatches = [], []
    corrected, strict, openings_changed = [], [], 0
    for index, origin in enumerate(origins):
        start = int(origin) + 5*audit.MINUTE
        pos = int(np.searchsorted(rows['start_us'], start))
        window = rows[pos:pos+5]
        if not len(window) or int(window[0]['start_us']) != start: raise ValueError('Missing target minutes')
        rebuilt = targets.five_minute_target(window)
        venue = native.get(start)
        if venue is None: raise ValueError('Missing native target')
        differences = {key: {'rebuilt':str(rebuilt[key]), 'native':str(venue[key])}
                       for key in ('open','high','low','close','volume')
                       if abs(rebuilt[key]-Decimal(str(venue[key]))) > Decimal('.000001')}
        if differences: mismatches.append(dict(start_us=start, fields=differences))
        expected = targets.colour(venue['open'],venue['close'],'.01')
        if rebuilt['one_tick_label'] != expected: raise ValueError('Reconstructed label disagrees with native label')
        corrected.append(expected)
        strict.append(targets.colour(venue['open'],venue['close']))
        changed_open = Decimal(str(window[0]['open'])) != rebuilt['open']
        openings_changed += int(changed_open)
        records.append(dict(origin_us=int(origin), checkpoint_us=int(origin)+4*audit.MINUTE,
            target_open_us=start, target_close_us=start+5*audit.MINUTE,
            **{key:str(rebuilt[key]) for key in ('open','high','low','close','volume')},
            traded_minutes=rebuilt['traded_minutes'], legacy_label=int(old_labels[index]),
            one_tick_label=expected, body_sign_label=strict[-1], opening_corrected=changed_open))
    if mismatches:
        write_json(output/'mismatches.json', mismatches)
        raise ValueError('Native OHLCV parity failed; corrected targets were not published')
    with (output/'targets.csv').open('x',newline='',encoding='utf-8') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(records[0])); writer.writeheader(); writer.writerows(records)
    y = np.array(corrected)
    report = dict(version=targets.VERSION, created_utc=datetime.now(timezone.utc).isoformat(),
        count=len(records), native_ohlcv_mismatches=0, corrected_openings=openings_changed,
        changed_labels_vs_legacy=int((y!=old_labels).sum()), sources=sources,
        target_file_sha256=digest(output/'targets.csv'),
        unchanged_predictions_with_corrected_one_tick_targets=audit.metrics(frozen,y,baseline),
        literal_body_sign_class_counts=np.bincount(np.array(strict),minlength=3).tolist(),
        legacy_band_differs_from_literal_colour=int((y!=np.array(strict)).sum()),
        limitation='Unchanged old-model predictions scored on corrected final-revision labels. Not a trained improvement, independent test or reliability claim.',
        next_step='Use corrected targets in a separately versioned training/calibration study, then freeze before testing unseen outcomes.')
    audit.verify_study(study)
    write_json(output/'report.json', report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('sources','unchanged_predictions_with_corrected_one_tick_targets')},indent=2))
    print(json.dumps(report['unchanged_predictions_with_corrected_one_tick_targets']))


if __name__ == '__main__': main()
