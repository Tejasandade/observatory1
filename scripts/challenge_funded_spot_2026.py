"""Frozen-parameter 2026 spot extension; no switching to a winning policy."""
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import funded_spot_swing as model
from gold_observatory.defensive_swing import score
from scripts.study_defensive_swing import checked,sha,digest,write,read_data,request,decode,canonical,stamp
from scripts.verify_funded_spot_swing import marked_ledger

DEST=ROOT/'artifacts/funded-spot-2026-challenge-20261102'
PARENT=ROOT/'artifacts/funded-spot-swing-20261102'
PRICES=ROOT/'artifacts/defensive-swing-20261102'
START='2026-01-01T00:00:00Z';END='2026-11-02T00:00:00Z'


def register():
    DEST.mkdir(exist_ok=True);parent=checked(PARENT/'protocol.json');previous=checked(PARENT/'report.json')
    hashes={**parent['code_sha256'],'scripts/challenge_funded_spot_2026.py':sha(Path(__file__)),
            'scripts/study_defensive_swing.py':sha(ROOT/'scripts/study_defensive_swing.py')}
    path=DEST/'protocol.json'
    if not path.exists():
        spec={'version':'funded-spot-2026-challenge-v1','registered_utc':datetime.now(timezone.utc).isoformat(),
            'parent_protocol':parent['checksum'],'parent_report':previous['checksum'],'code_sha256':hashes,
            'products':parent['products'],'scenarios':parent['scenarios'],'policies':['defensive','vol_long_control'],
            'endpoint':'https://data-api.binance.vision/api/v3/klines','acquire_start':START,'end':END,
            'continuous_start_us':parent['start_us'],'fresh_start_us':stamp(START),'end_us':stamp(END),
            'rule_change':'None. Identical signals, sizing, turnover buffer, fee/filter model and spot cash/inventory ledger.',
            'scope':'Newly acquired 2026 same-venue spot prices; fresh-account and continuously held portfolio views. Related underlying 2026 prices have appeared in earlier project research and screenshots, so not certified untouched.',
            'qualification':'No unknown held paths or borrowed cash. Base and double-cost 2026 incremental returns positive in both views. Continuous combined base/double-cost monthly block lower bounds positive; all combined scenario total returns positive. Full outcome retained; no retuning or auto-promotion.',
            'promotion_allowed':False,'execution_enabled':False}
        spec['checksum']=digest(spec);write(path,spec)
    plan=checked(path)
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen challenge producer changed')
    return plan


def acquire(plan):
    result={'protocol_checksum':plan['checksum'],'markets':{}}
    for m in model.MARKETS:
        symbol=m.split(':')[1];lo,hi=plan['fresh_start_us'],plan['end_us']
        params={'symbol':symbol,'interval':'1d','startTime':lo//1000,'endTime':hi//1000-1,'limit':1000}
        raw,page=request(DEST,symbol+'-2026',plan['endpoint'],params)
        bars,bad=decode(raw,'spot_transfer',lo,hi)
        if bad:raise ValueError('2026 source contains shortened or invalid days')
        name=symbol+'-2026-daily.jsonl.gz';lines=''.join(canonical(b)+'\n' for b in bars).encode();path=DEST/name
        if path.exists():
            if gzip.decompress(path.read_bytes())!=lines:raise ValueError('Saved challenge prices changed')
        else:
            with gzip.open(path,'xb') as f:f.write(lines)
        result['markets'][m]={'file':name,'rows':len(bars),'sha256_lines':hashlib.sha256(lines).hexdigest(),'page':page}
        print(canonical({'acquired':m,'days':len(bars)}),flush=True)
    result['checksum']=digest(result);write(DEST/'inputs.json',result)


def datasets():
    old=checked(PRICES/'inputs.json');new=checked(DEST/'inputs.json');data={}
    for original,spot in zip(model.ORIGINAL_MARKETS,model.MARKETS):
        before=read_data(PRICES,old['cohorts']['spot_transfer'][original]);after=read_data(DEST,new['markets'][spot])
        if not before or not after or before[-1]['end_us']!=after[0]['start_us']:raise ValueError('Historical extension is not contiguous')
        data[spot]=before+after
    return data


def run(plan):
    data=datasets();result={'protocol_checksum':plan['checksum'],'results':{},'execution_enabled':False,'promotion_allowed':False}
    for view,start in [('continuous',plan['continuous_start_us']),('fresh_2026',plan['fresh_start_us'])]:
        result['results'][view]={}
        for name,scenario in plan['scenarios'].items():
            control=model.simulate(data,plan['products'],'vol_long_control',scenario,start,plan['end_us'])
            for policy in plan['policies']:
                path=control if policy=='vol_long_control' else model.simulate(data,plan['products'],policy,scenario,start,plan['end_us'])
                marked_ledger(path,data);s=score(path,control if policy=='defensive' else None)
                baseline=next((h['equity'] for h in path['history'] if h['time_us']==plan['fresh_start_us']),10000.)
                incremental=path['final_equity']/baseline-1
                file=view+'-'+policy+'-'+name+'.json.gz'
                with gzip.open(DEST/file,'xt') as f:f.write(canonical(path))
                result['results'][view].setdefault(policy,{})[name]={'score':s,'incremental_2026_return':incremental,
                    'file':file,'path_checksum':digest(path),'minimum_cash':path['minimum_cash']}
                print(canonical({'view':view,'policy':policy,'scenario':name,'total':s['net_return'],'return_2026':incremental}),flush=True)
    primary=[result['results'][v]['defensive'][s] for v in ('continuous','fresh_2026') for s in plan['scenarios']]
    required=[result['results'][v]['defensive'][s] for v in ('continuous','fresh_2026') for s in ('base','double_cost_delay')]
    continuous=result['results']['continuous']['defensive']
    checks={'no_unknown':all(x['score']['unknown_intervals']==0 for x in primary),
            'nonnegative_cash':all(x['minimum_cash']>=0 for x in primary),
            '2026_primary_and_double_positive_both_views':all(x['incremental_2026_return']>0 for x in required),
            'continuous_base_and_double_lower_positive':all((continuous[s]['score']['monthly_log_mean_lower_95'] or -1)>0 for s in ('base','double_cost_delay')),
            'all_combined_total_returns_positive':all(x['score']['net_return']>0 for x in continuous.values())}
    result['checks']=checks;result['challenge_passed']=all(checks.values());result['checksum']=digest(result);write(DEST/'report.json',result)
    print(canonical({'complete':True,'checks':checks,'challenge_passed':result['challenge_passed'],'checksum':result['checksum']}),flush=True)


if __name__=='__main__':
    plan=register()
    if sys.argv[1:] == ['acquire']:acquire(plan)
    else:run(plan)
