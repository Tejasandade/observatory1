"""Frozen calibration candidate, separate from live inference and orders.

Already exposed ledger records are development data. Only predictions sealed
before future targets open can provide prospective evidence for this candidate.
"""
import json
import math
import sqlite3
import statistics
from collections import Counter
from pathlib import Path

from .models import digest
from .storage_health import unpack_raw

VERSION='forecast-calibration-shadow-v1'
CLASSES=('up','flat','down')
PARAMETERS={'minimum_records':250,'prior_fraction':.5,'fit_end_fraction':.75,
            'probability_ridge':5.,'path_shrink_pseudo_observations':25,
            'interval':[.1,.9],'source_model':'multiscale-ohlc-v2'}


def probabilities(p):
    return isinstance(p,dict) and set(p)==set(CLASSES) and all(type(p[k]) in (int,float) and math.isfinite(p[k]) and 0<=p[k]<=1 for k in CLASSES) and abs(sum(p.values())-1)<1e-6


def mean_loss(p,label):return sum((p[k]-int(k==label))**2 for k in CLASSES)


def verified_target(db,run,point,target):
    """Resolve a label back to the original, correctly timed native candle."""
    if (target.get('status')!='resolved' or target.get('run_id')!=run['id'] or
        target.get('model_version')!=run['model_version'] or target.get('step')!=point['step'] or
        target.get('observation_mode')!='later_recorded_closed_candles' or len(target.get('scores',[]))!=1):return None
    s=target['scores'][0]
    if s.get('step')!=point['step'] or not s.get('event_id'):return None
    row=db.execute('SELECT body FROM events WHERE id=?',(s['event_id'],)).fetchone()
    if not row:return None
    e=json.loads(unpack_raw(row[0]));b=e.get('payload',{});received=e.get('received_us',0)
    if (e.get('instrument')!=run['instrument'] or b.get('kind')!='candle' or
        b.get('timeframe')!=run['timeframe'] or not b.get('complete') or
        b.get('start_us')!=point['start_us'] or b.get('end_us')!=point['end_us'] or
        e.get('event_us')!=point['end_us'] or received!=s.get('received_us') or
        not point['end_us']<=received<=target.get('scored_us',0) or
        not all(type(b.get(k)) in (int,float) and math.isfinite(b[k]) and b[k]>0 for k in ('open','high','low','close')) or
        not b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high'] or b['close']!=s.get('close')):return None
    classify=lambda value,band:'up' if value>band else 'down' if value < -band else 'flat'
    colour=classify(b['close']-b['open'],point.get('candle_deadband',run['tick_size']))
    direction=classify(b['close']-run['reference_close'],point.get('direction_deadband',run['tick_size']))
    if colour!=s.get('candle_actual') or direction!=s.get('actual'):return None
    if not all(probabilities(point.get(k)) for k in ('probabilities','candle_probabilities','baseline_probabilities','baseline_candle_probabilities')):return None
    if any(not math.isclose(mean_loss(point[k],label),s.get(score,-1),rel_tol=1e-8,abs_tol=1e-8) for k,label,score in
           [('probabilities',direction,'brier'),('candle_probabilities',colour,'candle_brier'),
            ('baseline_probabilities',direction,'baseline_brier'),('baseline_candle_probabilities',colour,'baseline_candle_brier')]):return None
    return {'event_checksum':digest(e),'outcome_checksum':digest(target),'historical_flag':e.get('historical')}


def prior(records,label):
    counts=Counter(r[label] for r in records);total=len(records)+len(CLASSES)
    return {k:(counts[k]+1)/total for k in CLASSES}


def mix(p,base,weight):return {k:weight*p[k]+(1-weight)*base[k] for k in CLASSES}


def fit_weight(records,field,label,base):
    numerator=denominator=0.
    for r in records:
        for k in CLASSES:
            delta=r[field][k]-base[k]
            numerator+=delta*(int(r[label]==k)-base[k]);denominator+=delta*delta
    return max(0.,min(1.,numerator/(denominator+PARAMETERS['probability_ridge'])))


def weighted_median(pairs):
    pairs=sorted(pairs);total=sum(w for _,w in pairs);used=0.
    for value,w in pairs:
        used+=w
        if used>=total/2:return value
    return 0.


def quantile(values,q):
    values=sorted(values);at=(len(values)-1)*q;i=int(at)
    return values[i]+(values[min(i+1,len(values)-1)]-values[i])*(at-i)


def fit_path(records,calibration,step):
    terms=[]
    for r in records:
        x=r[f'point{step}']-r['reference'];y=r[f'actual_close{step}']-r['reference']
        if abs(x)>1e-12:terms.append((y/x,abs(x)))
    if terms:
        shrink=statistics.fmean(w for _,w in terms)*PARAMETERS['path_shrink_pseudo_observations']
        weight=max(0.,min(1.,weighted_median(terms+[(0.,shrink)])))
    else:weight=0.
    errors=[(r[f'actual_close{step}']-(r['reference']+weight*(r[f'point{step}']-r['reference'])))/r['scale'] for r in calibration]
    return {'weight':weight,'bias':quantile(errors,.5),'lower_residual':quantile(errors,.1),'upper_residual':quantile(errors,.9)}


def fit(records,instrument,timeframe):
    records=sorted(records,key=lambda r:r['origin_end_us'])
    if len({r['id'] for r in records})!=len(records):raise ValueError('Duplicate development origins')
    for r in records:
        if (r['colour_actual'] not in CLASSES or r['direction_actual'] not in CLASSES or
            not probabilities(r['colour']) or not probabilities(r['direction']) or
            not all(isinstance(r[k],(int,float)) and math.isfinite(r[k]) and r[k]>0 for k in ('reference','scale','point2','point6','actual_close2','actual_close6'))):
            raise ValueError('Invalid development observation')
    if len(records)<PARAMETERS['minimum_records']:return {'status':'insufficient_development','records':len(records),'execution_eligible':False}
    a=int(len(records)*PARAMETERS['prior_fraction']);b=int(len(records)*PARAMETERS['fit_end_fraction'])
    first=[r for r in records[:a] if r['label_scored_us']<records[a]['origin_end_us']]
    selection=[r for r in records[a:b] if r['label_scored_us']<records[b]['origin_end_us']]
    calibration=records[b:]
    if min(len(first),len(selection),len(calibration))<20:return {'status':'insufficient_development','records':len(records),'execution_eligible':False}
    heads={}
    for name,field,label in [('colour','colour','colour_actual'),('direction','direction','direction_actual')]:
        base=prior(first,label);w=fit_weight(selection,field,label,base)
        heads[name]={'prior':base,'weight':w,
                     'development_raw_brier':statistics.fmean(mean_loss(r[field],r[label]) for r in calibration),
                     'development_calibrated_brier':statistics.fmean(mean_loss(mix(r[field],base,w),r[label]) for r in calibration)}
    body={'version':VERSION,'status':'frozen_shadow_candidate','records':len(records),
          'instrument':instrument,'timeframe':timeframe,
          'source_records_checksum':digest(records),'parameters':PARAMETERS,'heads':heads,
          'paths':{str(s):fit_path(selection,calibration,s) for s in (2,6)},
          'trained_through_us':max(r['label_scored_us'] for r in records),
          'split_origins':{'prior_end_us':first[-1]['origin_end_us'],'fit_end_us':selection[-1]['origin_end_us'],'calibration_end_us':calibration[-1]['origin_end_us']},
          'scope':'Exposed development records only. This split is not an untouched test. No automatic promotion.',
          'execution_eligible':False,'promotion_allowed':False}
    body['id']=digest(body);return body


def apply(candidate,run,asof_us):
    if candidate.get('status')!='frozen_shadow_candidate':return {'status':'unavailable','execution_eligible':False}
    if (candidate['instrument'],candidate['timeframe'])!=(run['instrument'],run['timeframe']) or candidate['trained_through_us']>asof_us:
        return {'status':'unavailable','execution_eligible':False}
    points={p['step']:p for p in run['points']};scale=run.get('scale');reference=run.get('reference_close')
    if not all(s in points for s in (2,6)) or not all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in (scale,reference,*(points[s].get('close') for s in (2,6)))):return {'status':'unavailable','execution_eligible':False}
    if not probabilities(points[2].get('candle_probabilities')) or not probabilities(points[6].get('probabilities')):return {'status':'unavailable','execution_eligible':False}
    colour=candidate['heads']['colour'];direction=candidate['heads']['direction'];paths={}
    for step in (2,6):
        p=candidate['paths'][str(step)];centre=reference+p['weight']*(points[step]['close']-reference)
        paths[str(step)]={'close':max(1e-8,centre+scale*p['bias']),
                          'lower':max(1e-8,centre+scale*p['lower_residual']),
                          'upper':max(1e-8,centre+scale*p['upper_residual'])}
    return {'status':'shadow_only','candidate_id':candidate['id'],
            'colour':mix(points[2]['candle_probabilities'],colour['prior'],colour['weight']),
            'direction':mix(points[6]['probabilities'],direction['prior'],direction['weight']),
            'paths':paths,'execution_eligible':False,'promotion_allowed':False}


