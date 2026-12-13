"""Versioned joint next-candle / OHLC trajectory inference; no order authority.

The fitted colour distribution reweights intact historical paths. Consequently
the displayed colour odds, close quantiles and scenario shares describe the same
weighted sample, rather than unrelated models. Serving needs only the stdlib.
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

from .models import canonical, digest
from .research_features import calibrated, portable_predict

VERSION = 'joint-trajectory-v1'
SCHEMA = 'candlex-joint-trajectory-v1'
MINUTE = 60_000_000
PERIOD = 5 * MINUTE
CONTEXT = 240
KEYS = ('open', 'high', 'low', 'close')
CLASSES = ('down', 'flat', 'up')
FEATURE_NAMES = [f'{n}m_{key}' for n in (5, 15, 30, 60, 120, 240)
    for key in ('return', 'range', 'location', 'volatility', 'relative_volume')] + [
    'phase', 'prefix_body', 'prefix_range', 'prefix_location', 'prefix_volume',
    'last_minute_body', 'last_minute_range', 'prefix_traded_fraction',
    'hour_sin', 'hour_cos', 'missing_volume']


def valid(row):
    try:
        o, h, l, c = (float(row[k]) for k in KEYS)
        v = row.get('volume')
        return (all(math.isfinite(x) and x > 0 for x in (o, h, l, c))
            and l <= min(o, c) <= max(o, c) <= h and v is not None
            and math.isfinite(float(v)) and float(v) >= 0
            and (float(v) > 0 or o == h == l == c))
    except (TypeError, ValueError, KeyError):
        return False


def features(context, prefix, parent):
    """Same feature function for fit and serve. Empty minutes are not opens."""
    if len(context) < CONTEXT or not 0 <= len(prefix) <= 4:
        return None
    context = context[-CONTEXT:]
    rows = context + prefix
    start = parent - CONTEXT * MINUTE
    if any(not valid(r) or r['start_us'] != start + i * MINUTE
           or r['end_us'] != start + (i + 1) * MINUTE for i, r in enumerate(rows)):
        return None
    ranges = [max(float(b['high'])-float(b['low']), abs(float(b['high'])-float(a['close'])),
                  abs(float(b['low'])-float(a['close']))) for a, b in zip(context[-61:], context[-60:])]
    scale = max(sum(ranges) / len(ranges) * math.sqrt(5), float(context[-1]['close']) * 1e-7)
    previous = float(context[-1]['close'])
    volume = sum(float(r['volume']) for r in context) / CONTEXT
    values = []
    for n in (5, 15, 30, 60, 120, 240):
        window = context[-n:]
        traded = [r for r in window if float(r['volume']) > 0] or window
        low, high = min(float(r['low']) for r in traded), max(float(r['high']) for r in traded)
        changes = [float(b['close'])-float(a['close']) for a, b in zip(window, window[1:])]
        values.extend([(previous-float(traded[0]['open']))/(scale*math.sqrt(n/5)),
            (high-low)/(scale*math.sqrt(n/5)), (previous-low)/max(scale*.01, high-low)-.5,
            math.sqrt(sum(v*v for v in changes)/max(1, len(changes)))/scale,
            math.log1p(sum(float(r['volume']) for r in window)/max(1., n*volume))])
    traded = [r for r in prefix if float(r['volume']) > 0]
    mark = float(prefix[-1]['close']) if prefix else previous
    opening = float(traded[0]['open']) if traded else previous
    low = min(float(r['low']) for r in traded) if traded else mark
    high = max(float(r['high']) for r in traded) if traded else mark
    last = prefix[-1] if prefix else context[-1]
    angle = (parent // MINUTE % 1440) / 1440 * 2 * math.pi
    values.extend([len(prefix)/5, (mark-opening)/scale, (high-low)/scale,
        (mark-low)/max(scale*.01, high-low)-.5 if prefix else 0.,
        math.log1p(sum(float(r['volume']) for r in prefix)/max(1., len(prefix)*volume)),
        (float(last['close'])-float(last['open']))/scale, (float(last['high'])-float(last['low']))/scale,
        len(traded)/max(1, len(prefix)), math.sin(angle), math.cos(angle), 0.])
    return dict(values=values, scale=scale, mark=mark, previous=previous,
        opening=opening, high=high, low=low, has_trade=bool(traded), phase=len(prefix), as_of_us=parent+len(prefix)*MINUTE)


def named(values):
    return dict(zip(CLASSES, (float(v) for v in values)))


def infer(bundle, f):
    head = bundle['head']
    fitted = calibrated(portable_predict(head['model'], f['values']), head['temperature'])
    p = [head['weight']*a+(1-head['weight'])*b for a,b in zip(fitted, head['prior'])]
    return p


def validate_head(model, depth=0):
    kind=model['kind']; n=len(FEATURE_NAMES)
    if kind=='ensemble':
        if (depth>=1 or not 1<=len(model['members'])<=3 or len(model['weights'])!=len(model['members'])
            or any(w<0 for w in model['weights']) or abs(sum(model['weights'])-1)>1e-8):
            raise ValueError('Invalid ensemble')
        for member in model['members']:validate_head(member,depth+1)
        return
    classes=model['classes'];outputs=1 if len(classes)==2 else len(classes)
    if not classes or len(set(classes))!=len(classes) or any(c not in (0,1,2) for c in classes):
        raise ValueError('Invalid classes')
    if kind=='logistic':
        if (len(model['mean'])!=n or len(model['scale'])!=n or any(s<=0 for s in model['scale'])
            or len(model['coefficients'])!=outputs or len(model['intercepts'])!=outputs
            or any(len(row)!=n for row in model['coefficients'])):
            raise ValueError('Invalid linear model')
    elif kind=='trees':
        if len(model['baseline'])!=outputs or not 1<=len(model['stages'])<=128:
            raise ValueError('Invalid tree budget')
        for stage in model['stages']:
            if len(stage)!=outputs:raise ValueError('Invalid tree outputs')
            for nodes in stage:
                if not 1<=len(nodes)<=31:raise ValueError('Invalid tree size')
                def walk(i,visited):
                    if not isinstance(i,int) or i in visited or not 0<=i<len(nodes) or len(visited)>16:
                        raise ValueError('Invalid tree path')
                    node=nodes[i]
                    if len(node)!=6 or not isinstance(node[5],bool):raise ValueError('Invalid node')
                    if not node[5]:
                        if not isinstance(node[1],int) or not 0<=node[1]<n:raise ValueError('Invalid feature')
                        walk(node[3],visited|{i});walk(node[4],visited|{i})
                walk(0,set())
    else:raise ValueError('Unsupported numeric model')


def scenarios(bundle, f, parent, now):
    """Match real minute prefixes, then calibrate the shared path masses."""
    x = [(v-m)/s for v,m,s in zip(f['values'], bundle['mean'], bundle['std'])]
    candidates = []
    for item in bundle['library']:
        v = item['features'][f['phase']]
        distance = sum((a-b)**2 for a,b in zip(x, v))/len(x)
        candidates.append((distance, item))
    candidates.sort(key=lambda p:p[0])
    chosen = []
    for distance, item in candidates:
        if all(abs(item['parent_us']-other['parent_us']) >= 6*PERIOD for _,other in chosen):
            chosen.append((distance,item))
        if len(chosen) == 64:
            break
    if len(chosen) < 24:
        raise ValueError('Too few distinct, complete historical paths')
    # Retain observed support for rare flat candles without inventing a path.
    for cls in range(3):
        if not any(item['label']==cls for _,item in chosen):
            extra = next((v for v in candidates if v[1]['label']==cls
                          and all(abs(v[1]['parent_us']-o['parent_us'])>=6*PERIOD for _,o in chosen)), None)
            if extra:
                chosen.append(extra)
    bandwidth = max(.1, chosen[min(31, len(chosen)-1)][0])
    weights = [math.exp(-min(30., d/bandwidth)) for d,_ in chosen]
    total = sum(weights); weights = [v/total for v in weights]
    raw_mass = [sum(w for w,(_,s) in zip(weights,chosen) if s['label']==k) for k in range(3)]
    desired = infer(bundle, f)
    supported = [p if mass>0 else 0. for p,mass in zip(desired,raw_mass)]
    total = sum(supported)
    supported = [p/total for p in supported]
    tilted = [w*supported[s['label']]/raw_mass[s['label']] for w,(_,s) in zip(weights,chosen)]
    # A rare analogue cannot acquire most of the forecast mass on its own.
    # Back off continuously; the final displayed odds are recomputed below.
    strength = 1.
    while 1/sum(w*w for w in tilted) < 12 and strength > 1/128:
        strength /= 2
        tilted = [(1-strength)*w+strength*w*supported[s['label']]/raw_mass[s['label']]
                  for w,(_,s) in zip(weights,chosen)]
    weights = tilted
    paths = []
    for _,item in chosen:
        # All OHLC values in a path use the same affine transform. The anchor
        # is its ACTUAL historical prefix close, never a Gaussian bridge.
        anchor = item['marks'][f['phase']]
        path = [{k: f['mark']+f['scale']*(row[j]-anchor) for j,k in enumerate(KEYS)} for row in item['path']]
        if any(p['low'] <= 0 for p in path):
            raise ValueError('Projected prices leave the positive domain')
        if f['phase'] and f['has_trade']:
            path[0]['open'] = f['opening']
            path[0]['high'] = max(path[0]['high'],f['high'],path[0]['open'],path[0]['close'])
            path[0]['low'] = min(path[0]['low'],f['low'],path[0]['open'],path[0]['close'])
        paths.append(path)
    from .live_forecast import weighted_quantile
    from .forecast_paths import representatives
    points = []
    for step in range(6):
        values = {k:[p[step][k] for p in paths] for k in KEYS}
        median = {k:weighted_quantile(v,weights,.5) for k,v in values.items()}
        median['high'] = max(median.values()); median['low'] = min(median.values())
        labels = [2 if p[step]['close']>p[step]['open'] else 0 if p[step]['close']<p[step]['open'] else 1 for p in paths]
        if step == 1:
            labels = [item['label'] for _,item in chosen]
        colour = [sum(w for w,label in zip(weights,labels) if label==k) for k in range(3)]
        move = [2 if v>f['mark']+bundle['tick_size'] else 0 if v<f['mark']-bundle['tick_size'] else 1 for v in values['close']]
        movement = [sum(w for w,label in zip(weights,move) if label==k) for k in range(3)]
        points.append(dict(step=step+1, **median, start_us=parent+step*PERIOD,end_us=parent+(step+1)*PERIOD,
            unopened_at_issue=step>=1, lower=weighted_quantile(values['close'],weights,.1),
            upper=weighted_quantile(values['close'],weights,.9),inner_lower=weighted_quantile(values['close'],weights,.25),
            inner_upper=weighted_quantile(values['close'],weights,.75),candle_probabilities=named(colour),
            probabilities=named(movement),baseline_candle_probabilities=named(bundle['head']['prior']),
            baseline_probabilities={'up':0.,'flat':1.,'down':0.},candle_deadband=0.))
    padding=bundle.get('envelope_padding',{}).get(str(f['phase']),0.)*f['scale']
    for point in points:
        point['lower']=max(f['mark']*1e-6,point['lower']-padding)
        point['upper']+=padding
    return dict(points=points,scenarios=representatives(paths,weights,f['mark'],max(bundle['tick_size'],f['scale']*.25),parent,PERIOD),
        sample_count=len(paths), effective_sample_count=1/sum(w*w for w in weights),
        colour_reweight_strength=strength, unsupported_colour_mass=sum(p for p,m in zip(desired,raw_mass) if m==0),
        nearest_context_distance=candidates[0][0],
        envelope_calibrated=bool(bundle.get('envelope_padding')),
        path_basis='Whole historical OHLC paths conditioned on observed completed-minute prefixes. Bands include a separate chronological residual calibration; not an exact route.')


def forecast(bundle, rows, now, tick):
    if not math.isfinite(tick) or tick<=0 or abs(tick-bundle['tick_size'])>1e-9:
        raise ValueError('Venue tick no longer matches the trained contract')
    if now <= bundle['history_end_us'] or now-bundle['history_end_us'] > 30*86400_000_000:
        raise ValueError('Model history is outside its serving window')
    parent = now//PERIOD*PERIOD
    latest = {}
    for r in rows:
        if r.get('complete') and r['end_us']<=now and r.get('received_us',0)<=now:
            if r.get('received_us',0)>=latest.get(r['start_us'],{}).get('received_us',0):
                latest[r['start_us']]=r
    context = [latest[t] for t in range(parent-CONTEXT*MINUTE,parent,MINUTE) if t in latest]
    prefix = [latest[t] for t in range(parent,parent+4*MINUTE,MINUTE) if t in latest]
    f = features(context,prefix,parent)
    if not f or now-f['as_of_us']>90_000_000:
        raise ValueError('Waiting for a complete, fresh minute prefix')
    if sum(v<lo or v>hi for v,lo,hi in zip(f['values'],bundle['low'],bundle['high']))>8:
        raise ValueError('Current inputs are outside the trained context range')
    result = scenarios(bundle,f,parent,now)
    return dict(id=digest([VERSION,bundle['id'],parent,f['phase']]),model_version=VERSION+':'+bundle['id']+':m'+str(f['phase']),
        bundle_id=bundle['id'],instrument=bundle['instrument'],timeframe='5m',status='experimental',
        origin_end_us=parent,parent_start_us=parent,issued_us=now,as_of_us=f['as_of_us'],completed_minutes=f['phase'],
        valid_until_us=min(parent+PERIOD,f['as_of_us']+90_000_000),forecast_horizon_end_us=parent+6*PERIOD,
        first_unopened_step=2,scored_steps=[2,3,6],reference_close=f['mark'],mark=f['mark'],tick_size=tick,candle_deadband=0.,
        price_basis='venue_trades',target_kind='literal_candle_colour_and_joint_path',
        input_hash=digest(context+prefix),input_last_received_us=max(r.get('received_us',0) for r in context+prefix),
        history_end_us=bundle['history_end_us'],history_fingerprint=bundle['history_fingerprint'],
        development_evidence=bundle['evidence'],validation_status='experimental_forward_validation_pending',
        execution_eligible=False,directional_accuracy_established=False,**result)


class TrajectoryModels:
    """Small hash-checked bundles, lazy loaded and inferred in the worker."""
    def __init__(self, root='data/forecast-joint-v1'):
        self.root=Path(root); self.bundles={}; self.cache={}; self.errors={}; self.stamp=None

    def refresh(self):
        pointer=self.root/'current.json'
        if not pointer.is_file() or pointer.stat().st_mtime_ns==self.stamp:
            return
        try:
            if pointer.stat().st_size>8192:
                raise ValueError('Manifest budget exceeded')
            manifest=json.loads(pointer.read_text(encoding='utf-8')); result={}
            for market,ref in manifest['models'].items():
                path=(self.root/ref['file']).resolve()
                if path.parent!=self.root.resolve() or path.stat().st_size>6*1024*1024:
                    raise ValueError('Invalid trajectory artifact')
                raw=path.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=ref['sha256']:
                    raise ValueError('Trajectory hash mismatch')
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as source:
                    body=source.read(20*1024*1024+1)
                if len(body)>20*1024*1024:
                    raise ValueError('Trajectory expansion budget exceeded')
                b=json.loads(body)
                if (b['schema']!=SCHEMA or b['instrument']!=market or market not in ('delta:BTCUSD','delta:PAXGUSD')
                    or b['execution_eligible'] is not False or b['feature_names']!=FEATURE_NAMES
                    or b['id']!=ref['id'] or not 24<=len(b['library'])<=1600):
                    raise ValueError('Invalid trajectory model contract')
                # Round-trip rejects NaN/Infinity before they reach the chart.
                json.dumps(b,allow_nan=False)
                for item in b['library']:
                    if (len(item['features'])!=5 or any(len(v)!=len(FEATURE_NAMES) for v in item['features'])
                        or len(item['marks'])!=5 or len(item['path'])!=6 or any(len(v)!=4 for v in item['path'])
                        or item['label'] not in (0,1,2) or item['parent_us']+6*PERIOD>b['history_end_us']):
                        raise ValueError('Invalid or future trajectory sample')
                if (len(b['mean'])!=len(FEATURE_NAMES) or len(b['std'])!=len(FEATURE_NAMES)
                    or len(b['low'])!=len(FEATURE_NAMES) or len(b['high'])!=len(FEATURE_NAMES)
                    or any(v<=0 for v in b['std']) or not 0<=b['head']['weight']<=1
                    or not .5<=b['head']['temperature']<=5):
                    raise ValueError('Invalid fitted parameters')
                validate_head(b['head']['model'])
                prior=b['head']['prior']
                if len(prior)!=3 or any(p<0 or p>1 for p in prior) or abs(sum(prior)-1)>1e-8:
                    raise ValueError('Invalid class prior')
                result[market]=b
            self.bundles=result;self.cache.clear();self.errors.clear();self.stamp=pointer.stat().st_mtime_ns
        except (OSError,EOFError,ValueError,KeyError,TypeError):
            self.bundles.clear();self.cache.clear()
            self.errors={'delta:BTCUSD':'Joint forecast integrity check failed.','delta:PAXGUSD':'Joint forecast integrity check failed.'}

    def calculate(self, market, rows, now, tick):
        bundle=self.bundles.get(market)
        if not bundle:
            return None
        try:
            return forecast(bundle,rows,now,tick)
        except ValueError as error:
            self.errors[market]=str(error)
            return None

    def snapshot(self, market, frame, now):
        value=copy.deepcopy(self.cache.get(market)) if frame=='5m' else None
        if not value:
            return dict(status='unavailable',message=self.errors.get(market,'Joint model is preparing.'),server_us=now,execution_eligible=False)
        if now>=value['valid_until_us']:
            value['status']='input_stale'
        value['server_us']=now
        return value
