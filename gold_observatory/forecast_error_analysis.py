"""Descriptive diagnostics for frozen forecasts; no fitting or model promotion.

Subgroups are hypotheses on previously inspected history, never evidence for a
selected trading policy. Target-derived diagnostics cannot become input filters.
"""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3

import numpy as np

MINUTE = 60_000_000
DAY = 86_400_000_000
NAMES = ('red', 'flat', 'green')
POLICY = dict(
    version='frozen-forecast-error-analysis-v1',
    scope='Previously inspected reference-study origins only; descriptive, not confirmation',
    selection_thresholds=[.50, .55, .60, .65, .70],
    calibration_edges=[0., .4, .45, .5, .55, .6, .7, 1.000001],
    volatility_ratio_edges=[.75, 1.25],
    efficiency_edges=[.25, .60],
    relative_volume_edges=[.5, 1.5],
    utc_hour_edges=[0, 6, 12, 18, 24],
    inference='Only overall paired day-block intervals; no subgroup selection or promotion',
    labels='Preserve recorded labels; exact-decimal one-tick labels are a separate sensitivity check',
    evidence='No fitted model, no new reliable-direction or reliable-path claim',
)


def exact_colour(opening, close, tick='.01'):
    """Compare original price operands, not an already rounded float difference."""
    delta = Decimal(str(close)) - Decimal(str(opening))
    band = Decimal(str(tick))
    if not delta.is_finite() or not band.is_finite() or band <= 0:
        raise ValueError('Require finite prices and positive tick')
    return 2 if delta > band else 0 if delta < -band else 1


