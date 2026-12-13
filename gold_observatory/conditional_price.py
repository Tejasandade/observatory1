"""Portable numeric quantile-regression inference, separate from colour models."""
import copy
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

from .advanced_minute_features import CONTEXT, FEATURE_NAMES, advanced_features
from .minute_features import MINUTE, PARENT
from .models import canonical, digest


from .price_range_model import predict_numeric

def validate(bundle):
    if (bundle.get('schema') != 'candlex-price-range-v1' or bundle.get('instrument') != 'delta:PAXGUSD'
            or bundle.get('timeframe') != '5m' or bundle.get('feature_names') != FEATURE_NAMES
            or bundle.get('execution_eligible') is not False or bundle.get('directional_accuracy_established') is not False
            or bundle.get('experimental_price_range_supported') is not True):
        raise ValueError('Invalid price range contract')
    def finite(value):
        if isinstance(value, dict):
            for v in value.values(): finite(v)
        elif isinstance(value, list):
            for v in value: finite(v)
        elif isinstance(value, (float, int)) and not math.isfinite(value):
            raise ValueError('Nonfinite price artifact')
    finite(bundle)
    if len(bundle['models']) != 3: raise ValueError('Three quantiles required')
    for model in bundle['models']:
        if not 1 <= len(model['stages']) <= 80: raise ValueError('Tree stage budget exceeded')
        for nodes in model['stages']:
            if not 1 <= len(nodes) <= 15: raise ValueError('Tree node budget exceeded')
            for i, node in enumerate(nodes):
                if len(node) != 6: raise ValueError('Invalid price node')
                _, feature, _, left, right, leaf = node
                if not isinstance(leaf, bool) or (not leaf and
                    (not isinstance(feature, int) or feature not in range(len(FEATURE_NAMES))
                     or not isinstance(left, int) or not isinstance(right, int)
                     or not i < left < len(nodes) or not i < right < len(nodes))):
                    raise ValueError('Invalid price tree edge')
    for key in ('feature_low', 'feature_high'):
        if len(bundle[key]) != len(FEATURE_NAMES): raise ValueError('Feature dimension mismatch')
    for phase in ('1', '2', '3', '4'):
        e = bundle['evidence'][phase]
        if (bundle['offsets'][phase] < 0 or len(bundle['baseline'][phase]) != 3
                or sorted(bundle['baseline'][phase]) != bundle['baseline'][phase]
                or e['targets'] < 500 or e['days'] < 20 or e['candidate']['coverage'] < .75
                or e['gain_family_adjusted_interval'][0] <= 0 or e['price_range_gate_passed'] is not True):
            raise ValueError('Price range evidence contract failed')
    p = bundle['partitions']
    if not p['trained_through_us'] < p['calibrated_through_us'] < p['test_end_us']:
        raise ValueError('Invalid price chronology')
    if not math.isfinite(bundle['tick_size']) or bundle['tick_size'] <= 0:
        raise ValueError('Invalid price tick')
    return bundle


