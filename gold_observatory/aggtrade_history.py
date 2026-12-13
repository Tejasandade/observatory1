"""Bounded public spot aggregate-trade archive ingestion for offline research."""
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import time
import zipfile

import numpy as np

from .aggtrade_features import BIN, feature_month

BASE = 'https://data.binance.vision/data/spot/monthly/aggTrades/PAXGUSDT/'
MONTHS = tuple(f'2026-{m:02d}' for m in range(4, 10))
MAX_ARCHIVE = 32*1024**2
MAX_TOTAL = 128*1024**2
MAX_EXPANSION = 256*1024**2
ROOT = Path('data/forecast-aggtrades-paxg-20261021')
DTYPE = [('start_us', 'i8')]+[(n, 'f8') for n in
    ('quantity', 'buy_quantity', 'quote_quantity', 'square_quantity', 'first_price', 'last_price')]+[
    ('aggregate_count', 'i8'), ('sequence_gaps', 'i8')]


def month_bounds(month):
    year, number = map(int, month.split('-'))
    first = datetime(year, number, 1, tzinfo=timezone.utc)
    last = datetime(year+int(number==12), number%12+1, 1, tzinfo=timezone.utc)
    return int(first.timestamp()*1e6), int(last.timestamp()*1e6)


def headroom():
    import os
    if os.name == 'nt':
        import ctypes
        class Memory(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)]+[
                (n, ctypes.c_ulonglong) for n in ('total', 'available', 'page_total', 'page_available',
                                                'virtual_total', 'virtual_available', 'extended')]
        m = Memory(); m.length = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) and m.available < 256*1024**2:
            raise MemoryError('Research paused below 256 MiB available RAM; saved work can resume')


def parse_rows(rows, start, end, progress=lambda *a, **k: None):
    bins = np.zeros((end-start)//BIN, dtype=DTYPE)
    bins['start_us'] = start+np.arange(len(bins), dtype='int64')*BIN
    previous_id = previous_time = None
    first_id = last_id = None
    count = gaps = 0
    for row in rows:
        if count == 0 and row and row[0].lower() in ('agg_trade_id', 'aggregate_trade_id'):
            if len(row) not in (7, 8) or row[1].lower() != 'price':
                raise ValueError('Unexpected aggregate-trade header')
            continue
        if len(row) not in (7, 8):
            raise ValueError('Unexpected aggregate-trade column count')
        identifier, first, last, stamp = (int(row[i]) for i in (0, 3, 4, 5))
        price, quantity = float(row[1]), float(row[2])
        maker = row[6].lower()
        if (min(identifier, first) < 0 or last < first or maker not in ('true', 'false')
                or not start <= stamp < end or not all(math.isfinite(v) and v > 0 for v in (price, quantity))
                or not math.isfinite(price*quantity) or not math.isfinite(quantity*quantity)):
            raise ValueError('Invalid aggregate-trade value/time units')
        if len(row)==8 and row[7].lower() not in ('true', 'false'):
            raise ValueError('Invalid price-match marker')
        if previous_id is not None and (identifier <= previous_id or stamp < previous_time):
            raise ValueError('Duplicate/reversed aggregate identities or timestamps')
        slot = (stamp-start)//BIN
        missing = int(previous_id is not None and identifier != previous_id+1)
        gaps += missing
        bins['sequence_gaps'][slot] += missing
        bins['quantity'][slot] += quantity
        bins['buy_quantity'][slot] += quantity if maker=='false' else 0.
        bins['quote_quantity'][slot] += price*quantity
        bins['square_quantity'][slot] += quantity*quantity
        if bins['aggregate_count'][slot] == 0:
            bins['first_price'][slot] = price
        bins['last_price'][slot] = price
        bins['aggregate_count'][slot] += 1
        previous_id, previous_time = identifier, stamp
        first_id = identifier if first_id is None else first_id
        last_id = identifier
        count += 1
        if count % 250_000 == 0:
            headroom()
            progress(dict(stage='parse_trades', rows=count), flush=True)
    if not count:
        raise ValueError('Empty aggregate archive')
    return bins, dict(aggregate_rows=count, first_aggregate_id=first_id, last_aggregate_id=last_id,
        sequence_gaps=gaps, timestamp_units='microseconds',
        total_quantity=float(bins['quantity'].sum()), buy_quantity=float(bins['buy_quantity'].sum()),
        interpretation='Aggregate prints combine executions; their count/concentration is not raw trade count or participant identity.')


def inventory(root=ROOT):
    """Read-only source preflight; no fitting or Delta labels are involved."""
    import httpx
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    path = root/'inventory.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    objects = []
    with httpx.Client(timeout=30, trust_env=False, follow_redirects=True) as client:
        for month in MONTHS:
            name = f'PAXGUSDT-aggTrades-{month}.zip'
            url = BASE+name
            response = client.head(url); response.raise_for_status()
            size = int(response.headers['content-length'])
            checksum = client.get(url+'.CHECKSUM'); checksum.raise_for_status()
            digest, spelling = checksum.text.strip().split()
            if spelling != name or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):
                raise ValueError('Unexpected archive checksum metadata')
            if size > MAX_ARCHIVE:
                raise ValueError('Archive exceeds download budget')
            objects.append(dict(month=month, url=url, bytes=size, sha256=digest))
        terms_url='https://raw.githubusercontent.com/binance/binance-public-data/master/TERMS_AND_CONDITIONS.md'
        terms=client.get(terms_url);terms.raise_for_status()
    if sum(o['bytes'] for o in objects) > MAX_TOTAL:
        raise ValueError('Total archive budget exceeded')
    with (root/'dataset-terms.md').open('x', encoding='utf-8') as target:
        target.write(terms.text)
    result=dict(schema='candlex-aggtrade-inventory-v1', created_us=time.time_ns()//1000,
        objects=objects, total_compressed_bytes=sum(o['bytes'] for o in objects),
        terms_url=terms_url, terms_sha256=hashlib.sha256(terms.text.encode()).hexdigest(),
        use='Isolated offline research only; commercial archive/model use requires a separate licensing review/agreement. No client integration or model export.')
    with path.open('x', encoding='utf-8') as target:
        json.dump(result,target,sort_keys=True,indent=2)
    return result