def development(database,market,frame,limit=6000,*,cutoff_seq=None,asof_us=None):
    records=[];excluded=Counter()
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
        db.execute('BEGIN')
        high=db.execute('SELECT COALESCE(MAX(seq),0) FROM forecast_runs').fetchone()[0] if cutoff_seq is None else cutoff_seq
        recent=db.execute('SELECT id,model_version FROM forecast_runs WHERE instrument=? AND timeframe=? AND seq<=? ORDER BY seq DESC LIMIT ?', (market,frame,high,limit)).fetchall()
        for identifier,version in recent:
            if version!=PARAMETERS['source_model']:continue
            target={}
            for step in (2,6):
                r=db.execute('SELECT body FROM forecast_targets WHERE run_id=? AND step=?',(identifier,step)).fetchone()
                o=json.loads(unpack_raw(r[0])) if r else {}
                if o.get('status')!='resolved' or o.get('observation_mode')!='later_recorded_closed_candles':break
                target[step]=o
            if len(target)!=2:excluded['missing_or_reconstructed_target']+=1;continue
            run=json.loads(unpack_raw(db.execute('SELECT body FROM forecast_runs WHERE id=?',(identifier,)).fetchone()[0]))
            points={p['step']:p for p in run['points']};p2,p6=points.get(2),points.get(6)
            if not p2 or not p6 or p2.get('candle_deadband')!=0 or not run.get('context_selection'):
                excluded['different_target_or_implementation']+=1;continue
            if not p2.get('unopened_at_issue') or run['issued_us']>=p2['start_us'] or any(target[s]['scored_us']<points[s]['end_us'] or (asof_us is not None and target[s]['scored_us']>asof_us) for s in (2,6)):
                excluded['timing_mismatch']+=1;continue
            if any(len(target[s].get('scores',[]))!=1 or target[s]['scores'][0].get('step')!=s or not target[s]['scores'][0].get('event_id') or not points[s]['end_us']<=target[s]['scores'][0].get('received_us',0)<=target[s]['scored_us'] for s in (2,6)):
                excluded['missing_or_invalid_receipt_provenance']+=1;continue
            provenance={s:verified_target(db,run,points[s],target[s]) for s in (2,6)}
            if not all(provenance.values()):excluded['original_candle_or_label_mismatch']+=1;continue
            s2,s6=target[2]['scores'][0],target[6]['scores'][0]
            if not probabilities(p2['candle_probabilities']) or not probabilities(p6['probabilities']) or run.get('scale',0)<=0:excluded['invalid_inputs']+=1;continue
            records.append({'id':identifier,'origin_end_us':run['origin_end_us'],'reference':run['reference_close'],'scale':run['scale'],
                            'colour':p2['candle_probabilities'],'direction':p6['probabilities'],
                            'colour_actual':s2['candle_actual'],'direction_actual':s6['actual'],
                            'point2':p2['close'],'point6':p6['close'],'actual_close2':s2['close'],'actual_close6':s6['close'],
                            'label_scored_us':max(target[s]['scored_us'] for s in (2,6)),
                            'provenance':provenance})
    return {'instrument':market,'timeframe':frame,'forecast_seq_high_water':high,'records':sorted(records,key=lambda r:r['origin_end_us']), 'excluded':dict(excluded)}
