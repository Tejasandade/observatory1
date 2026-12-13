"""One fixed forecast audit on a period excluded from recorded local exposure.

Offline only. No model selection, tuning, live writes or automatic promotion.
Downloaded revisions use assumed interval-end availability, not old receipts.
"""
import argparse
import asyncio
import gzip
import json
import math
import random
import sqlite3
import statistics
import time
from collections import defaultdict
from pathlib import Path

from .models import FRAMES,digest,now_us
from .forecast import forecast,scores,PARAMETERS
from .candle_download import download_candles,utc_seconds

ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/'artifacts/sealed-history-20261101'
CODE=('forecast.py','multiscale_forecast.py','forecast_paths.py','models.py','sealed_history_audit.py')
VERSION='sealed-closed-forecast-audit-v1'


def hashes():return {n:digest((Path(__file__).parent/n).read_text(encoding='utf-8')) for n in CODE}


def register(directory,exposure_files,*,start='2023-12-18T14:00:00Z',end='2023-12-29T00:00:00Z'):
    first,last=utc_seconds(start),utc_seconds(end)
    if first<utc_seconds('2023-12-18T13:10:39Z') or last<=first:raise ValueError('Range must follow the verified contract launch')
    exposures=[];checksums={}
    for path in exposure_files:
        path=Path(path);body=json.loads(path.read_text(encoding='utf-8'));checksums[path.name]=digest(body)
        for row in body:
            if row.get('instrument')!='delta:BTCUSD':continue
            lo=row.get('start_s',row.get('first_start_us',0)/1e6)
            # Conservatively treat the complete interval after the first local
            # exposure as inspected, even when the cache contains gaps.
            if not lo or last>lo:raise ValueError('Requested range overlaps existing BTC exposure')
            exposures.append(lo)
    if not exposures:raise ValueError('A verified exposure inventory is required')
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    for other in directory.parent.glob('sealed-history-*/protocol.json'):
        p=json.loads(other.read_text(encoding='utf-8'))
        if p.get('instrument')=='delta:BTCUSD' and first<p['end_s'] and last>p['start_s']:
            raise ValueError('Period was already reserved or consumed by a recorded audit')
    spec={'version':VERSION,'registered_us':now_us(),'instrument':'delta:BTCUSD','symbol':'BTCUSD',
          'source':'https://api.india.delta.exchange/v2/history/candles',
          'source_documentation':'https://docs.delta.exchange/#get-historical-ohlc-candles',
          'contract_launch_utc':'2023-12-18T13:10:39Z','start_s':first,'end_s':last,
          'frames':list(FRAMES),'verified_tick_size':.5,'code_hashes':hashes(),'exposure_inventory_hashes':checksums,
          'origin_start_index':210,'origin_stride':'max(6 bars, one hour); fixed without observing labels',
          'primary':'Literal next-unopened-candle colour at step 2, issued one microsecond after the last completed close',
          'path':'Six-bar committed highest-share scenario and median-close errors; random-walk reference; no ex-post best path',
          'gate':{'minimum_origins':200,'minimum_utc_days':20,'family_tests':18},
          'availability':'Final provider revisions with assumed interval-end availability. Historical receipt timing, quotes, fills and P&L are not reconstructed.',
          'execution_enabled':False,'promotion_allowed':False}
    spec['checksum']=digest(spec)
    with (directory/'protocol.json').open('x',encoding='utf-8') as f:json.dump(spec,f,indent=2)
    return spec


def load(directory):
    p=json.loads((Path(directory)/'protocol.json').read_text(encoding='utf-8'))
    if p.get('version')!=VERSION or digest({k:v for k,v in p.items() if k!='checksum'})!=p.get('checksum'):raise ValueError('Protocol is invalid')
    if p['code_hashes']!=hashes():raise ValueError('Candidate code changed after registration; old test cannot be re-labelled untouched')
    return p


def rows(path,market,frame):
    with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True) as db:
        return [dict(timeframe=frame,start_us=s*1_000_000,end_us=(s+FRAMES[frame])*1_000_000,
                     open=o,high=h,low=l,close=c,volume=v,volume_unit='contracts',complete=True,
                     price_basis='venue_trades',received_us=(s+FRAMES[frame])*1_000_000)
                for s,o,h,l,c,v in db.execute('SELECT start_s,open,high,low,close,volume FROM candles WHERE instrument=? AND frame=? ORDER BY start_s',(market,frame))]