def download(item, root=ROOT):
    import httpx
    archive = Path(root)/'archives'; archive.mkdir(parents=True, exist_ok=True)
    path = archive/Path(item['url']).name
    if not path.exists():
        partial = path.with_suffix('.zip.partial')
        digest = hashlib.sha256(); size = partial.stat().st_size if partial.exists() else 0
        if size > item['bytes']:
            raise ValueError('Partial archive exceeds preflight size')
        if size:
            with partial.open('rb') as saved:
                while chunk := saved.read(256*1024): digest.update(chunk)
        with httpx.Client(timeout=60, trust_env=False, follow_redirects=True) as client:
            with client.stream('GET', item['url'], headers={'Range':f'bytes={size}-'} if size else {}) as response:
                response.raise_for_status()
                append = size > 0 and response.status_code == 206
                if append and not response.headers.get('content-range', '').startswith(f'bytes {size}-'):
                    raise ValueError('Unexpected archive resume range')
                if not append:
                    size = 0; digest = hashlib.sha256()
                with partial.open('ab' if append else 'wb') as target:
                    for chunk in response.iter_bytes(256*1024):
                        size += len(chunk)
                        if size > MAX_ARCHIVE or size > item['bytes']:
                            raise ValueError('Streaming archive size exceeded preflight')
                        target.write(chunk); digest.update(chunk)
        if size != item['bytes'] or digest.hexdigest() != item['sha256']:
            raise ValueError('Downloaded archive checksum/size mismatch')
        partial.replace(path)
    with path.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').hexdigest()
    if digest != item['sha256'] or path.stat().st_size != item['bytes']:
        raise ValueError('Saved aggregate-trade archive changed')
    return path


def process(item, spot, root=ROOT, progress=print):
    root = Path(root); feature_file = root/('features-'+item['month']+'.npz')
    audit_file = feature_file.with_suffix('.json')
    processing = hashlib.sha256(Path(__file__).read_bytes()+(Path(__file__).parent/'aggtrade_features.py').read_bytes()).hexdigest()
    spot_hash = hashlib.sha256(spot.tobytes()).hexdigest()
    if feature_file.exists() and audit_file.exists():
        audit = json.loads(audit_file.read_text())
        if (audit['archive_sha256'] != item['sha256'] or audit['processing_sha256'] != processing
                or audit['spot_rows_sha256'] != spot_hash
                or hashlib.sha256(feature_file.read_bytes()).hexdigest()!=audit['feature_sha256']):
            raise ValueError('Processed feature cache changed')
        return feature_file, audit
    headroom()
    path = download(item, root)
    with zipfile.ZipFile(path) as source:
        expected = path.stem+'.csv'
        if source.namelist() != [expected] or source.getinfo(expected).file_size > MAX_EXPANSION:
            raise ValueError('Unexpected/oversized aggregate archive member')
        with source.open(expected) as body:
            bins, raw_audit = parse_rows(csv.reader(io.TextIOWrapper(body, encoding='utf-8', newline='')),
                *month_bounds(item['month']), progress=progress)
    features, quality = feature_month(bins, spot)
    np.savez_compressed(feature_file, **features)
    audit=dict(month=item['month'], archive_sha256=item['sha256'], processing_sha256=processing,
               spot_rows_sha256=spot_hash, raw=raw_audit, quality=quality,
               feature_sha256=hashlib.sha256(feature_file.read_bytes()).hexdigest())
    with audit_file.open('x', encoding='utf-8') as target:
        json.dump(audit,target,sort_keys=True,indent=2)
    progress(dict(stage='trade_month_complete', **audit), flush=True)
    return feature_file, audit
