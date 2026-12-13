"""Inspect frozen historical forecast errors without training or serving changes."""
import os
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def write_json(path, obj):
    with path.open('x', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, sort_keys=True, allow_nan=False)


def main():
    import numpy as np
    import psutil
    from gold_observatory import forecast_error_analysis as audit
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', default='data/forecast-research/reference-f93b1fcf6bf4f17e773b')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    directory, output = Path(args.study), Path(args.output)
    if output.exists():
        raise ValueError('Preserve earlier audits; choose a new output directory')
    if os.name == 'nt':
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if psutil.virtual_memory().available < 256 * 1024**2:
        raise MemoryError('Need 256 MiB free for this bounded audit')
    plan = audit.verify_study(directory)
    code = Path(audit.__file__)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'protocol.json', dict(policy=audit.POLICY,
        created_utc=datetime.now(timezone.utc).isoformat(), study=str(directory),
        code_sha256=hashlib.sha256(code.read_bytes()).hexdigest(),
        runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        predictions_sha256=hashlib.sha256((directory / 'predictions.npz').read_bytes()).hexdigest(),
        prior_exposure='45.76% and aggregate flat/boundary diagnostics previously inspected; no confirmation claim'))
    with np.load(directory / 'predictions.npz', allow_pickle=False) as f:
        saved = {k: f[k] for k in f.files}
    end_us = int(saved['origins'].max()) + 10 * audit.MINUTE
    allowed_end = int(datetime.fromisoformat(plan['config']['test_end'].replace('Z', '+00:00')).timestamp() * 1_000_000)
    if end_us >= allowed_end:
        raise ValueError('Refuse to read beyond registered historical boundary')
    paths = [entry['path'] for entry in plan['price_sources']]
    rows, sources = audit.read_history(paths, int(saved['origins'].min()) - 240 * audit.MINUTE, end_us)
    ids = np.searchsorted(rows['start_us'], saved['origins'])
    actual = rows['close'][ids[:, None] + np.arange(4, 10)]
    if not np.array_equal(actual, saved['actual_path']):
        raise ValueError('Frozen price paths changed')
    report, contexts, target_rows = audit.analyse(saved, rows)
    report.update(study=str(directory), source_ranges=sources,
                  created_utc=datetime.now(timezone.utc).isoformat(),
                  peak_process_memory_mb=round(psutil.Process().memory_info().peak_wset / 1024**2, 1) if os.name == 'nt' else None,
                  frozen_artifacts_and_live_manifests_verified=True)
    audit.verify_study(directory)
    write_json(output / 'report.json', report)
    exported = []
    for i, record in enumerate(target_rows):
        p = saved['frozen'][i]
        exported.append({**record, **contexts[i], 'prediction':audit.NAMES[int(p.argmax())],
            'p_red':float(p[0]), 'p_flat':float(p[1]), 'p_green':float(p[2]),
            'correct_recorded_label':int(p.argmax()) == int(saved['targets'][i])})
    with (output / 'origin-diagnostics.csv').open('x', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(exported[0]))
        writer.writeheader(); writer.writerows(exported)
    def pct(x): return '—' if x is None else f'{x * 100:.2f}%'
    lines = ['# Forecast error analysis', '',
        '**Descriptive research. No model was trained or promoted; reliable direction remains unestablished.**', '',
        'These are the same 1,779 historical targets already examined. All subgroup comparisons are exploratory.', '',
        '| Model | Correct | Accuracy | Baseline on same cases |', '|---|---:|---:|---:|']
    for name, m in report['models'].items():
        lines.append(f"| {name} | {m['correct']}/{m['count']} | {pct(m['accuracy'])} | {pct(m['baseline_accuracy'])} |")
    current = report['models']['frozen']
    interval = current['overall_gain_day_block_interval_95']
    lines += ['', f"Current model advantage over the prior-frequency baseline: {current['accuracy_gain'] * 100:.2f} percentage points. "
        f"Exploratory 95% seven-day-block interval: {interval[0] * 100:.2f} to {interval[1] * 100:.2f} points.", '',
        '## Label and timing audit', '',
        f"Recorded flat candles: {report['label_audit']['flat_count']}; exact equal open/close: {report['label_audit']['exact_equal']}. "
        f"Only {report['label_audit']['flat_with_zero_volume']} had zero volume in all five minutes; "
        f"{report['label_audit']['flat_with_nonconstant_minutes']} had nonconstant minute prices.", '',
        f"Exact decimal comparison changes {len(report['label_audit']['decimal_boundary_mismatches'])} labels at the one-tick boundary. "
        f"With the unchanged model predictions, accuracy becomes {pct(current['exact_decimal_sensitivity']['accuracy'])}. "
        'This is a label sensitivity check, not a new model result. Original study files remain intact.', '',
        'The checkpoint is four minutes into the preceding candle; the target opens one minute later and closes six minutes later. '
        'All input context ends by the checkpoint. Cache receipt times show final revisions, so this is not a replay of information actually received at each historical checkpoint.', '',
        '## Current-model errors by known context', '',
        'Groups are fixed in protocol.json. Volume is a participation proxy, not measured book liquidity. '
        'Group scores must not be used to claim a selected policy is validated.', '',
        '| Known condition | Count | Model accuracy | Same-case baseline | Gain, percentage points |',
        '|---|---:|---:|---:|---:|']
    for key, m in current['subgroups'].items():
        if m['count']:
            lines.append(f"| {key} | {m['count']} | {pct(m['accuracy'])} | {pct(m['baseline_accuracy'])} | {m['accuracy_gain'] * 100:+.2f} |")
    lines += ['', '## Fixed confidence thresholds', '',
        'Every row includes all non-flat predictions meeting its threshold, including mistakes. No best threshold is selected.', '',
        '| Threshold | Calls | Coverage | Accuracy | Same-case baseline |', '|---|---:|---:|---:|---:|']
    for m in current['selective']:
        lines.append(f"| {m['threshold']:.0%} | {m['count']} | {pct(m['coverage'])} | {pct(m['accuracy'])} | {pct(m['baseline_accuracy'])} |")
    lines += ['', '## Six-minute close paths', '',
        '| Model | Central MAE | Band width | Whole six-close coverage |', '|---|---:|---:|---:|']
    for name, m in report['paths'].items():
        lines.append(f"| {name} | {m['central_mae']:.4f} | {m['mean_band_width']:.4f} | {pct(m['whole_six_close_coverage'])} |")
    lines += ['', 'Coverage concerns six minute closes, not every price movement between them. It does not demonstrate an accurate central path.', '',
        'Reproduction: `.tools/forecast-research/Scripts/python.exe scripts/analyse_forecast_errors.py --output artifacts/forecast-error-analysis-NEW`', '',
        'Detailed class confusion, confidence bins, daily scores, label differences and source fingerprints are in report.json. '
        'Origin diagnostics retain the correct and incorrect predictions; no target is silently removed.', '']
    with (output / 'REPORT.md').open('x', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(json.dumps(dict(output=str(output), targets=report['targets'], accuracy=current['accuracy'],
        exact_decimal_accuracy=current['exact_decimal_sensitivity']['accuracy'],
        baseline=current['baseline_accuracy'], gain_interval=interval,
        boundary_mismatches=len(report['label_audit']['decimal_boundary_mismatches']),
        peak_memory_mb=report['peak_process_memory_mb'], published=False)))


if __name__ == '__main__': main()
