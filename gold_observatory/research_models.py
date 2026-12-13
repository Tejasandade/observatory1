"""Safe numeric shadow-model inference. No numpy, sklearn, torch or pickle."""
import copy
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

from .models import digest
from .research_features import FEATURE_NAMES, FRAMES, features, calibrated, portable_predict
from .forecast_paths import representatives, level_outcomes


def distribution(values, band):
    counts = {'up': 1., 'flat': 1., 'down': 1.}
    for v in values:
        counts['up' if v > band else 'down' if v < -band else 'flat'] += 1
    return {k: v/(len(values)+3) for k,v in counts.items()}


def named(values):
    return {'down': values[0], 'flat': values[1], 'up': values[2]}


def validate_bundle(bundle):
    if (bundle.get('schema') != 'candlex-shadow-v1' or bundle.get('instrument') != 'delta:PAXGUSD'
            or bundle.get('timeframe') not in FRAMES or bundle.get('feature_names') != FEATURE_NAMES
            or bundle.get('execution_eligible') is not False or bundle.get('promotion_status') != 'shadow_only'):
        raise ValueError('Invalid shadow model contract')
    def finite(value):
        if isinstance(value, dict):
            for v in value.values(): finite(v)
        elif isinstance(value, list):
            for v in value: finite(v)
        elif isinstance(value, (float,int)) and not math.isfinite(value):
            raise ValueError('Non-finite shadow model value')
    finite(bundle)
    for name in ('feature_mean','feature_scale','feature_low','feature_high'):
        if len(bundle[name]) != len(FEATURE_NAMES):
            raise ValueError('Invalid feature dimension')
    models=[]
    for head in [*bundle['heads'].values(), *bundle['price_heads'].values()]:
        model=head['model']
        if model.get('kind')=='ensemble':
            members,weights=model['members'],model['weights']
            if (not 1<=len(members)<=3 or len(members)!=len(weights) or any(w<0 for w in weights)
                    or abs(sum(weights)-1)>1e-9 or any(m.get('kind') not in ('prior','logistic','trees') for m in members)):
                raise ValueError('Invalid numeric ensemble')
            models.extend(members)
        else:models.append(model)
    for model in models:
        kind = model['kind']
        if kind not in ('prior','logistic','trees','zero','ridge'):
            raise ValueError('Unknown numeric predictor')
        if kind in ('logistic','ridge'):
            if len(model['mean']) != 16 or len(model['scale']) != 16 or any(v <= 0 for v in model['scale']):
                raise ValueError('Invalid predictor scaler')
            rows = model['coefficients'] if kind == 'logistic' else [model['coefficients']]
            if any(len(r) != 16 for r in rows): raise ValueError('Invalid coefficients')
        if kind in ('logistic','trees') and (not model['classes'] or len(set(model['classes'])) != len(model['classes']) or any(c not in (0,1,2) for c in model['classes'])):
            raise ValueError('Invalid class mapping')
        if kind == 'trees':
            if len(model['stages']) > 100: raise ValueError('Tree budget exceeded')
            for stage in model['stages']:
                if len(stage) != len(model['baseline']): raise ValueError('Tree class mismatch')
                for nodes in stage:
                    if not 1 <= len(nodes) <= 64: raise ValueError('Tree node budget exceeded')
                    for i, (_, feature, _, left, right, leaf) in enumerate(nodes):
                        if not leaf and (feature not in range(16) or not i < left < len(nodes) or not i < right < len(nodes)):
                            raise ValueError('Invalid tree edge')
    if not 16 <= len(bundle['path_library']) <= 256:
        raise ValueError('Invalid path library budget')
    maximum = FRAMES[bundle['timeframe']]['maximum_step']
    for path in bundle['path_library']:
        if len(path['features']) != 16 or len(path['points']) != maximum or path['origin_end_us'] >= bundle['partitions']['trained_through_us']:
            raise ValueError('Invalid training path provenance')
    return bundle


