"""Small external-model screen with fixed dates, samples and causal inputs.

Historical comparison only. Does not certify, publish, or import into the app.
"""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path

for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[_key]='1'

from .historical_direction import iso_us, metrics, evidence, read_sources, CONFIG as EVIDENCE
from .models import canonical, now_us
from .kronos_adapter import KronosMini, verified_source

MINUTE=60_000_000
PARENT=5*MINUTE
CONFIG={
    'version':'kronos-mini-screen-v1','instrument':'delta:PAXGUSD','tick':.01,
    'calibration_start':'2026-08-25T00:00:00Z','test_start':'2026-09-01T00:00:00Z',
    'test_end':'2026-10-21T08:00:00Z','stride_minutes':60,'context_5m_candles':64,
    'available_cutoff':'Parent open + four completed minutes',
    'model_cutoff':'Parent open: the four forming minutes are deliberately not supplied as a fake full candle',
    'target':'Next unopened 5m candle own close versus own open; one tick neutral',
    'rollout':'Two native five-minute candles, scoring the second',
    'samples':32,'batch':8,'seed':23,'sampling_temperature':1.,'top_p':1.,
    'probabilities':'Jeffreys-smoothed sample counts; preceding-week temperature calibration',
    'temperatures':[.7,1.,1.5,2.,3.], 'confidence_threshold':.6,
    'turnover':'Unavailable turnover explicitly zero; total contract volume supplied without aggressor labels',
    'promotion':'Never from this screen; not an untouched or receipt-time backtest',
    'runtime':'One CPU thread, below-normal priority, stop if less than 256 MiB physical memory available',
}


def free_memory_mb():
    if os.name!='nt': return None
    import ctypes
    class Status(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in
            ('total','available','total_page','available_page','total_virtual','available_virtual','extended')]
    state=Status();state.length=ctypes.sizeof(state)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
        raise OSError('Cannot check memory')
    return state.available/1024**2


def closed_bars(rows, origin, count=64):
    import numpy as np
    index=int(np.searchsorted(rows['start_us'],origin))
    block=rows[max(0,index-count*5):index]
    if len(block)!=count*5 or int(block['end_us'][-1])!=origin or not (np.diff(block['start_us'])==MINUTE).all():
        raise ValueError('Missing preceding minutes')
    blocks=block.reshape(count,5);result=np.zeros(count,dtype=rows.dtype)
    for key in ('start_us','open'): result[key]=blocks[key][:,0]
    for key in ('end_us','close'): result[key]=blocks[key][:,-1]
    result['high']=blocks['high'].max(axis=1);result['low']=blocks['low'].min(axis=1)
    result['volume']=blocks['volume'].sum(axis=1)
    return result