def point_forecast(bundle, rows, now, tick):
    from .forecast import clean_bars
    if tick != bundle['tick_size'] or now <= bundle['partitions']['test_end_us']:
        return None
    if now-bundle['partitions']['test_end_us'] > 120*86400_000_000: return None
    bars = clean_bars(rows, now)
    parent = now//PARENT*PARENT
    context = [b for b in bars if b['end_us'] <= parent][-CONTEXT:]
    prefix = [b for b in bars if b['start_us'] >= parent]
    f = advanced_features(context, prefix, tick)
    if not f or not 0 <= now-f['prefix_end_us'] <= 45_000_000: return None
    if sum(v < lo or v > hi for v, lo, hi in zip(f['values'], bundle['feature_low'], bundle['feature_high'])) > 6:
        return None
    phase = str(f['completed_minutes'])
    low, mid, high = sorted(predict_numeric(m, f['values']) for m in bundle['models'])
    offset = bundle['offsets'][phase]; mark, scale = f['mark'], f['scale']
    low = max(tick, mark+scale*(low-offset)); mid = max(tick, mark+scale*mid)
    high = max(mid, mark+scale*(high+offset))
    base = [max(tick, mark+scale*v) for v in bundle['baseline'][phase]]
    return dict(id=digest([bundle['study_id'], parent, phase]), study_id=bundle['study_id'],
        model_version=bundle['version']+':'+bundle['study_id'], instrument='delta:PAXGUSD', timeframe='5m',
        status='experimental', issued_us=now, origin_end_us=parent, parent_start_us=parent,
        as_of_us=f['prefix_end_us'], completed_minutes=f['completed_minutes'], valid_until_us=min(parent+PARENT, f['prefix_end_us']+90_000_000),
        reference_close=mark, mark=mark, tick_size=tick, first_unopened_step=2,
        points=[dict(step=2, start_us=parent+PARENT, end_us=parent+2*PARENT,
            lower=low, close=mid, upper=high, unopened_at_issue=True,
            baseline_lower=base[0], baseline_close=base[1], baseline_upper=base[2])],
        input_hash=digest(context+prefix), input_last_received_us=max(b.get('received_us', 0) for b in context+prefix),
        evidence=bundle['evidence'][phase], nominal_coverage=.8,
        basis='Completed-minute conditional close quantiles; separate prior calibration. Historical revisions, exploratory evidence.',
        target_kind='closing_price_only', directional_accuracy_established=False, execution_eligible=False)


