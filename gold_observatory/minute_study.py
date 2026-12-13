"""Registered, bounded minute-prefix study. Never imported by the live application."""
import argparse
import gzip
import hashlib
import json
import os
import sqlite3
from pathlib import Path

for _name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

from .minute_features import FEATURE_NAMES, MINUTE, PARENT, prefix_features
from .models import canonical
from .research_features import label, portable_predict

CONFIG = {'schema':'candlex-minute-v1','version':'minute-prefix-v1','instrument':'delta:PAXGUSD',
    'timeframe':'5m','completed_minutes':[1,2,3,4],'origin_stride_bars':3,
    'selection_folds':[[.35,.5],[.5,.65]],'fit_end':.65,'calibration_end':.8,
    'candidates':['prefix_frequency','logistic'],'temperatures':[.7,1.,1.5,2.,3.],
    'logistic_C':.25,'selective_threshold':.7,'minimum_test_origins':300,
    'minimum_test_days':20,'label':'red/flat/green: close versus own open, one verified tick neutral band',
    'availability':'Final downloaded minute revisions; reconstructed prefixes, not historical receipt-time replay',
    'promotion':'research_only; no orders or replacement of existing models'}


def read_minutes(path):
    import numpy as np
    db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        db.execute('BEGIN')
        n = db.execute("SELECT COUNT(*) FROM candles WHERE instrument='delta:PAXGUSD' AND frame='1m'").fetchone()[0]
        rows = db.execute("SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument='delta:PAXGUSD' AND frame='1m' ORDER BY start_s")
        dtype = [(k,'i8' if k.endswith('_us') else 'f8') for k in ('start_us','end_us','open','high','low','close','volume')]
        values = np.fromiter(((s*1_000_000,s*1_000_000+MINUTE,o,h,l,c,float('nan') if v is None else v) for s,o,h,l,c,v in rows),dtype=dtype,count=n)
    finally:
        db.close()
    return values, {'rows':len(values),'source_sha256':hashlib.sha256(values.tobytes()).hexdigest(),
        'first_us':int(values[0]['start_us']) if len(values) else None,
        'last_us':int(values[-1]['end_us']) if len(values) else None}


