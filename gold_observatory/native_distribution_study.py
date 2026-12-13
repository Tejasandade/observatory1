"""Frozen earlier-BTC confirmation of one native joint-distribution model."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'

from .native_distribution import VERSION,CONTEXT,HORIZON,FEATURE_NAMES,features,target,DistributionForest,class_temperature,sample_paths,path_metrics
from .models import canonical,now_us,FRAMES
from .historical_direction import iso_us

CONFIG=dict(version=VERSION,instrument='delta:BTCUSD',frames=['5m','15m'],download_start='2024-01-01T00:00:00Z',
    fit_end='2024-11-01T00:00:00Z',probability_end='2024-12-01T00:00:00Z',band_end='2025-01-01T00:00:00Z',test_end='2025-09-15T00:00:00Z',
    features=FEATURE_NAMES,context_native_bars=CONTEXT,horizon_native_bars=HORIZON,maximum_fit=24000,
    evaluation_stride=6,samples=64,temperatures=[.7,1.,1.5,2.,3.],
    forest=dict(n_estimators=64,max_depth=8,min_samples_leaf=80,max_features=.7,n_jobs=1,random_state=37),
    target='Literal SECOND future native-candle own-open colour and intact first six native closes; first future bar may have opened by receipt',
    availability='Final native revisions, event-time reconstruction; historical receipt delays unverified. Independent historical support is distinct from live reliability.',
    baselines=['training_frequency_joint_paths','previous_colour_conditional_joint_paths'],
    gate=dict(minimum_targets=1000,minimum_days=90,minimum_selected=100,minimum_selected_days=20,
        minimum_call_coverage=.05,selected_confidence=.6,minimum_selected_accuracy_lower=.55,maximum_selected_ece=.08,
        minimum_joint_coverage=.75,minimum_input_coverage=.95,maximum_unknown_fraction=.05,family_alpha=.05,block_days=7,bootstrap=2000),
    primary_metrics=['brier_gain_frequency','brier_gain_transition','all_hit_gain_frequency','all_hit_gain_transition',
        'selected_hit_gain_frequency','selected_hit_gain_transition','energy_gain_frequency','energy_gain_transition',
        'band_gain_frequency','band_gain_transition','selected_accuracy','whole_grid_coverage','selected_calibration'],
    band_calibration='Separate earlier month: nonnegative conformal maximum whole-grid exceedance at ceil(.8*(n+1)); same correction policy for both controls',
    family='Two registered frames; adjust comparisons across both frames. No post-test model, parameter, frame or threshold selection.',
    publication='No automatic live pointer changes or order authority. Preserve all failed results and existing prospective plans.')
ROOT=Path('data/forecast-native-distribution')
PROTECTED=Path('data/forecast-research')


def protected():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED.glob('*current.json')}


def exposure_inventory():
    """Read presence/counts only, before a new target price is downloaded."""
    result=[];lo=iso_us(CONFIG['band_end']);hi=iso_us(CONFIG['test_end'])
    for path in sorted(Path('data').rglob('*.sqlite3')):
        if ROOT in path.parents:continue
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
            began=time.monotonic();db.set_progress_handler(lambda:int(time.monotonic()-began>5),16000)
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            counts={}
            if 'candles' in tables:
                columns={r[1] for r in db.execute('PRAGMA table_info(candles)')}
                if {'instrument','frame','start_s'}<=columns:
                    for frame in CONFIG['frames']:
                        counts[frame]=db.execute('SELECT COUNT(*) FROM candles WHERE instrument=? AND frame=? AND start_s>=? AND start_s<?',(CONFIG['instrument'],frame,lo//1_000_000,hi//1_000_000)).fetchone()[0]
            if 'events' in tables:
                for frame in CONFIG['frames']:
                    counts[frame]=counts.get(frame,0)+db.execute("SELECT COUNT(*) FROM events WHERE instrument=? AND event_us>=? AND event_us<? AND kind='candle' AND json_extract(body,'$.payload.timeframe')=?",(CONFIG['instrument'],lo,hi,frame)).fetchone()[0]
            if counts:result.append(dict(path=str(path),target_rows=counts))
    if any(n for r in result for n in r['target_rows'].values()):
        raise ValueError('Earlier BTC confirmation targets already present; do not call this an unexposed confirmation')
    return result


def register():
    names=('native_distribution.py','native_distribution_study.py','native_distribution_score.py','candle_download.py','providers.py','models.py')
    # Stable identity; the inventory itself is timestamped evidence, not rerun.
    core=dict(config=CONFIG,code={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names})
    identity=hashlib.sha256(canonical(core).encode()).hexdigest()[:20];directory=ROOT/identity
    pp=directory/'plan.json'
    if pp.exists():
        plan=json.loads(pp.read_text());assert plan['core']==core
    else:
        inventory=exposure_inventory();directory.mkdir(parents=True,exist_ok=True)
        plan=dict(schema='native-distribution-confirmation-v1',study_id=identity,core=core,registered_us=now_us(),
            exposure_inventory=inventory,protected=protected(),no_project_target_rows_before_registration=True)
        with pp.open('x',encoding='utf-8') as f:f.write(canonical(plan))
    return directory,plan


def read_rows(database,frame):
    import numpy as np
    period=FRAMES[frame]*1_000_000
    dtype=[(k,'i8' if k.endswith('_us') else 'f8') for k in ('start_us','end_us','open','high','low','close','volume')]
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as db:
        rows=np.fromiter(((s*1_000_000,s*1_000_000+period,o,h,l,c,v if v is not None else float('nan')) for s,o,h,l,c,v in db.execute('SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument=? AND frame=? ORDER BY start_s',(CONFIG['instrument'],frame))),dtype=dtype)
    return rows,hashlib.sha256(rows.tobytes()).hexdigest()


def dataset(rows,frame):
    import numpy as np
    period=FRAMES[frame]*1_000_000;cuts=[iso_us(CONFIG[k]) for k in ('fit_end','probability_end','band_end','test_end')]
    positions={name:[] for name in ('fit','probability','band','test')}
    # Assign using timestamps only and purge the WHOLE target path at boundaries.
    for origin in range(iso_us(CONFIG['download_start'])+CONTEXT*period,cuts[-1]-HORIZON*period,period):
        end=origin+HORIZON*period
        group=next((j for j,cut in enumerate(cuts) if origin<cut),None)
        if group is None or end>=cuts[group]:continue
        name=list(positions)[group]
        if name!='fit' and origin//period%CONFIG['evaluation_stride']:continue
        positions[name].append(origin)
    if len(positions['fit'])>CONFIG['maximum_fit']:
        ids=np.linspace(0,len(positions['fit'])-1,CONFIG['maximum_fit'],dtype=int);positions['fit']=[positions['fit'][i] for i in ids]
    result={};rejected={}
    for name,ids in positions.items():
        x=[];paths=[];labels=[];origins=[];scales=[];previous=[];bad=unknown=eligible=0
        for origin in ids:
            i=int(np.searchsorted(rows['start_us'],origin))
            to_dict=lambda r:{k:int(r[k]) if k.endswith('_us') else float(r[k]) for k in rows.dtype.names}
            context=[to_dict(r) for r in rows[max(0,i-CONTEXT):i]];f=features(context,period)
            if f is None or f['origin_us']!=origin:bad+=1;continue
            eligible+=1
            try:
                path,label=target([to_dict(r) for r in rows[i:i+HORIZON]],f['origin_us'],period,f['mark'],f['scale'])
            except ValueError:unknown+=1;continue
            x.append(f['values']);paths.append(path);labels.append(label);origins.append(f['origin_us']);scales.append(f['scale'])
            previous.append(2 if context[-1]['close']>context[-1]['open'] else 0 if context[-1]['close']<context[-1]['open'] else 1)
        result[name]=dict(x=np.asarray(x,dtype='float32'),paths=np.asarray(paths,dtype='float32'),labels=np.asarray(labels,dtype='int8'),
            origins=np.asarray(origins,dtype='int64'),scales=np.asarray(scales,dtype='float32'),previous=np.asarray(previous,dtype='int8'))
        rejected[name]=dict(possible=len(ids),input_eligible=eligible,missing_inputs=bad,unknown_outcomes=unknown,valid_targets=len(x),
            input_coverage=eligible/max(1,len(ids)),unknown_fraction=unknown/max(1,eligible))
        print(canonical(dict(stage='dataset',frame=frame,partition=name,rows=len(x),coverage=rejected[name])),flush=True)
    return result,rejected


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--download',action='store_true');p.add_argument('--register-only',action='store_true');args=p.parse_args()
    import psutil
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    directory,plan=register();print(canonical(dict(stage='registered',directory=str(directory))),flush=True)
    if args.register_only:return
    if args.download:
        from .candle_download import download_candles
        report=asyncio.run(download_candles(str(directory/'native'),CONFIG['instrument'],CONFIG['frames'],iso_us(CONFIG['download_start'])//1_000_000,
            iso_us(CONFIG['test_end'])//1_000_000,progress=lambda v:print(canonical(v),flush=True)))
        (directory/'download-report.json').write_text(canonical(report))
    # Scoring is a separate command, after download provenance is complete.
    print(canonical(dict(stage='download_ready',directory=str(directory),protected_unchanged=protected()==plan['protected'])),flush=True)


if __name__=='__main__':main()