class ResearchModels:
    def __init__(self, root='data/forecast-research'):
        self.root = Path(root)
        self.models = {};self.cache = {};self.paths = {};self.error = None;self.stamp = None
        self.evidence = {}

    def refresh(self):
        evidence_file=self.root/'evidence-current.json'
        try:
            if evidence_file.is_file() and evidence_file.stat().st_size<=32768:
                value=json.loads(evidence_file.read_text(encoding='utf-8'))
                if value.get('schema')!='candlex-evidence-v1':raise ValueError('Invalid evidence schema')
                for row in value['frames'].values():
                    if (not isinstance(row['origins'],int) or row['origins']<1
                            or not all(math.isfinite(row[k]) and 0<=row[k]<=2 for k in ('brier','baseline_brier'))):
                        raise ValueError('Invalid evidence scores')
                self.evidence=value
        except (ValueError,KeyError,OSError,TypeError):
            self.evidence={}
        pointer = self.root/'current.json'
        if not pointer.is_file(): return
        stamp = pointer.stat().st_mtime_ns
        if stamp == self.stamp: return
        try:
            if pointer.stat().st_size > 16384: raise ValueError('Shadow manifest exceeds budget')
            manifest = json.loads(pointer.read_text(encoding='utf-8'))
            if manifest.get('execution_eligible') is not False or manifest.get('schema') != 'candlex-shadow-v1':
                raise ValueError('Shadow manifest permission mismatch')
            directory = (self.root/manifest['directory']).resolve()
            if directory.parent != self.root.resolve(): raise ValueError('Shadow path outside research root')
            loaded = {}
            for frame, metadata in manifest['files'].items():
                path = (directory/metadata['file']).resolve()
                if path.parent != directory or frame not in FRAMES or path.stat().st_size > 4*1024**2:
                    raise ValueError('Invalid shadow artifact location or size')
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != metadata['sha256']:
                    raise ValueError('Shadow artifact hash mismatch')
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as source:
                    body = source.read(12*1024**2+1)
                if len(body) > 12*1024**2: raise ValueError('Shadow artifact decompression budget exceeded')
                bundle = validate_bundle(json.loads(body))
                if bundle['timeframe'] != frame or bundle['study_id'] != manifest['study_id']:
                    raise ValueError('Shadow identity mismatch')
                loaded[frame] = bundle
            self.models = loaded;self.error = None;self.stamp = stamp
        except (ValueError,KeyError,OSError,TypeError):
            self.error = 'Research artifact failed integrity checks; shadow forecasts paused.'
            self.models = {};self.cache = {};self.paths = {}

    def predict(self, rows, instrument, frame, issued_us, tick):
        from .forecast import clean_bars
        bundle = self.models.get(frame)
        if not bundle or instrument != 'delta:PAXGUSD': return None
        if abs(tick-bundle['tick_size']) > 1e-9: return None
        bars = clean_bars(rows, issued_us)
        f = features(bars, tick)
        duration = FRAMES[frame]['seconds']*1_000_000
        if not f or not 0 <= issued_us-bars[-1]['end_us'] < duration: return None
        previous = self.cache.get((instrument,frame))
        if previous and previous['origin_end_us']==bars[-1]['end_us'] and previous.get('study_id')==bundle['study_id']:
            return copy.deepcopy(previous)
        if not bundle['partitions']['calibrated_through_us'] < issued_us or issued_us-bundle['partitions']['calibrated_through_us'] > 120*86400_000_000:
            return None
        drift = sum(v < lo or v > hi for v,lo,hi in zip(f['values'][:12],bundle['feature_low'][:12],bundle['feature_high'][:12]))
        if drift > 5: return None
        maximum = FRAMES[frame]['maximum_step'];reference = f['reference'];scale = f['scale']
        selected = sorted(bundle['path_library'], key=lambda p:sum(((a-b)/max(s,.01))**2 for a,b,s in zip(f['values'],p['features'],bundle['feature_scale'])))[:48]
        samples = [[{k:max(reference*1e-6,reference+scale*p[k]) for k in ('open','high','low','close')} for p in path['points']] for path in selected]
        weights = [1/len(samples)]*len(samples)
        points = []
        for h in range(1,maximum+1):
            price_head = bundle['price_heads'][str(h)];head = bundle['heads'].get('direction_'+str(h))
            delta = portable_predict(price_head['model'],f['values'])
            close = max(tick,reference+delta*scale)
            probs = named(calibrated(portable_predict(head['model'],f['values']),head['temperature'])) if head else distribution([p[h-1]['close']-reference for p in samples],f['neutral_band'])
            candle_head = bundle['heads']['candle_2'] if h == 2 else None
            candle = named(calibrated(portable_predict(candle_head['model'],f['values']),candle_head['temperature'])) if candle_head else distribution([p[h-1]['close']-p[h-1]['open'] for p in samples],tick)
            base = named(head['baseline']) if head else probs
            points.append({'step':h,'start_us':bars[-1]['end_us']+(h-1)*duration,'end_us':bars[-1]['end_us']+h*duration,
                           'close':close,'lower':max(tick,close-price_head['radius80']*scale),'upper':close+price_head['radius80']*scale,
                           'inner_lower':max(tick,close-price_head['radius50']*scale),'inner_upper':close+price_head['radius50']*scale,
                           'unopened_at_issue':bars[-1]['end_us']+(h-1)*duration>=issued_us,
                           'probabilities':probs,'candle_probabilities':candle,'baseline_probabilities':base,
                           'baseline_candle_probabilities':named(bundle['heads']['candle_2']['baseline']),
                           'direction_probability_basis':'fitted_calibration' if head else 'historical_scenario',
                           'direction_deadband':f['neutral_band'],
                           'candle_probability_basis':'fitted_calibration' if candle_head else 'historical_scenario',
                           'candle_evidence':candle_head['test'] if candle_head else None,
                           'candle_research_gate_passed':bool(candle_head and candle_head['research_gate_passed']),
                           'evidence':head['test'] if head else None,'research_gate_passed':bool(head and head['research_gate_passed']),
                           'interval_test':price_head['test']})
        run = {'id':digest([bundle['study_id'],frame,bars[-1]['end_us'],'atr-target-v2']),'model_version':bundle['version']+':'+bundle['study_id']+':atr-target-v2',
               'study_id':bundle['study_id'],'instrument':instrument,'timeframe':frame,'status':'experimental',
               'issued_us':issued_us,'origin_end_us':bars[-1]['end_us'],'valid_until_us':bars[-1]['end_us']+maximum*duration,
               'reference_close':reference,'tick_size':tick,'first_unopened_step':2,'points':points,
               'scored_steps':[h for h in FRAMES[frame]['steps'] if h>=2],
               'scenarios':representatives(samples,weights,reference,max(tick,scale*.25),bars[-1]['end_us'],duration),
               'sample_count':len(samples),'input_hash':digest(bars),'input_last_received_us':max(b['received_us'] for b in bars),
               'partitions':bundle['partitions'],'feature_drift_count':drift,
               'research_gate_passed':bundle['research_gate_passed'],'execution_eligible':False,
               'validation_status':'shadow_only_not_live_validated',
               'basis':'Chronological selection, separate temperature calibration and final test on downloaded revisions. Intact training-path representatives are illustrations, not calibrated path probabilities. No orders.'}
        self.paths[(instrument,frame)] = (run['id'],samples,weights)
        return run

    def probe(self, run, level, invalidation=None, last_step=6):
        source = self.paths.get((run['instrument'],run['timeframe']))
        if not source or source[0] != run['id']: return None
        value = level_outcomes(source[1],source[2],run['reference_close'],level,invalidation,2,last_step)
        value['reference_basis'] = 'Saved forecast reference, not the current live quote'
        return value

    def snapshot(self, instrument, frame, now):
        result = copy.deepcopy(self.cache.get((instrument,frame)))
        if self.error: return {'status':'error','message':self.error,'execution_eligible':False}
        if result:
            if self.evidence.get('study_id')==result.get('study_id'):
                result['later_evaluation']={**self.evidence['frames'].get(frame,{}),
                    'window':self.evidence['window'],'basis':self.evidence['basis']}
            if now >= result['origin_end_us']+FRAMES[frame]['seconds']*1_000_000:
                result.update(status='input_stale',message='Waiting for a newer completed research input.')
            result['server_us'] = now
            return result
        return {'status':'unavailable','message':'Research models support PAXG 5m/15m after an isolated study is published. Missing or out-of-support context pauses the candidate.','execution_eligible':False,'server_us':now}
