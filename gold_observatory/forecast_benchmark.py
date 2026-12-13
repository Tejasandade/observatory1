"""Offline model comparison. Never imported by the live app; no automatic downloads.

Run in a separate optional ML environment. Downloading checkpoints requires an
explicit flag and an immutable Hugging Face revision. Results do not promote a
model or turn on trading.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .chart_history import archive_page, download_cache_page
from .forecast import MARKETS, PARAMETERS, projection, states, VERSION
from .models import FRAMES, canonical, digest, now_us


class TimesFM25:
    checkpoint = 'google/timesfm-2.5-200m-pytorch'

    def __init__(self, revision, cache_dir, allow_download=False):
        if not re.fullmatch(r'[a-fA-F0-9]{40}', revision or ''):
            raise ValueError('Use an immutable 40-character checkpoint commit, not a moving branch name.')
        try:
            import os
            os.environ['CUDA_VISIBLE_DEVICES'] = ''
            import numpy as np
            import torch
            import timesfm
            from huggingface_hub import snapshot_download
        except ImportError as exc:
            raise ValueError('Optional benchmark dependencies are missing. Use the isolated ML setup in docs/QUANT_FORECAST.md.') from exc
        torch.set_num_threads(2)
        path = snapshot_download(repo_id=self.checkpoint, revision=revision, cache_dir=str(cache_dir),
                                 local_files_only=not allow_download)
        self.np = np
        self.model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(path, torch_compile=False)
        self.model.compile(timesfm.ForecastConfig(max_context=512, max_horizon=128,
                           normalize_inputs=True, use_continuous_quantile_head=True,
                           force_flip_invariance=True, infer_is_positive=True, fix_quantile_crossing=True))
        self.revision = revision

    def predict(self, closes, horizon=6):
        point, quantiles = self.model.forecast(horizon=horizon, inputs=[self.np.asarray(closes[-512:], dtype=self.np.float32)])
        points = [float(x) for x in point[0][:horizon]]
        # Official 2.5 output: point mean, then 10th through 90th quantiles.
        bands = [[float(row[1]), float(row[9])] for row in quantiles[0][:horizon]]
        if len(points) != horizon or len(bands) != horizon or any(not math.isfinite(x) or x <= 0 for x in points) or any(not all(math.isfinite(x) and x > 0 for x in band) or band[0] > band[1] for band in bands):
            raise ValueError('TimesFM returned invalid prices or crossed intervals; benchmark stopped.')
        return points, bands


def compare(rows, tick, predictor=None, origins=24):
    features = states(rows)
    result = []
    for origin in list(range(210, len(rows) - 6, 6))[-origins:]:
        base = projection(rows, features, origin, tick)
        if not base or any(rows[j]['end_us'] != rows[j + 1]['start_us'] for j in range(origin, origin + 6)):
            continue
        context = rows[max(0, origin - 511):origin + 1]
        # Foundation models expect a regular time grid. Never bridge an outage
        # as though the adjacent observations were one ordinary interval apart.
        if any(a['end_us'] != b['start_us'] for a, b in zip(context, context[1:])):
            continue
        candidate = predictor.predict([b['close'] for b in context]) if predictor else None
        for step in PARAMETERS['scored_steps']:
            actual = rows[origin + step]['close']
            baseline = base['points'][step - 1]
            row = {'origin_end_us': rows[origin]['end_us'], 'step': step, 'actual_close': actual,
                   'naive_error': abs(actual - rows[origin]['close']),
                   'analog_error': abs(actual - baseline['close']),
                   'analog_covered': baseline['lower'] <= actual <= baseline['upper']}
            if candidate:
                point, bands = candidate
                row.update(candidate_error=abs(actual - point[step - 1]),
                           candidate_covered=bands[step - 1][0] <= actual <= bands[step - 1][1])
            result.append(row)
    metrics = {}
    for name in ('naive_error', 'analog_error', 'analog_covered', 'candidate_error', 'candidate_covered'):
        values = [row[name] for row in result if name in row]
        if values:
            metrics[name] = statistics.fmean(values)
    return {'mode': 'historical_reconstruction', 'model_version': VERSION, 'parameters': PARAMETERS,
            'origins': len({r['origin_end_us'] for r in result}), 'targets': len(result),
            'input_hash': digest(rows), 'metrics': metrics, 'rows': result,
            'promoted': False, 'execution_eligible': False,
            'limitations': ['Final downloaded revisions, not an as-observed execution replay.',
                           'Fixed chronological origins; no model tuning or untouched final holdout in this diagnostic.',
                           'Foundation pretraining overlap is not fully known; future prospective tests are required.',
                           'Marginal 80% close bands are scored for coverage; they are not calibrated trade probabilities.',
                           'No spread, fees, funding, fills or account returns are inferred.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', default='data/candle-downloads/history-cache.sqlite3')
    parser.add_argument('--archive', help='Optional existing journal/research SQLite archive instead of the download cache (read only)')
    parser.add_argument('--instrument', choices=MARKETS, default='delta:PAXGUSD')
    parser.add_argument('--frame', choices=tuple(FRAMES), default='15m')
    parser.add_argument('--tick', type=float, required=True, help='Verified venue tick size')
    parser.add_argument('--model', choices=('analog', 'timesfm25'), default='analog')
    parser.add_argument('--revision', help='Immutable TimesFM checkpoint commit (40 hex characters)')
    parser.add_argument('--model-cache', default='data/model-cache')
    parser.add_argument('--allow-download', action='store_true')
    parser.add_argument('--output', required=True, help='New JSON file; an existing file is never overwritten')
    args = parser.parse_args()
    if not math.isfinite(args.tick) or args.tick <= 0:
        parser.error('Tick size must be positive and finite')
    if args.model != 'timesfm25' and args.allow_download:
        parser.error('The analogue baseline needs no downloads')
    try:
        events = (archive_page(args.archive, args.instrument, args.frame, now_us(), 600) if args.archive else
                  download_cache_page(args.cache, args.instrument, args.frame, now_us(), 600))
        rows = [{**e.payload.model_dump(), 'received_us': e.received_us, 'event_id': e.identity()} for e in reversed(events)]
        if len(rows) < 240:
            raise ValueError('Need at least 240 saved native candles for this bounded diagnostic.')
        model = TimesFM25(args.revision, args.model_cache, args.allow_download) if args.model == 'timesfm25' else None
        report = compare(rows, args.tick, model)
        report.update(instrument=args.instrument, timeframe=args.frame, created_us=now_us(),
                      candidate=args.model, data_source='archive' if args.archive else 'download_cache',
                      checkpoint_revision=args.revision if model else None,
                      dependencies={})
        for package in ('timesfm', 'torch', 'numpy'):
            try: report['dependencies'][package] = version(package)
            except PackageNotFoundError: pass
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('x', encoding='utf-8') as target:
            target.write(canonical(report) + '\n')
        print(json.dumps({'output': str(output), 'origins': report['origins'], 'metrics': report['metrics'], 'promoted': False}))
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + '\n')


if __name__ == '__main__':
    main()