class PriceRanges:
    def __init__(self, store, started_us, root='data/forecast-research'):
        self.db = store.db; self.started_us = started_us; self.root = Path(root)
        self.bundle = None; self.stamp = None; self.current = None; self.error = None; self.last_minute = None
        self.quality = []
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS price_range_issues(
            seq INTEGER PRIMARY KEY,id TEXT UNIQUE NOT NULL,study_id TEXT NOT NULL,
            parent_start_us INTEGER NOT NULL,phase INTEGER NOT NULL,end_us INTEGER NOT NULL,body BLOB NOT NULL,
            UNIQUE(study_id,parent_start_us,phase));
          CREATE TABLE IF NOT EXISTS price_range_outcomes(
            seq INTEGER PRIMARY KEY,run_id TEXT UNIQUE NOT NULL,body BLOB NOT NULL);
          CREATE INDEX IF NOT EXISTS price_range_end ON price_range_issues(end_us);
        ''')

    def refresh(self):
        path = self.root/'price-range-current.json'
        if not path.is_file(): return
        stamp = path.stat().st_mtime_ns
        if stamp == self.stamp: return
        try:
            if path.stat().st_size > 8192: raise ValueError('Price manifest budget')
            manifest = json.loads(path.read_text(encoding='utf-8'))
            directory = (self.root/manifest['directory']).resolve(); artifact = (directory/manifest['file']).resolve()
            if (manifest.get('execution_eligible') is not False or directory.parent != self.root.resolve()
                    or artifact.parent != directory or artifact.stat().st_size > 256*1024):
                raise ValueError('Invalid price artifact location')
            raw = artifact.read_bytes()
            if hashlib.sha256(raw).hexdigest() != manifest['sha256']: raise ValueError('Price artifact hash mismatch')
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f: body = f.read(1024*1024+1)
            if len(body) > 1024*1024: raise ValueError('Price artifact expansion budget')
            bundle = validate(json.loads(body))
            if bundle['study_id'] != manifest['study_id']: raise ValueError('Price identity mismatch')
            self.bundle = bundle; self.stamp = stamp; self.current = None; self.last_minute = None; self.error = None
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            self.bundle = None; self.current = None; self.error = 'Conditional price model failed integrity checks.'

    def update(self, rows, now, tick):
        from .forecast import clean_bars
        bars = clean_bars(rows, now)
        if not bars or self.last_minute == bars[-1]['end_us']: return
        self.last_minute = bars[-1]['end_us']; self.resolve(bars, now)
        run = point_forecast(self.bundle, bars, now, tick) if self.bundle else None
        self.current = None
        if not run: return
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO price_range_issues(id,study_id,parent_start_us,phase,end_us,body) VALUES(?,?,?,?,?,?)',
                (run['id'], run['study_id'], run['parent_start_us'], run['completed_minutes'], run['points'][0]['end_us'],
                 gzip.compress(canonical(run).encode(), compresslevel=3)))
        row = self.db.execute('SELECT body FROM price_range_issues WHERE id=?', (run['id'],)).fetchone()
        self.current = json.loads(gzip.decompress(row[0]))

    def resolve(self, bars, now):
        rows = self.db.execute('SELECT i.id,i.body FROM price_range_issues i LEFT JOIN price_range_outcomes o ON o.run_id=i.id '
            'WHERE o.run_id IS NULL AND i.end_us BETWEEN ? AND ? ORDER BY i.seq DESC LIMIT 80',
            (now-86400_000_000, now-30_000_000)).fetchall()
        by_start = {b['start_us']: b for b in bars}
        for identifier, body in rows:
            run = json.loads(gzip.decompress(body)); p = run['points'][0]
            minutes = [by_start.get(s) for s in range(p['start_us'], p['end_us'], MINUTE)]
            known = all(b and b['end_us'] == s+MINUTE for b, s in zip(minutes, range(p['start_us'], p['end_us'], MINUTE)))
            if not known and now < p['end_us']+10*MINUTE: continue
            out = dict(status='resolved' if known else 'unknown_gap', phase=run['completed_minutes'],
                study_id=run['study_id'], scored_us=now,
                observation_mode='forward' if run['issued_us'] >= self.started_us else 'after_restart_reconstruction')
            if known:
                actual = minutes[-1]['close']; out['actual'] = actual
                for prefix in ('', 'baseline_'):
                    lo, mid, hi = (p[prefix+k] for k in ('lower', 'close', 'upper'))
                    out[prefix+'absolute_error'] = abs(actual-mid)
                    out[prefix+'coverage'] = lo <= actual <= hi
                    out[prefix+'interval_score'] = hi-lo+10*max(lo-actual, 0)+10*max(actual-hi, 0)
            with self.db:
                self.db.execute('INSERT OR IGNORE INTO price_range_outcomes(run_id,body) VALUES(?,?)',
                    (identifier, gzip.compress(canonical(out).encode(), compresslevel=3)))
        if rows or not self.quality:
            groups = {}
            for (body,) in self.db.execute('SELECT body FROM price_range_outcomes ORDER BY seq DESC LIMIT 400'):
                item = json.loads(gzip.decompress(body))
                if item['status'] == 'resolved' and item['observation_mode'] == 'forward':
                    groups.setdefault((item['study_id'], item['phase']), []).append(item)
            self.quality = [dict(study_id=study, phase=phase, count=len(items),
                coverage=sum(r['coverage'] for r in items)/len(items),
                interval_score=sum(r['interval_score'] for r in items)/len(items),
                baseline_interval_score=sum(r['baseline_interval_score'] for r in items)/len(items))
                for (study, phase), items in groups.items()]

    def snapshot(self, instrument, frame, now):
        run = self.current
        if (instrument != 'delta:PAXGUSD' or frame != '5m' or not run or run['issued_us'] > now
                or run['valid_until_us'] <= now or run['parent_start_us'] != now//PARENT*PARENT):
            return dict(status='unavailable', message=self.error or 'Waiting for a matching conditional price range.', execution_eligible=False)
        result = copy.deepcopy(run)
        result['forward_quality'] = copy.deepcopy(next((r for r in self.quality
            if r['study_id'] == run['study_id'] and r['phase'] == run['completed_minutes']), None))
        return result