def paired_day_interval(gains, origins, repetitions=2000):
    """95% moving seven-day block bootstrap; exploratory, not an iid bar CI."""
    gains = np.asarray(gains, dtype=float)
    origins = np.asarray(origins, dtype=np.int64)
    if not len(gains) or len(gains) != len(origins):
        raise ValueError('Require aligned, nonempty arrays')
    days = origins // DAY
    keys = np.arange(days.min(), days.max() + 1)
    if len(np.unique(days)) < 7:
        return None
    sums = np.array([gains[days == d].sum() for d in keys])
    counts = np.array([(days == d).sum() for d in keys])
    rng = np.random.default_rng(23)
    samples = []
    for _ in range(repetitions):
        starts = rng.integers(0, len(keys), size=(len(keys) + 6) // 7)
        ids = ((starts[:, None] + np.arange(7)) % len(keys)).ravel()[:len(keys)]
        count = counts[ids].sum()
        if count:
            samples.append(sums[ids].sum() / count)
    return np.quantile(samples, [.025, .975]).tolist() if samples else None


def metrics(probabilities, targets, baseline, mask=None):
    p = np.asarray(probabilities)
    y = np.asarray(targets)
    b = np.asarray(baseline)
    if p.shape != (len(y), 3) or b.shape != p.shape:
        raise ValueError('Require three aligned classes')
    if not np.isfinite(p).all() or (p < 0).any() or not np.allclose(p.sum(axis=1), 1):
        raise ValueError('Invalid probabilities')
    if not np.isin(y, [0, 1, 2]).all():
        raise ValueError('Invalid target')
    chosen = np.ones(len(y), dtype=bool) if mask is None else np.asarray(mask, dtype=bool)
    n = int(chosen.sum())
    if not n:
        return dict(count=0, coverage=0., accuracy=None, baseline_accuracy=None,
                    accuracy_gain=None, correct=0)
    pred = p[chosen].argmax(axis=1)
    truth = y[chosen]
    correct = int((pred == truth).sum())
    base = float((b[chosen].argmax(axis=1) == truth).mean())
    matrix = np.zeros((3, 3), dtype=int)
    np.add.at(matrix, (truth, pred), 1)
    return dict(count=n, coverage=n / len(y), correct=correct, accuracy=correct / n,
                baseline_accuracy=base, accuracy_gain=correct / n - base,
                brier=float(((p[chosen] - np.eye(3)[truth]) ** 2).sum(axis=1).mean()),
                mean_confidence=float(p[chosen].max(axis=1).mean()),
                truth_counts=np.bincount(truth, minlength=3).tolist(),
                prediction_counts=np.bincount(pred, minlength=3).tolist(),
                confusion_truth_rows_prediction_columns=matrix.tolist(),
                recall=[float(matrix[i, i] / matrix[i].sum()) if matrix[i].sum() else None for i in range(3)])


def causal_context(known):
    """Only a 240-minute history plus four complete prefix minutes may enter."""
    if len(known) != 244 or (np.diff(known['start_us']) != MINUTE).any():
        raise ValueError('Require exactly 244 consecutive known minutes')
    if (known['end_us'] - known['start_us'] != MINUTE).any():
        raise ValueError('Invalid minute duration')
    context = known[:240]
    changes = np.diff(context['close'])
    rms = lambda x: float(np.sqrt(np.mean(x * x)))
    short, long = rms(changes[-60:]), rms(changes)
    vol_ratio = short / long if long else 0.
    closes = np.r_[context['open'][-60], context['close'][-60:]]
    distance = float(np.abs(np.diff(closes)).sum())
    efficiency = abs(float(closes[-1] - closes[0])) / distance if distance else 0.
    volume = context['volume'][-60:]
    valid_volume = bool(np.isfinite(volume).all() and (volume >= 0).all())
    mean = float(volume.mean()) if valid_volume else 0.
    relative = float(volume[-5:].mean() / mean) if mean > 0 else None
    return dict(volatility_ratio_60_240=vol_ratio, efficiency_60=efficiency,
                relative_volume_5_60=relative,
                mean_volume_60=mean if valid_volume else None,
                prefix_colour=exact_colour(known['open'][240], known['close'][-1]),
                cutoff_us=int(known['end_us'][-1]))


def read_history(paths, lower_us, upper_us):
    """Small indexed, read-only ranges; never read reserved later targets."""
    dtype = [(k, 'i8' if k.endswith('_us') else 'f8') for k in
             ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume', 'received_us')]
    chunks, metadata = [], []
    for path in paths:
        db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=.5)
        try:
            db.execute('PRAGMA query_only=ON')
            cursor = db.execute("SELECT start_s,open,high,low,close,volume,received_us FROM candles "
                                "WHERE instrument='delta:PAXGUSD' AND frame='1m' "
                                "AND start_s>=? AND start_s<? ORDER BY start_s",
                                (int(lower_us // 1_000_000), int(upper_us // 1_000_000)))
            rows = np.fromiter(((s * 1_000_000, (s + 60) * 1_000_000, o, h, l, c,
                                np.nan if v is None else v, r) for s, o, h, l, c, v, r in cursor), dtype=dtype)
        finally:
            db.close()
        chunks.append(rows)
        metadata.append(dict(path=str(path), rows=len(rows), sha256=hashlib.sha256(rows.tobytes()).hexdigest()))
    rows = np.concatenate(chunks)
    if not len(rows) or (np.diff(rows['start_us']) <= 0).any():
        raise ValueError('Sources must be chronological and nonoverlapping')
    return rows, metadata


def reconstruct(rows, origins, targets):
    positions = np.searchsorted(rows['start_us'], origins)
    contexts, audits = [], []
    exact = []
    for i, pos in enumerate(positions):
        if pos < 240 or pos + 9 >= len(rows) or rows['start_us'][pos] != origins[i]:
            raise ValueError('Missing target context')
        block = rows[pos - 240:pos + 10]
        if (np.diff(block['start_us']) != MINUTE).any():
            raise ValueError('Input or target gap')
        known = block[:244]
        context = causal_context(known)
        future = block[245:250]
        change = float(future['close'][-1] - future['open'][0])
        legacy = 2 if change > .01 else 0 if change < -.01 else 1
        if legacy != int(targets[i]):
            raise ValueError('Saved target does not reconstruct')
        actual = exact_colour(future['open'][0], future['close'][-1])
        exact.append(actual)
        zero = bool(np.isfinite(future['volume']).all() and (future['volume'] == 0).all())
        contexts.append(context)
        audits.append(dict(origin_us=int(origins[i]), checkpoint_us=context['cutoff_us'],
            target_open_us=int(future['start_us'][0]), target_close_us=int(future['end_us'][-1]),
            legacy_label=legacy, exact_decimal_label=actual, opening=float(future['open'][0]),
            close=float(future['close'][-1]), body=change,
            range=float(future['high'].max() - future['low'].min()), zero_volume=zero,
            constant_minutes=bool((future['high'] == future['low']).all()),
            total_volume=float(future['volume'].sum()) if np.isfinite(future['volume']).all() else None,
            exact_equal=bool(future['close'][-1] == future['open'][0]),
            inputs_received_after_checkpoint=int((known['received_us'] > context['cutoff_us']).sum())))
    return contexts, audits, np.array(exact, dtype=np.int8)


def masks_for_context(contexts, origins):
    # These masks only inspect observations available by the historical checkpoint.
    result = {}
    for name, key, edges, labels in (
        ('volatility', 'volatility_ratio_60_240', POLICY['volatility_ratio_edges'], ('falling', 'typical', 'rising')),
        ('trend_efficiency', 'efficiency_60', POLICY['efficiency_edges'], ('choppy', 'mixed', 'directional')),
        ('recent_volume', 'relative_volume_5_60', POLICY['relative_volume_edges'], ('low', 'typical', 'high')),
    ):
        raw = np.array([np.nan if c[key] is None else c[key] for c in contexts])
        groups = np.digitize(raw, edges)
        for i, label in enumerate(labels):
            result[name + '/' + label] = np.isfinite(raw) & (groups == i)
        result[name + '/unavailable'] = ~np.isfinite(raw)
    hour = (origins // (60 * MINUTE)) % 24
    for start in (0, 6, 12, 18):
        result[f'UTC/{start:02d}-{start + 6:02d}'] = (hour >= start) & (hour < start + 6)
    weekend = ((origins // DAY + 3) % 7) >= 5  # Unix epoch was Thursday.
    result['calendar/weekend'], result['calendar/weekday'] = weekend, ~weekend
    prefix = np.array([c['prefix_colour'] for c in contexts])
    for i, name in enumerate(NAMES):
        result['known_prefix/' + name] = prefix == i
    return result


def analyse(saved, rows):
    y, origins, baseline = saved['targets'], saved['origins'], saved['frequency']
    contexts, audits, decimal_y = reconstruct(rows, origins, y)
    masks = masks_for_context(contexts, origins)
    models = {}
    for name in ('frozen', 'control', 'reference', 'frequency'):
        p = saved[name]
        summary = metrics(p, y, baseline)
        gain = (p.argmax(axis=1) == y).astype(float) - (baseline.argmax(axis=1) == y)
        summary['overall_gain_day_block_interval_95'] = paired_day_interval(gain, origins)
        summary['exact_decimal_sensitivity'] = metrics(p, decimal_y, baseline)
        summary['subgroups'] = {key: metrics(p, y, baseline, mask) for key, mask in masks.items()}
        summary['selective'] = []
        for threshold in POLICY['selection_thresholds']:
            mask = (p.max(axis=1) >= threshold) & (p.argmax(axis=1) != 1)
            summary['selective'].append(dict(threshold=threshold,
                days=int(len(np.unique(origins[mask] // DAY))), **metrics(p, y, baseline, mask)))
        summary['confidence_bins'] = []
        for lo, hi in zip(POLICY['calibration_edges'], POLICY['calibration_edges'][1:]):
            mask = (p.max(axis=1) >= lo) & (p.max(axis=1) < hi)
            summary['confidence_bins'].append(dict(low=lo, high=min(hi, 1.), **metrics(p, y, baseline, mask)))
        summary['per_day'] = {datetime.fromtimestamp(int(day) * 86400, timezone.utc).date().isoformat():
            metrics(p, y, baseline, origins // DAY == day) for day in np.unique(origins // DAY)}
        models[name] = summary
    flat = [r for r in audits if r['legacy_label'] == 1]
    disagreements = [r for r in audits if r['legacy_label'] != r['exact_decimal_label']]
    path = {}
    actual = saved['actual_path']
    for name in ('control', 'reference', 'baseline'):
        grid = saved[name + '_grid']
        lo, mid, hi = grid[:, :, 0], grid[:, :, 1], grid[:, :, 2]
        path[name] = dict(
            central_mae=float(abs(mid - actual).mean()),
            per_minute_mae=abs(mid - actual).mean(axis=0).tolist(),
            whole_six_close_coverage=float(((lo <= actual) & (actual <= hi)).all(axis=1).mean()),
            mean_band_width=float((hi - lo).mean()),
            note='Six future minute closes, not the exact tick path or intraminute extremes')
    return dict(policy=POLICY, targets=len(y), models=models, paths=path,
        label_audit=dict(flat_count=len(flat), exact_equal=sum(r['exact_equal'] for r in flat),
            flat_with_zero_volume=sum(r['zero_volume'] for r in flat),
            flat_with_nonconstant_minutes=sum(not r['constant_minutes'] for r in flat),
            flat_median_range=float(np.median([r['range'] for r in flat])) if flat else None,
            flat_median_volume=float(np.median([r['total_volume'] for r in flat if r['total_volume'] is not None])) if flat else None,
            decimal_boundary_mismatches=disagreements),
        timing=dict(checkpoint_minutes=4, target_opens_minutes=5, target_closes_minutes=10,
            origins_with_late_revised_inputs=sum(r['inputs_received_after_checkpoint'] > 0 for r in audits),
            interpretation='Reconstructed final-revision history; not original receipt-time simulation'),
        reliable_direction_established=False, reliable_path_established=False, published=False), contexts, audits


def verify_study(directory):
    directory = Path(directory)
    plan = json.loads((directory / 'plan.json').read_text())
    report = json.loads((directory / 'report.json').read_text())
    for name, expected in report['artifact_hashes'].items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            raise ValueError('Frozen artifact changed: ' + name)
    for name, expected in plan['protected_manifests'].items():
        if hashlib.sha256((directory.parent / name).read_bytes()).hexdigest() != expected:
            raise ValueError('Live manifest changed: ' + name)
    for name, expected in plan['source_fingerprints'].items():
        if hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest() != expected:
            raise ValueError('Frozen source changed: ' + name)
    return plan
