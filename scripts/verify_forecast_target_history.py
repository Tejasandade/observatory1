"""Read public native 5m candles for already examined targets; no reserved dates."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists(): raise ValueError('Use a new directory; preserve earlier audits')
    with Path(args.input).open(encoding='utf-8', newline='') as f:
        targets = list(csv.DictReader(f))
    lower = min(int(r['target_open_us']) // 1_000_000 for r in targets)
    upper = max(int(r['target_close_us']) // 1_000_000 for r in targets)
    boundary = int(datetime(2026, 10, 21, 8, tzinfo=timezone.utc).timestamp())
    if lower < int(datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp()) or upper >= boundary:
        raise ValueError('Only the previously inspected historical period is allowed')
    output.mkdir(parents=True, exist_ok=False)
    source, pages, total_bytes = {}, [], 0
    for start in range(lower, upper, 4 * 86400):
        end = min(start + 4 * 86400, upper)
        url = 'https://api.india.delta.exchange/v2/history/candles?' + urlencode(
            dict(symbol='PAXGUSD', resolution='5m', start=start, end=end))
        raw = None
        for attempt in range(3):
            try:
                with urlopen(Request(url, headers={'User-Agent':'Candlex-target-audit/1.0'}), timeout=20) as response:
                    raw = response.read(2 * 1024**2 + 1)
                if len(raw) > 2 * 1024**2: raise ValueError('Response too large')
                body = json.loads(raw)
                if body.get('success') is not True or not isinstance(body.get('result'), list):
                    raise ValueError('Unexpected public response')
                break
            except Exception:
                if attempt == 2: raise
                time.sleep(1 + attempt)
        total_bytes += len(raw)
        if total_bytes > 12 * 1024**2: raise ValueError('Audit size cap exceeded')
        file = f'{start}.json.gz'
        with (output / file).open('xb') as f: f.write(gzip.compress(raw, mtime=0))
        pages.append(dict(url=url, file=file, uncompressed_sha256=hashlib.sha256(raw).hexdigest(), rows=len(body['result'])))
        for row in body['result']:
            stamp = int(row['time'])
            if lower <= stamp < upper:
                if stamp in source and source[stamp] != row:
                    raise ValueError('Conflicting native candles')
                source[stamp] = row
        print(json.dumps(dict(stage='public_native_candles', page=len(pages), rows=len(body['result']))), flush=True)
    missing, differences = [], []
    flat_matched = 0
    exact_correct, matched_count = 0, 0
    for target in targets:
        stamp = int(target['target_open_us']) // 1_000_000
        native = source.get(stamp)
        if native is None:
            missing.append(stamp); continue
        o, c = Decimal(str(native['open'])), Decimal(str(native['close']))
        h, l = Decimal(str(native['high'])), Decimal(str(native['low']))
        if not (l <= min(o, c) <= max(o, c) <= h): raise ValueError('Invalid native OHLC')
        y = 2 if c-o > Decimal('.01') else 0 if c-o < Decimal('-.01') else 1
        matched_count += 1
        exact_correct += ('red','flat','green')[y] == target['prediction']
        changed = {}
        for field, new in [('opening', o), ('close', c), ('range', h-l), ('total_volume', Decimal(str(native['volume'])))]:
            old = Decimal(target[field])
            if abs(old-new) > Decimal('.000001'):
                changed[field] = dict(aggregated=str(old), native=str(new))
        if y != int(target['exact_decimal_label']):
            changed['exact_colour'] = dict(aggregated=int(target['exact_decimal_label']), native=y)
        if changed: differences.append(dict(target_open_s=stamp, differences=changed))
        if int(target['legacy_label']) == 1 and y == 1: flat_matched += 1
    report = dict(created_utc=datetime.now(timezone.utc).isoformat(),
        target_file_sha256=hashlib.sha256(Path(args.input).read_bytes()).hexdigest(),
        pages=pages, uncompressed_download_bytes=total_bytes, targets=len(targets), matched=matched_count,
        missing=missing, differences=differences, original_flats_still_flat=flat_matched,
        accuracy_against_native_exact_labels=exact_correct/matched_count if matched_count else None,
        limitation='Native history is another final revision from the same provider, not independent trade-tape verification. No live forecasts or frozen labels were changed.')
    with (output / 'report.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2, sort_keys=True)
    print(json.dumps({k:v for k,v in report.items() if k not in ('pages','differences','missing')} | dict(differences=len(differences), missing=len(missing))))


if __name__ == '__main__': main()
