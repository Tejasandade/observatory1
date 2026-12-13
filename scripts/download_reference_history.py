"""Bounded, resumable public Delta India reference history; no credentials."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = Path('data/forecast-reference-20261023')
BASE = 'https://api.india.delta.exchange/v2'
SYMBOLS = {'mark': 'MARK:PAXGUSD', 'index': '.DEPAXGUSD',
           'oi': 'OI:PAXGUSD', 'funding': 'FUNDING:PAXGUSD'}
START = int(datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 10, 21, 8, tzinfo=timezone.utc).timestamp())
CAP = 128 * 1024**2


def fetch(path, params=None):
    url = BASE + path + ('?' + urllib.parse.urlencode(params) if params else '')
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={
                'User-Agent': 'Candlex-research/1.0', 'Accept': 'application/json'}), timeout=20) as r:
                body = r.read(2_000_001)
                if len(body) > 2_000_000: raise ValueError('Oversized public response')
                value = json.loads(body)
                if not value.get('success'): raise ValueError(str(value.get('error')))
                return value
        except (OSError, ValueError):
            if attempt == 3: raise
            time.sleep(2 ** attempt)


def main():
    import numpy as np
    ROOT.mkdir(parents=True, exist_ok=True)
    if (ROOT/'manifest.json').exists():
        print('Completed download already exists; no overwrite.'); return
    metadata = ROOT/'product.json'
    if not metadata.exists():
        p = fetch('/products/PAXGUSD')['result']
        if p['symbol'] != 'PAXGUSD' or p['spot_index']['symbol'] != SYMBOLS['index']:
            raise ValueError('Wrong product or index')
        with metadata.open('x', encoding='utf-8') as f: json.dump(p, f, sort_keys=True)
    manifest = dict(endpoint=BASE, start_s=START, end_exclusive_s=END,
        availability='Final provider revisions, one-completed-minute lag in research; historical receipt timing not established',
        product_sha256=hashlib.sha256(metadata.read_bytes()).hexdigest(), feeds={})
    dtype = [('start_us', 'i8'), ('end_us', 'i8')] + [(n, 'f8') for n in ('open', 'high', 'low', 'close', 'volume')]
    for name, symbol in SYMBOLS.items():
        directory = ROOT/name; directory.mkdir(exist_ok=True)
        pages = []; records = []; rejected = []; disk = sum(p.stat().st_size for p in ROOT.rglob('*') if p.is_file())
        for page, begin in enumerate(range(START, END, 86400)):
            finish = min(END, begin+86400); path = directory/f'{begin}.json.gz'
            params = dict(symbol=symbol, resolution='1m', start=begin, end=finish-1)
            if path.exists():
                saved = json.loads(gzip.decompress(path.read_bytes()))
                if saved['params'] != params: raise ValueError('Cached request differs')
            else:
                if disk > CAP: raise ValueError('Research download exceeds size cap')
                response = fetch('/history/candles', params)
                saved = dict(params=params, received_us=time.time_ns()//1000, response=response)
                body = gzip.compress(json.dumps(saved, sort_keys=True, separators=(',', ':')).encode(), mtime=0)
                with path.open('xb') as f: f.write(body)
                disk += len(body); time.sleep(.15)
            result = saved['response']['result']
            if len(result) > 2000: raise ValueError('Unexpected response size')
            seen = set()
            for row in result:
                stamp = int(row['time'])
                if not begin <= stamp < finish or stamp % 60 or stamp in seen:
                    raise ValueError('Out-of-window, unaligned or duplicate timestamp')
                seen.add(stamp)
                vals = [float(row[k]) for k in ('open', 'high', 'low', 'close')]
                if not all(np.isfinite(vals)) or vals[2] > min(vals[0], vals[3]) or vals[1] < max(vals[0], vals[3]):
                    rejected.append(dict(time=stamp, reason='invalid_ohlc', raw_page=path.name)); continue
                if name != 'funding' and min(vals) <= 0:
                    rejected.append(dict(time=stamp, reason='nonpositive_price_or_oi', raw_page=path.name)); continue
                records.append((stamp*1_000_000, (stamp+60)*1_000_000, *vals, float('nan')))
            pages.append(dict(file=str(path.relative_to(ROOT)), rows=len(result), sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            if page % 14 == 0: print(json.dumps(dict(stage='download', feed=name, day=page, rows=len(records))), flush=True)
        rows = np.asarray(records, dtype=dtype); del records
        rows.sort(order='start_us')
        if len(rows) and (np.diff(rows['start_us']) <= 0).any(): raise ValueError('Duplicate feed timestamps')
        output = ROOT/(name+'.npz'); temporary = ROOT/(name+'-partial.npz')
        np.savez_compressed(temporary, rows=rows); os.replace(temporary, output)
        manifest['feeds'][name] = dict(symbol=symbol, rows=len(rows), expected_rows=(END-START)//60,
            file=output.name, sha256=hashlib.sha256(output.read_bytes()).hexdigest(), pages=pages, rejected_records=rejected)
        del rows
    manifest['downloaded_us'] = time.time_ns()//1000
    with (ROOT/'manifest.json').open('x', encoding='utf-8') as f: json.dump(manifest, f, sort_keys=True, indent=2)
    print(json.dumps(dict(stage='complete', feeds={n:v['rows'] for n,v in manifest['feeds'].items()},
        total_bytes=sum(p.stat().st_size for p in ROOT.rglob('*') if p.is_file()))), flush=True)


if __name__ == '__main__': main()
