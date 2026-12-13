"""Freeze bounded same-venue native/reference history for offline trade learning.

Uses verified prior native files where available; acquires missing native BTC
and hourly mark/index/OI/funding via PUBLIC market data only. Separate files;
never writes the live market journal, accounts, settings or model manifests.
"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import canonical, digest, iso_us, now_us
from gold_observatory.trade_quality import CONTEXT_START, END, FRAMES, MARKETS, START
from scripts.study_extended_entries import atomic, read_frozen

BASE = 'https://api.india.delta.exchange/v2'
DEST = ROOT / 'artifacts/trade-quality-inputs-20261102'
SOURCE = ROOT / 'artifacts/extended-entries-20261102'
INDICES = {'delta:PAXGUSD': '.DEPAXGUSD', 'delta:BTCUSD': '.DEXBTUSD'}
CAP = 48 * 1024 ** 2


def parse(rows, start, end, duration, feed):
    if not isinstance(rows, list) or len(rows) > 2000:
        raise ValueError('Oversized or invalid candle response')
    output = []; seen = set(); rejected = []
    for row in rows:
        stamp = row['time']
        if not isinstance(stamp, int) or not start <= stamp < end or stamp % duration or stamp in seen:
            raise ValueError('Unaligned, duplicate or out-of-range provider timestamp')
        seen.add(stamp)
        vals = [float(row[k]) for k in ('open', 'high', 'low', 'close')]
        if (not all(math.isfinite(v) for v in vals) or not vals[2] <= min(vals[0], vals[3]) <= max(vals[0], vals[3]) <= vals[1]
                or (feed != 'funding' and min(vals) <= 0)):
            rejected.append({'time_s': stamp, 'reason': 'Invalid price/rate/OI candle'}); continue
        volume = row.get('volume')
        if volume is not None and (not isinstance(volume, (int, float)) or not math.isfinite(volume) or volume < 0):
            rejected.append({'time_s': stamp, 'reason': 'Invalid total volume'}); continue
        output.append({'start_us': stamp * 1_000_000, 'end_us': (stamp + duration) * 1_000_000,
                       **dict(zip(('open', 'high', 'low', 'close'), vals)), 'volume': volume})
    return sorted(output, key=lambda b: b['start_us']), rejected


class Download:
    def __init__(self, directory, client):
        self.directory = directory; self.client = client; self.next_request = 0.
        self.pages = []; self.total = 0

    def request(self, label, route, params):
        name = label + '.json.gz'; path = self.directory / name
        if path.exists():
            with gzip.open(path, 'rt') as f: saved = json.load(f)
            if saved['route'] != route or saved['params'] != params:
                raise ValueError('Existing research request differs')
        else:
            for attempt in range(3):
                time.sleep(max(0, self.next_request - time.monotonic()))
                self.next_request = time.monotonic() + 2.
                response = self.client.get(BASE + route, params=params)
                if response.status_code in (429, 502, 503, 504) and attempt < 2:
                    self.next_request = time.monotonic() + min(30, 5 * (attempt + 1)); continue
                response.raise_for_status()
                if len(response.content) > 2_000_000: raise ValueError('Response size cap')
                body = response.json()
                if not body.get('success'): raise ValueError('Public provider rejected research request')
                saved = {'route': route, 'params': params, 'received_us': now_us(), 'response': body}
                with gzip.open(path, 'xt', encoding='utf-8') as f: f.write(canonical(saved))
                break
            else: raise ValueError('Bounded request retries exhausted')
        self.total += path.stat().st_size
        if self.total > CAP: raise ValueError('Research acquisition exceeds declared size cap')
        self.pages.append({'file': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                           'route': route, 'params': params, 'received_us': saved['received_us']})
        return saved['response']['result']


def freeze(directory, name, bars):
    path = directory / (name + '.jsonl.gz'); hashed = hashlib.sha256()
    if path.exists():
        with gzip.open(path, 'rb') as f: old = f.read()
        raw = ''.join(canonical(b) + '\n' for b in bars).encode()
        if old != raw: raise ValueError('Existing normalized input differs')
        hashed.update(raw)
    else:
        with gzip.open(path, 'xb') as f:
            for b in bars:
                line = (canonical(b) + '\n').encode(); hashed.update(line); f.write(line)
    return {'file': path.name, 'sha256_json_lines': hashed.hexdigest(), 'rows': len(bars),
            'first_us': bars[0]['start_us'] if bars else None, 'last_us': bars[-1]['end_us'] if bars else None,
            'gaps': sum(a['end_us'] != b['start_us'] for a, b in zip(bars, bars[1:]))}


def main(directory=DEST, repair_resume=False):
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT / 'artifacts'):
        raise ValueError('Use an isolated artifacts directory')
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'manifest.json').exists():
        print('Completed frozen research acquisition exists; no overwrite.'); return
    inv = json.loads((SOURCE / 'inputs.json').read_text())
    if digest(inv['inventory']) != inv['checksum']: raise ValueError('Prior input inventory changed')
    plan = {'version': 'trade-quality-acquisition-v1', 'endpoint': BASE, 'context_start': CONTEXT_START,
            'start': START, 'end': END, 'markets': MARKETS, 'native_frames': FRAMES,
            'reference_frame': '1h', 'indices': INDICES, 'maximum_response_rows': 2000,
            'maximum_compressed_bytes': CAP, 'request_spacing_seconds': 2,
            'prior_manifest_checksum': inv['checksum'],
            'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'availability': 'Final provider revisions. Historical receipt/publication times are unknown; one-completed-minute reference lag is an assumption. No point-in-time certification.',
            'execution_enabled': False}
    planned = directory / 'acquisition-plan.json'
    if planned.exists():
        old = json.loads(planned.read_text())
        if digest({k: v for k, v in old.items() if k not in ('registered_us', 'checksum')}) != old['checksum']:
            raise ValueError('Original acquisition plan checksum changed')
        if 'resume_amendment' in old: plan['resume_amendment'] = old['resume_amendment']
        plan['checksum'] = digest(plan)
        if canonical({k: v for k, v in old.items() if k != 'registered_us'}) != canonical(plan):
            # Explicit implementation repair only: preserve the original plan,
            # require identical input/provider/time/rate-limit definitions and
            # do not change a completed acquisition or any strategy outcomes.
            ignore = ('registered_us', 'checksum', 'script_sha256', 'resume_amendment')
            if not repair_resume or canonical({k: v for k, v in old.items() if k not in ignore}) != canonical({k: v for k, v in plan.items() if k not in ignore}):
                raise ValueError('Do not change a frozen acquisition plan')
            archive = directory / ('acquisition-plan-before-resume-repair-' + old['checksum'] + '.json')
            if archive.exists():
                if archive.read_bytes() != planned.read_bytes(): raise ValueError('Prior plan archive changed')
            else:
                with archive.open('xb') as f: f.write(planned.read_bytes())
            plan['resume_amendment'] = {'prior_checksum': old['checksum'], 'recorded_us': now_us(),
                'reason': 'Fix canonical tuple/list comparison on resumable acquisition. Input range, provider, costs, labels and strategy definitions unchanged; no model outcomes existed.'}
            plan.pop('checksum'); plan['checksum'] = digest(plan)
            atomic(planned, {**plan, 'registered_us': old['registered_us']})
    else:
        plan['checksum'] = digest(plan)
        with planned.open('x', encoding='utf-8') as f: json.dump({**plan, 'registered_us': now_us()}, f, indent=2)
    lo, hi = iso_us(CONTEXT_START) // 1_000_000, iso_us(END) // 1_000_000
    report = {'plan_checksum': plan['checksum'], 'markets': {}, 'exposure': 'Exploratory historical development; related price periods were inspected before',
              'execution_enabled': False}
    with httpx.Client(timeout=30, headers={'User-Agent': 'Candlex-Offline-Research/1.0', 'Accept': 'application/json'}) as client:
        dl = Download(directory, client)
        for market in MARKETS:
            symbol = market.split(':')[1]; product = dl.request(symbol + '-product', '/products/' + symbol, {})
            if product['symbol'] != symbol or product['spot_index']['symbol'] != INDICES[market]:
                raise ValueError('Contract/index identity mismatch')
            entry = {'native': {}, 'references': {}, 'rejections': []}
            for frame, duration in FRAMES.items():
                old = read_frozen(SOURCE, inv['inventory'][market][frame])
                bars = {b['start_us'] // 1_000_000: {k: b[k] for k in ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume')}
                        for b in old if lo * 1_000_000 <= b['start_us'] and b['end_us'] <= hi * 1_000_000}
                first, stop = lo // duration * duration, hi // duration * duration
                for begin in range(first, stop, 2000 * duration):
                    end = min(stop, begin + 2000 * duration)
                    if all(stamp in bars for stamp in range(begin, end, duration)): continue
                    data = dl.request(f'{symbol}-{frame}-{begin}', '/history/candles',
                                      {'symbol': symbol, 'resolution': frame, 'start': begin, 'end': end - 1})
                    selected, rejected = parse(data, begin, end, duration, 'price')
                    for b in selected:
                        # Existing frozen revisions win explicitly; no test-score
                        # based revision selection or live-cache mutation.
                        bars.setdefault(b['start_us'] // 1_000_000, b)
                    entry['rejections'].extend({'feed': frame, **r} for r in rejected)
                    print(json.dumps({'native': symbol + '/' + frame, 'rows': len(bars)}), flush=True)
                entry['native'][frame] = freeze(directory, symbol + '-' + frame, [bars[t] for t in sorted(bars)])
            for feed, provider in {'mark': 'MARK:' + symbol, 'index': INDICES[market],
                                   'oi': 'OI:' + symbol, 'funding': 'FUNDING:' + symbol}.items():
                bars = []
                for begin in range(lo, hi, 2000 * 3600):
                    end = min(hi, begin + 2000 * 3600)
                    data = dl.request(f'{symbol}-{feed}-{begin}', '/history/candles',
                                      {'symbol': provider, 'resolution': '1h', 'start': begin, 'end': end - 1})
                    selected, rejected = parse(data, begin, end, 3600, feed)
                    bars.extend(selected); entry['rejections'].extend({'feed': feed, **r} for r in rejected)
                entry['references'][feed] = freeze(directory, symbol + '-' + feed, bars)
                print(json.dumps({'reference': symbol + '/' + feed, 'rows': len(bars)}), flush=True)
            report['markets'][market] = entry
            atomic(directory / 'progress.json', report)
        report['requests'] = dl.pages
    report['downloaded_us'] = now_us(); report['checksum'] = digest(report)
    with (directory / 'manifest.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    print(json.dumps({'completed': True, 'checksum': report['checksum'], 'requests': len(report['requests'])}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, default=DEST)
    parser.add_argument('--repair-resume', action='store_true')
    args = parser.parse_args()
    main(args.destination, args.repair_resume)