def interval(records,key,seed,family_tests=18):
    groups=defaultdict(list)
    for r in records:groups[r['origin_end_us']//86400_000_000].append(r[key])
    blocks=list(groups.values())
    if len(blocks)<2:return None
    rng=random.Random(seed);values=[]
    for _ in range(2000):
        chosen=[blocks[rng.randrange(len(blocks))] for _ in blocks]
        values.append(sum(map(sum,chosen))/sum(map(len,chosen)))
    values.sort();tail=max(0,int(len(values)*.025/family_tests)-1)
    return [values[tail],values[-tail-1]]


def audit_frame(data,frame,spec,*,emit=None,progress=None,predictor=forecast):
    records=[];attempts=0;unknown=0;duration=FRAMES[frame]*1_000_000
    stride=max(PARAMETERS['horizon'],math.ceil(3600/FRAMES[frame]))
    for origin in range(spec['origin_start_index'],len(data)-6,stride):
        attempts+=1;current=data[origin];future=data[origin+1:origin+7]
        if any(b['start_us']!=current['end_us']+i*duration or b['end_us']!=current['end_us']+(i+1)*duration for i,b in enumerate(future)):
            unknown+=1;continue
        context=data[max(0,origin-599):origin+1]
        run=predictor(context,spec['instrument'],frame,current['end_us']+1,spec['verified_tick_size'])
        if run.get('status')!='experimental':unknown+=1;continue
        # All six-bar training labels must be known before the issue time.
        if any(t+6*duration>current['end_us'] for t in run['selected_origins_us']):raise ValueError('Future label entered the analogue pool')
        outcome=scores(run,future)
        if outcome['status']!='resolved':unknown+=1;continue
        primary=next(x for x in outcome['scores'] if x['step']==2)
        committed=max(run['scenarios'],key=lambda x:x['share'])
        path_mae=statistics.fmean(abs(p['close']-b['close']) for p,b in zip(committed['points'],future))
        median_mae=statistics.fmean(abs(p['close']-b['close']) for p,b in zip(run['points'],future))
        naive_mae=statistics.fmean(abs(current['close']-b['close']) for b in future)
        row={'origin_end_us':current['end_us'],'input_hash':run['input_hash'],'forecast_id':run['id'],
             'target_end_us':future[1]['end_us'],'actual':primary['candle_actual'],
             'correct':int(primary['candle_correct']),'baseline_correct':int(primary['baseline_candle_correct']),
             'brier':primary['candle_brier'],'baseline_brier':primary['baseline_candle_brier'],
             'brier_advantage':primary['baseline_candle_brier']-primary['candle_brier'],
             'accuracy_advantage':int(primary['candle_correct'])-int(primary['baseline_candle_correct']),
             'committed_path':committed['id'],'committed_path_mae':path_mae,'median_path_mae':median_mae,
             'naive_path_mae':naive_mae,'path_advantage':naive_mae-path_mae,
             'last_close_interval_covered':int(run['points'][-1]['lower']<=future[-1]['close']<=run['points'][-1]['upper'])}
        records.append(row)
        if emit:emit(row)
        if progress and attempts%10==0:progress({'frame':frame,'origins_processed':attempts,'resolved':len(records)})
    n=len(records);days=len({r['origin_end_us']//86400_000_000 for r in records})
    bounds={k:interval(records,k,digest([spec['checksum'],frame,k]),spec['gate']['family_tests']) for k in ('brier_advantage','accuracy_advantage','path_advantage')}
    reasons=[]
    if n<spec['gate']['minimum_origins'] or days<spec['gate']['minimum_utc_days']:reasons.append('Insufficient independent calendar coverage or resolved origins')
    if attempts and n/attempts<.95:reasons.append('Forecast availability/target coverage is below 95%')
    if any(v is None or v[0]<=0 for v in bounds.values()):reasons.append('Adjusted day-clustered bounds do not establish advantage on all predeclared targets')
    result={'timeframe':frame,'bars':len(data),'attempted_origins':attempts,'resolved_origins':n,'unknown_or_warmup':unknown,'utc_days':days,
            'status':'research_gate_passed' if not reasons else 'not_established','reasons':reasons,'adjusted_day_intervals':bounds}
    for k in ('correct','baseline_correct','brier','baseline_brier','committed_path_mae','median_path_mae','naive_path_mae','last_close_interval_covered'):
        result[k]=statistics.fmean(r[k] for r in records) if records else None
    return result


async def run(directory):
    directory=Path(directory);p=load(directory)
    if (directory/'report.json').exists():raise ValueError('This holdout has already been scored; inspect the saved result rather than selecting another run')
    progress=lambda value:print(json.dumps(value),flush=True)
    download=await download_candles(directory/'download',p['instrument'],p['frames'],p['start_s'],p['end_s'],pause=2,progress=progress)
    report={'version':VERSION,'protocol_checksum':p['checksum'],'created_us':now_us(),'cohorts':[],
            'download':download,'execution_enabled':False,'promotion_allowed':False,'availability':p['availability'],
            'scope':'One predeclared historical window, excluded from inventoried local caches and journals; no claim about unrecorded external experiments or foundation-model pretraining.'}
    for frame in p['frames']:
        data=rows(directory/'download/history-cache.sqlite3',p['instrument'],frame)
        with gzip.open(directory/('records-'+frame+'.jsonl.gz'),'wt',encoding='utf-8') as f:
            result=audit_frame(data,frame,p,emit=lambda r:f.write(json.dumps(r)+'\n'),progress=progress)
        result['input_checksum']=digest(data);report['cohorts'].append(result)
        progress({'frame':frame,'completed':True,'resolved_origins':result['resolved_origins']})
    report['checksum']=digest(report)
    with (directory/'report.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    progress({'audit_complete':True,'report':str(directory/'report.json'),'promotion_allowed':False})
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',default=str(DEFAULT));parser.add_argument('--register',action='store_true')
    args=parser.parse_args()
    if args.register:
        p=register(args.root,[ROOT/'artifacts/reliability/exposed-cache-ranges.json',ROOT/'artifacts/reliability/exposed-journal-ranges.json'])
        print(json.dumps({'registered':True,'checksum':p['checksum'],'prices_not_loaded':True}));return
    import os
    if os.name=='nt':
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x00004000)
    asyncio.run(run(args.root))


if __name__=='__main__':main()
