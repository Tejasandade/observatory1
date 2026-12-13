"""Offline live-estimate diagnostic with observed one-minute partial candles.

Uses final cached revisions and explicitly assumed interval-end availability.
Does not run in the application, tune parameters, promote models or send orders.
"""
import argparse
import statistics
from pathlib import Path

from .chart_history import download_cache_page
from .forecast import forecast, scores, summarize
from .live_forecast import prepare, estimate, VERSION
from .models import canonical, digest, now_us


def aggregate_minutes(rows, minutes=5):
    duration = minutes * 60_000_000
    groups = {}
    for row in rows:
        if row.get('complete'):
            groups.setdefault(row['start_us'] // duration * duration, []).append(row)
    result = []
    for start, group in sorted(groups.items()):
        group = sorted(group, key=lambda r: r['start_us'])
        if (len(group) != minutes or group[0]['start_us'] != start or group[-1]['end_us'] != start + duration
                or any(a['end_us'] != b['start_us'] for a, b in zip(group, group[1:]))):
            continue
        body = {**group[-1], 'timeframe': f'{minutes}m', 'start_us': start,
                'open': group[0]['open'], 'high': max(r['high'] for r in group),
                'low': min(r['low'] for r in group),
                'volume': sum(r['volume'] for r in group) if all(r.get('volume') is not None for r in group) else None,
                # Final-revision reconstruction only, not historical receipt availability.
                'received_us': start + duration}
        body['event_id'] = digest(body)
        result.append(body)
    return result


def compare_partial(rows, instrument='delta:PAXGUSD', tick=.1, maximum_origins=24):
    native = aggregate_minutes(rows)
    minutes = {b['start_us']: b for b in rows}
    live_scores, closed_scores, marks, skipped = [], [], [], 0
    records = []
    for origin in list(range(210, len(native) - 6, 6))[-maximum_origins:]:
        end = native[origin]['end_us']
        context_rows = native[max(0, origin - 599):origin + 1]
        frozen = forecast(context_rows, instrument, '5m', end + 1, tick)
        if not frozen.get('id'):
            skipped += 1
            continue
        partial = [minutes.get(end + i * 60_000_000) for i in range(3)]
        if any(b is None for b in partial):
            skipped += 1
            continue
        issued = end + 180_000_000
        mark = partial[-1]['close']
        live = {'status': 'forming', 'forming': {'start_us': end, 'end_us': end + 300_000_000,
                'open': partial[0]['open'], 'high': max(b['high'] for b in partial),
                'low': min(b['low'] for b in partial), 'close': mark,
                'received_us': issued, 'rest_received_us': issued},
                'last_trade': {'price': mark, 'event_us': issued, 'received_us': issued}}
        value = estimate(prepare(context_rows, frozen, end + 1), live, issued)
        if value['status'] != 'experimental':
            skipped += 1
            continue
        future = native[origin + 1:origin + 7]
        outcome = scores(value, future);base = scores(frozen, future)
        if outcome['status'] != 'resolved' or base['status'] != 'resolved':
            skipped += 1
            continue
        live_scores.append(outcome);closed_scores.append(base)
        for p, actual in zip(value['points'], future):
            if p['step'] in (2, 3, 6):
                marks.append(abs(actual['close'] - mark))
        records.append({'origin_end_us': end, 'issued_us': issued, 'mark': mark,
                        'partial_end_us': partial[-1]['end_us'],
                        'input_hash': frozen['input_hash'], 'status': outcome['status'],
                        'live_scores': outcome['scores'], 'closed_scores': base['scores']})
    return {'model_version': VERSION, 'instrument': instrument, 'timeframe': '5m',
            'mode': 'final_revision_partial_bar_reconstruction', 'origins': len(records),
            'skipped_origins': skipped, 'live': summarize(live_scores),
            'closed': summarize(closed_scores),
            'last_mark_mae': statistics.fmean(marks) if marks else None,
            'data_hash': digest(rows), 'records': records, 'promoted': False,
            'execution_eligible': False,
            'limitations': ['Final cached 1m revisions; historical receipt availability is assumed at interval end.',
                            'Live input uses only the first three observed minutes of each 5m candle (60% phase).',
                            'Fixed six-bar-separated origins; small diagnostic, no untouched final holdout or calibration.',
                            'Missing partial minutes and out-of-distribution estimates are skipped, not invented.',
                            'No parameter selection, trade returns, execution fills or promotion.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', default='data/candle-downloads/history-cache.sqlite3')
    parser.add_argument('--instrument', choices=('delta:PAXGUSD', 'delta:BTCUSD'), default='delta:PAXGUSD')
    parser.add_argument('--tick', required=True, type=float)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    import math
    if not math.isfinite(args.tick) or args.tick <= 0:
        parser.error('A verified positive venue tick size is required.')
    events = download_cache_page(args.cache, args.instrument, '1m', now_us(), 3000)
    rows = [{**e.payload.model_dump(), 'received_us': e.received_us, 'event_id': e.identity()} for e in reversed(events)]
    report = compare_partial(rows, args.instrument, args.tick)
    if not report['origins']:
        parser.exit(2, 'Insufficient contiguous cached 1m history for the fixed 5m diagnostic.\n')
    report['created_us'] = now_us()
    path = Path(args.output);path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as target:
        target.write(canonical(report) + '\n')
    print(canonical({'output': str(path), 'origins': report['origins'], 'live': report['live'],
                     'closed': report['closed'], 'last_mark_mae': report['last_mark_mae'], 'promoted': False}))


if __name__ == '__main__':
    main()