def dataset(rows,tick):
    import numpy as np
    capacity = (len(rows)//15+2)*4
    x = np.empty((capacity,len(FEATURE_NAMES)),dtype='float64')
    origins = np.empty(capacity,dtype='int64');ends = origins.copy();phases = origins.copy();keys = origins.copy()
    targets = np.empty((capacity,2),dtype='int8');count = 0;skipped = 0
    for i in range(60,len(rows)-9):
        start = int(rows[i]['start_us'])
        if start % PARENT or (start//PARENT) % 3 != (start//86_400_000_000) % 3:
            continue
        context = rows[i-60:i];future = rows[i:i+10]
        # All target minutes must be present and valid. No manufactured gap fills.
        if any(int(a['end_us']) != int(b['start_us']) for a,b in zip(future,future[1:])):
            skipped += 1;continue
        if any(not np.isfinite([r[k] for k in ('open','high','low','close')]).all()
               or not 0 < r['low'] <= min(r['open'],r['close']) <= max(r['open'],r['close']) <= r['high'] for r in future):
            skipped += 1;continue
        if not prefix_features(context,future[:4],tick) or not prefix_features(rows[i-55:i+5],future[5:9],tick):
            skipped += 1;continue
        truth = [label(float(future[j+4]['close']-future[j]['open']),tick) for j in (0,5)]
        for minute in (1,2,3,4):
            f = prefix_features(context,future[:minute],tick)
            x[count] = f['values'];origins[count] = start;ends[count] = start+2*PARENT
            phases[count] = minute;keys[count] = f['baseline_key'];targets[count] = truth;count += 1
    if count < 100:
        raise ValueError('Insufficient contiguous minute prefixes')
    return {'x':x[:count],'origins':origins[:count],'label_ends':ends[:count],
        'phases':phases[:count],'keys':keys[:count],'targets':targets[:count],'skipped_origins':skipped}


def conditional(keys,y):
    import numpy as np
    return [((np.bincount(y[keys==k],minlength=3)+1)/(sum(keys==k)+3)).tolist() for k in range(12)]


def evaluate(data,tick):
    import numpy as np
    from .forecast_study import classifier, probabilities, export_model, partition, metrics, temperature, brier
    x = data['x'];n = len(x)
    train,cal = partition(data,.65,.8);_,test = partition(data,.8,1.)
    if not (data['label_ends'][train].max() < data['origins'][cal].min() and data['label_ends'][cal].max() < data['origins'][test].min()):
        raise ValueError('Overlapping label partitions')
    heads = {}
    for index,name in enumerate(('forming','next')):
        y = data['targets'][:,index];selection = {k:[] for k in CONFIG['candidates']}
        for a,b in CONFIG['selection_folds']:
            fit,valid = partition(data,a,b)
            table = np.asarray(conditional(data['keys'][fit],y[fit]))
            selection['prefix_frequency'].append(float(brier(table[data['keys'][valid]],y[valid]).mean()))
            model = classifier('logistic',x[fit],y[fit])
            selection['logistic'].append(float(brier(probabilities(model,x[valid]),y[valid]).mean()))
        chosen = min(selection,key=lambda k:sum(selection[k]))
        baseline = np.asarray(conditional(data['keys'][train],y[train]))
        prior = (np.bincount(y[train],minlength=3)+1)/(len(train)+3)
        model = classifier('logistic',x[train],y[train]) if chosen=='logistic' else None
        predict = lambda ids:probabilities(model,x[ids]) if model is not None else baseline[data['keys'][ids]]
        cp = predict(cal)
        temp = min(CONFIG['temperatures'],key=lambda t:float(-np.log(np.maximum(1e-9,temperature(cp,t)[np.arange(len(cal)),y[cal]])).mean()))
        # The conditional baseline gets its own calibration on the same earlier partition.
        cb = baseline[data['keys'][cal]]
        bt = min(CONFIG['temperatures'],key=lambda t:float(-np.log(np.maximum(1e-9,temperature(cb,t)[np.arange(len(cal)),y[cal]])).mean()))
        p = temperature(predict(test),temp);base = temperature(baseline[data['keys'][test]],bt)
        exported = export_model(model) if model is not None else {'kind':'prefix_frequency','table':baseline.tolist()}
        if model is not None and not np.allclose(probabilities(model,x[test[:8]]),np.asarray([portable_predict(exported,r) for r in x[test[:8]]]),atol=1e-8):
            raise ValueError('Portable minute model parity failed')
        phases = {}
        for minute in (1,2,3,4):
            mask = data['phases'][test]==minute;ids = test[mask];q = p[mask];truth = y[ids]
            result = metrics(q,truth,data['origins'][ids],base[mask])
            frequency = metrics(q,truth,data['origins'][ids],np.tile(prior,(len(ids),1)))
            calls = (q.max(axis=1)>=CONFIG['selective_threshold']) & (q.argmax(axis=1)!=1)
            days = len(np.unique(data['origins'][ids]//86_400_000_000))
            passed = len(ids)>=300 and days>=20 and min(result['improvement_interval95'][0],frequency['improvement_interval95'][0])>1e-6
            phases[str(minute)] = {**result,'test_days':days,'frequency_baseline_brier':frequency['baseline_brier'],
                'baseline_accuracy':float((base[mask].argmax(axis=1)==truth).mean()),
                'majority_accuracy':float((truth==prior.argmax()).mean()),'research_gate_passed':bool(passed),
                'selective':{'threshold':.7,'calls':int(calls.sum()),'coverage':float(calls.mean()),
                    'accuracy':float((q[calls].argmax(axis=1)==truth[calls]).mean()) if calls.any() else None}}
        heads[name] = {'model':exported,'temperature':temp,'baseline_table':baseline.tolist(),
            'baseline_temperature':bt,'frequency_baseline':prior.tolist(),'selected':chosen,'selection':selection,'phases':phases}
        print(canonical({'head':name,'selected':chosen,'phases':{k:{'accuracy':v['accuracy'],'baseline_accuracy':v['baseline_accuracy'],'brier':v['brier'],'baseline_brier':v['baseline_brier'],'gate':v['research_gate_passed']} for k,v in phases.items()}}),flush=True)
    return {'schema':'candlex-minute-v1','version':'minute-prefix-v1','instrument':'delta:PAXGUSD','timeframe':'5m',
        'feature_names':FEATURE_NAMES,'tick_size':tick,'heads':heads,
        'feature_low':np.quantile(x[train],.001,axis=0).tolist(),'feature_high':np.quantile(x[train],.999,axis=0).tolist(),
        'partitions':{'prefixes':n,'train':len(train),'calibration':len(cal),'test':len(test),
            'trained_through_us':int(data['label_ends'][train].max()),'calibrated_through_us':int(data['label_ends'][cal].max()),
            'test_start_us':int(data['origins'][test].min()),'test_end_us':int(data['label_ends'][test].max())},
        'execution_eligible':False,'promotion_status':'shadow_only','availability':CONFIG['availability']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',default='data/candle-downloads/history-cache.sqlite3')
    parser.add_argument('--root',default='data/forecast-research');parser.add_argument('--tick',type=float,required=True)
    parser.add_argument('--publish-shadow',action='store_true');args = parser.parse_args()
    if not 0 < args.tick < 1:
        raise ValueError('Verified PAXG tick required')
    if os.name=='nt':
        import ctypes
        kernel=ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype=ctypes.c_void_p
        kernel.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(),0x00004000):
            raise OSError('Could not set below-normal research priority')
    root = Path(args.root);root.mkdir(parents=True,exist_ok=True)
    plan = {**CONFIG,'verified_tick':args.tick}
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = root/('minute-'+identifier);directory.mkdir(exist_ok=False)
    (directory/'plan.json').write_text(canonical(plan),encoding='utf-8')
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        rows,audit = read_minutes(args.cache);data = dataset(rows,args.tick)
        result = evaluate(data,args.tick)
    result.update(study_id=identifier,audit={**audit,'skipped_origins':data['skipped_origins']})
    body = gzip.compress(canonical(result).encode());(directory/'model.json.gz').write_bytes(body)
    (directory/'report.json').write_text(canonical({**result,'heads':{k:{n:v for n,v in h.items() if n not in ('model','baseline_table')} for k,h in result['heads'].items()}}),encoding='utf-8')
    manifest = {'schema':'candlex-minute-v1','study_id':identifier,'directory':directory.name,'file':'model.json.gz',
        'sha256':hashlib.sha256(body).hexdigest(),'execution_eligible':False}
    if args.publish_shadow:
        temporary = root/'minute-current.tmp';temporary.write_text(canonical(manifest),encoding='utf-8');temporary.replace(root/'minute-current.json')
    print(canonical({'study_id':identifier,'directory':str(directory),'shadow_published':args.publish_shadow,'execution_eligible':False}),flush=True)


if __name__=='__main__':main()