def comparators(directory):
    """Previously frozen fold outputs, same origin/target, not test-fitted baselines."""
    import numpy as np
    values={};hashes={}
    for path in sorted(Path(directory).glob('fold-*-next_colour.npz')):
        hashes[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
        metadata=json.loads(path.with_suffix('.json').read_text())
        if metadata['predictions_sha256']!=hashes[path.name]:
            raise ValueError('Comparator predictions changed')
        with np.load(path,allow_pickle=False) as f:
            origins,truth,frequency,ensemble=(f[k] for k in
                ('origins','targets','training_frequency','global_ensemble'))
            for i,origin in enumerate(origins):
                if int(origin) in values: raise ValueError('Duplicate comparator origin')
                values[int(origin)]={'truth':int(truth[i]),
                    'frequency':frequency[i].tolist(),'ensemble':ensemble[i].tolist()}
    if not values: raise ValueError('Missing matched comparator predictions')
    return values,hashes


def register(root,cache_root,comparisons,audits):
    _,source=verified_source(cache_root)
    code={name:hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in
        ('kronos_study.py','kronos_adapter.py','historical_direction.py','forecast_study.py')}
    plan={'schema':'candlex-kronos-screen-v1','config':CONFIG,'source':source,
        'comparison_hashes':comparisons,'sources':audits,'code_fingerprints':code}
    study=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory=Path(root)/('kronos-'+study);directory.mkdir(parents=True,exist_ok=True)
    path=directory/'plan.json';plan['study_id']=study
    if path.exists():
        old=json.loads(path.read_text());old.pop('registered_us')
        if old!=plan: raise ValueError('Registered external-model plan changed')
    else:
        with path.open('x',encoding='utf-8') as f:f.write(canonical({**plan,'registered_us':now_us()}))
    return study,directory


def score(records):
    import numpy as np
    from .forecast_study import temperature
    lo,hi=iso_us(CONFIG['test_start']),iso_us(CONFIG['test_end'])
    cal=[r for r in records if r['origin_us']+2*PARENT<lo]
    test=[r for r in records if lo<=r['origin_us'] and r['origin_us']+2*PARENT<hi]
    if len(cal)<100 or not test: raise ValueError('Incomplete calibration/test predictions')
    cp=np.asarray([r['probabilities'] for r in cal]);cy=np.asarray([r['truth'] for r in cal])
    def loss(t):
        q=temperature(cp,t)
        return float(-np.log(q[np.arange(len(cy)),cy]).mean())
    chosen=min(CONFIG['temperatures'],key=loss)
    raw=np.asarray([r['probabilities'] for r in test]);p=temperature(raw,chosen)
    y=np.asarray([r['truth'] for r in test]);origins=np.asarray([r['origin_us'] for r in test])
    freq=np.asarray([r['frequency'] for r in test]);ens=np.asarray([r['ensemble'] for r in test])
    config={**EVIDENCE,'minimum_total_targets':1000,'minimum_test_days':20,'family_alpha':.05}
    ev=evidence({'targets':y,'origins':origins,'selected_policy':p,
        'training_frequency':freq,'prefix_frequency':ens},config)
    # The reusable evidence function calls its second control prefix_frequency.
    # This screen explicitly binds that slot to the saved global ensemble.
    ev['paired_family_adjusted_7day_intervals']={k.replace('prefix_frequency','matched_global_ensemble'):v
        for k,v in ev['paired_family_adjusted_7day_intervals'].items()}
    ev['reasons']=[k.replace('prefix_frequency','matched_global_ensemble') for k in ev['reasons']]
    actual=np.asarray([r['actual_close'] for r in test]);reference=np.asarray([r['reference'] for r in test])
    quantiles=np.asarray([r['next_close_quantiles'] for r in test])
    return {'primary':ev,'raw_kronos':metrics(raw,y,origins,.6),
        'matched_global_ensemble':metrics(ens,y,origins,.6),'matched_frequency':metrics(freq,y,origins,.6),
        'calibration':{'origins':len(cal),'temperature':chosen,'selection_log_losses':{str(t):loss(t) for t in CONFIG['temperatures']}},
        'projection':{'median_close_mae':float(abs(actual-quantiles[:,1]).mean()),
            'latest_observed_close_mae':float(abs(actual-reference).mean()),
            'nominal_80pct_close_coverage':float(((actual>=quantiles[:,0])&(actual<=quantiles[:,2])).mean()),
            'valid_sampled_ohlc_fraction':float(np.mean([r['valid_ohlc_fraction'] for r in test]))},
        'test_first_origin_us':int(origins[0]),'test_last_target_end_us':int(origins[-1]+2*PARENT),
        'published':False,'execution_eligible':False,'live_reliability_established':False,
        'limitations':['Previously inspected final-revision history; no untouched test claim',
            'Vendor training corpus overlap cannot be excluded',
            '32 sampled paths are coarse Monte Carlo frequencies, not independently calibrated market probabilities',
            'Kronos sees 64 complete 5m candles; controls also see the current four-minute prefix',
            'UTC timestamps fixed; zero turnover is missing input, not venue notional',
            'Unconstrained decoded OHLC is diagnosed, never silently repaired or filtered',
            'Hourly sampling, not every candle; no fees, fills or profit claim']}


def run(rows,controls,directory,model,progress=print):
    import numpy as np
    records=[];record_path=directory/'predictions.jsonl'
    if record_path.exists():
        lines=record_path.read_text().splitlines()
        records=[json.loads(line) for line in lines]
        if len({r['origin_us'] for r in records})!=len(records): raise ValueError('Duplicate saved forecasts')
    completed={r['origin_us'] for r in records};skipped=0;start=time.monotonic()
    lo,hi=iso_us(CONFIG['calibration_start']),iso_us(CONFIG['test_end'])
    origins=range(lo,hi,CONFIG['stride_minutes']*MINUTE)
    for origin in origins:
        if origin in completed:continue
        if origin+2*PARENT>=hi or origin not in controls:skipped+=1;continue
        i=int(np.searchsorted(rows['start_us'],origin))
        future=rows[i:i+10]
        if len(future)!=10 or not (future['start_us']==origin+np.arange(10)*MINUTE).all():
            skipped+=1;continue
        try:bars=closed_bars(rows,origin,CONFIG['context_5m_candles'])
        except ValueError:skipped+=1;continue
        available=free_memory_mb()
        if available is not None and available<256:
            raise MemoryError('Paused safely: less than 256 MiB available. Saved forecasts can resume unchanged.')
        prediction=model.predict(bars,seed=CONFIG['seed']+origin//PARENT,
            samples=CONFIG['samples'],batch=CONFIG['batch'],frame_us=PARENT,horizon=2)
        # Attach realised outcomes only AFTER the frozen prediction is returned.
        change=float(future['close'][9]-future['open'][5]);truth=2 if change>.01 else 0 if change<-.01 else 1
        if truth!=controls[origin]['truth']:raise ValueError('Matched next-candle target disagrees')
        record={'origin_us':origin,'input_last_end_us':int(bars['end_us'][-1]),
            'available_cutoff_us':origin+4*MINUTE,'target_start_us':origin+PARENT,
            'target_end_us':origin+2*PARENT,'truth':truth,'actual_close':float(future['close'][9]),
            'reference':float(future['close'][3]),'frequency':controls[origin]['frequency'],
            'ensemble':controls[origin]['ensemble'],**prediction}
        with record_path.open('a',encoding='utf-8') as f:f.write(canonical(record)+'\n')
        records.append(record)
        if len(records)%40==0:
            progress(canonical({'stage':'external_model_predictions','completed':len(records),
                'scheduled_origins':len(origins),'elapsed_seconds':round(time.monotonic()-start,1),
                'free_memory_mb':round(available,1) if available else None}),flush=True)
    report=score(records);report['skipped_origins']=skipped
    report['predictions_sha256']=hashlib.sha256(record_path.read_bytes()).hexdigest()
    report['elapsed_seconds_this_run']=time.monotonic()-start
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--register-only',action='store_true')
    parser.add_argument('--cache-root',default='data/model-cache/kronos-mini')
    parser.add_argument('--comparators',default='data/forecast-research/regime-b4880730b4380ae6b546')
    args=parser.parse_args()
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p
        k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(),0x4000):raise OSError('Cannot lower process priority')
    controls,hashes=comparators(args.comparators)
    rows,audit=read_sources(['data/candle-downloads/history-cache.sqlite3',
        'data/forecast-minute-evaluation-20261021/history-cache.sqlite3'])
    study,directory=register('data/forecast-research',args.cache_root,hashes,audit)
    print(canonical({'stage':'registered','study_id':study,'directory':str(directory)}),flush=True)
    if args.register_only:return
    if (directory/'report.json').exists():raise ValueError('Completed screen cannot be overwritten')
    model=KronosMini(args.cache_root)
    report=run(rows,controls,directory,model);report['study_id']=study
    with (directory/'report.json').open('x',encoding='utf-8') as f:f.write(canonical(report))
    print(canonical({'stage':'complete','study_id':study,'primary':report['primary'],'projection':report['projection']}),flush=True)


if __name__=='__main__':main()
