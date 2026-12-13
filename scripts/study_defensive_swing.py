"""One fixed long/cash economic hypothesis, native and isolated spot challenges.

No broker credentials, training search, client publication or live DB writes.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.defensive_swing import (
    DAY, VERSION, SETTINGS, POLICIES, SCENARIOS, MARKETS, features, simulate, score, qualification)

DEST = ROOT / 'artifacts/defensive-swing-20261102'
NATIVE = 'https://api.india.delta.exchange/v2'
SPOT = 'https://data-api.binance.vision/api/v3/klines'
CODE = ['gold_observatory/defensive_swing.py', 'gold_observatory/persistent_portfolio.py',
        'scripts/study_defensive_swing.py']


def canonical(x): return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False)
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def stamp(s): return int(datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()*1e6)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    with path.open('x', encoding='utf-8') as f: json.dump(value, f, indent=2, allow_nan=False)


def checked(path):
    x = json.loads(path.read_text())
    if digest({k:v for k,v in x.items() if k != 'checksum'}) != x['checksum']:
        raise ValueError('Checksum differs: ' + str(path))
    return x


def register(directory):
    directory.mkdir(parents=True, exist_ok=True)
    if (directory/'protocol.json').exists():
        plan = checked(directory/'protocol.json')
        for name, h in plan['code_sha256'].items():
            if sha(ROOT/name) != h: raise ValueError('Frozen study code changed: ' + name)
        return plan
    parent = checked(ROOT/'artifacts/persistent-portfolio-20261102/protocol.json')
    plan = {'version': VERSION, 'registered_utc': datetime.now(timezone.utc).isoformat(),
            'primary': 'defensive', 'settings': SETTINGS, 'policies': POLICIES, 'scenarios': SCENARIOS,
            'products': parent['products'], 'product_source_protocol': parent['checksum'],
            'code_sha256': {n:sha(ROOT/n) for n in CODE},
            'cohorts': {
                'native': {'endpoint': NATIVE, 'acquire_start': '2019-01-01T00:00:00Z',
                           'end': '2026-11-01T00:00:00Z', 'evaluate_start': '2021-01-01T00:00:00Z'},
                'spot_transfer': {'endpoint': SPOT, 'acquire_start': '2020-01-01T00:00:00Z',
                                  'end': '2026-01-01T00:00:00Z', 'evaluate_start': '2021-01-01T00:00:00Z'}},
            'data_contract': 'Public daily native candles; strict UTC alignment and full intervals; no gap fill. Native evaluation begins no earlier than both first valid 252-day contexts. Previously inspected price periods are not untouched.',
            'method': 'One fixed equal-vote 63/126/252-day long/cash participation rule with 60-day ex-ante volatility and weekly buffered rebalancing. No learning, threshold fitting or post-test variant selection.',
            'execution': 'Whole-day lag after completed close, two days in stress. Quantities frozen when deciding; no leverage and no synthetic short. Taker fees/GST on every turnover leg plus adverse tick-rounded friction. Daily-high adverse carry at 10.95% or 21.9% annual notional; no funding income. Terminal modeled liquidation.',
            'qualification': 'At least 36 months; each asset context-ready >=730 days; no unknown held paths; positive base/execution/double-carry stress net returns; positive 95% lower moving-three-month-block log mean base and execution stress; stress close DD<25%, base low bound<30%; >=60% calendar years positive; cash-lot reconciliation. Benchmark-relative lower bound reported separately; no alpha claim unless positive.',
            'source_use': 'Spot transfer isolated research only. No commercial Binance-derived models or signals published. Native is a separate data contract, not converted spot execution proof.',
            'evidence_limits': 'Not certified untouched: overlapping price periods were examined by earlier project research. Reusing prices and trying another family creates research selection bias not removed by within-test resampling. Current product costs are assumptions about history; no historical settlement ledger or broker execution proof.',
            'search_budget': {'primary_rules': 1, 'fitted_parameters': 0, 'post_result_retuning_allowed': False},
            'promotion_allowed': False, 'live_execution_enabled': False}
    plan['checksum'] = digest(plan); write(directory/'protocol.json', plan)
    return plan


def request(directory, label, endpoint, params):
    path = directory/(label+'.json.gz')
    if path.exists():
        with gzip.open(path, 'rt', encoding='utf-8') as f: saved=json.load(f)
        if saved['endpoint'] != endpoint or saved['params'] != params:
            raise ValueError('Saved public request differs')
    else:
        url = endpoint + '?' + urllib.parse.urlencode(params)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={
                        'User-Agent':'Candlex-Isolated-Research/1.0', 'Accept':'application/json'}), timeout=25) as r:
                    raw = r.read(2_000_001)
                if len(raw)>2_000_000: raise ValueError('Response size cap')
                body=json.loads(raw)
                if isinstance(body,dict) and not body.get('success'): raise ValueError('Provider rejected public query')
                saved={'endpoint':endpoint,'params':params,'received_utc':datetime.now(timezone.utc).isoformat(),'response':body}
                with gzip.open(path,'xt',encoding='utf-8') as f:f.write(canonical(saved))
                time.sleep(1)
                break
            except OSError:
                if attempt==2: raise
                time.sleep(2**attempt)
        else: raise ValueError('Bounded public retries exhausted')
    return saved['response'], {'file':path.name,'sha256':sha(path),'params':params,'received_utc':saved['received_utc']}


def decode(raw, kind, lo, hi):
    result=[]; rejected=[]; seen=set()
    for r in raw:
        if kind=='native':
            t=int(r['time'])*1_000_000
            values=[float(r[k]) for k in ('open','high','low','close')]
            volume=float(r.get('volume',0)); full=True
        else:
            t=int(r[0])*1000;values=[float(r[k]) for k in (1,2,3,4)];volume=float(r[5])
            full=(int(r[6])+1)*1000==t+DAY
        if t in seen or t%DAY or not lo<=t<hi:raise ValueError('Unexpected daily provider timestamp')
        seen.add(t)
        if (not full or not all(math.isfinite(v) for v in values+[volume]) or volume<0
                or not 0<values[2]<=min(values[0],values[3])<=max(values[0],values[3])<=values[1]):
            rejected.append({'start_us':t,'reason':'Invalid or shortened daily interval'});continue
        result.append({'start_us':t,'end_us':t+DAY,**dict(zip(('open','high','low','close'),values)),'volume':volume})
    return sorted(result,key=lambda b:b['start_us']),rejected


def acquire(directory, plan):
    manifest={'protocol_checksum':plan['checksum'],'cohorts':{}}
    for cohort,c in plan['cohorts'].items():
        manifest['cohorts'][cohort]={}
        for market in MARKETS:
            symbol=market.split(':')[1]+('T' if cohort=='spot_transfer' else '')
            start,end=stamp(c['acquire_start']),stamp(c['end']);cursor=start;allrows=[];pages=[];rejected=[]
            for page in range(8):
                if cursor>=end:break
                finish=min(end,cursor+(1800 if cohort=='native' else 900)*DAY)
                if cohort=='native':
                    endpoint=c['endpoint']+'/history/candles'
                    params={'symbol':symbol,'resolution':'1d','start':cursor//1_000_000,'end':finish//1_000_000-1}
                else:
                    endpoint=c['endpoint'];params={'symbol':symbol,'interval':'1d','startTime':cursor//1000,'endTime':finish//1000-1,'limit':1000}
                body,p=request(directory,f'{cohort}-{symbol}-day-{page:02}',endpoint,params)
                raw=body['result'] if cohort=='native' else body
                if not isinstance(raw,list) or len(raw)>(2000 if cohort=='native' else 1000):raise ValueError('Unexpected response count')
                bars,bad=decode(raw,cohort,cursor,finish);allrows.extend(bars);rejected.extend(bad)
                p['accepted_rows']=len(bars);p['rejected']=bad;pages.append(p);cursor=finish
                print(canonical({'acquisition':cohort,'market':market,'page':page,'accepted':len(bars),'rejected':len(bad)}),flush=True)
            if cursor<end:raise ValueError('Acquisition page budget exhausted')
            filename=f'{cohort}-{market.split(":")[1]}-daily.jsonl.gz';h=hashlib.sha256()
            raw=''.join(canonical(b)+'\n' for b in allrows).encode();h.update(raw);path=directory/filename
            if path.exists():
                if gzip.decompress(path.read_bytes())!=raw:raise ValueError('Normalized inputs changed')
            else:
                with gzip.open(path,'xb') as f:f.write(raw)
            manifest['cohorts'][cohort][market]={'file':filename,'rows':len(allrows),'sha256_lines':h.hexdigest(),'pages':pages,
                'first_us':allrows[0]['start_us'] if allrows else None,'last_us':allrows[-1]['end_us'] if allrows else None,
                'gaps':sum(a['end_us']!=b['start_us'] for a,b in zip(allrows,allrows[1:])),'rejected':len(rejected)}
    manifest['checksum']=digest(manifest)
    path=directory/'inputs.json'
    if path.exists():
        if checked(path)!=manifest:raise ValueError('Manifest differs')
    else:write(path,manifest)
    return manifest


def read_data(directory,meta):
    raw=gzip.decompress((directory/meta['file']).read_bytes())
    if hashlib.sha256(raw).hexdigest()!=meta['sha256_lines']:raise ValueError('Input lines changed')
    rows=[json.loads(line) for line in raw.splitlines()]
    if len(rows)!=meta['rows']:raise ValueError('Input count differs')
    return rows


def run(directory, plan):
    manifest=checked(directory/'inputs.json')
    if manifest['protocol_checksum']!=plan['checksum']:raise ValueError('Protocol binding mismatch')
    report={'protocol_checksum':plan['checksum'],'input_checksum':manifest['checksum'],'cohorts':{},
            'live_execution_enabled':False,'promotion_allowed':False}
    for cohort,meta in manifest['cohorts'].items():
        data={m:read_data(directory,meta[m]) for m in MARKETS}
        first={m:min(features(b),default=None) for m,b in data.items()}
        start=max([stamp(plan['cohorts'][cohort]['evaluate_start'])]+[t for t in first.values() if t is not None])
        end=stamp(plan['cohorts'][cohort]['end'])
        coverage={m:sum(start<t<=end for t in features(b)) for m,b in data.items()}
        out={'evaluation_start_us':start,'end_us':end,'context_ready_days':coverage,'results':{}}
        for scenario,parameters in SCENARIOS.items():
            control=simulate(data,plan['products'],'vol_long_control',parameters,start,end)
            for policy in POLICIES:
                result=control if policy=='vol_long_control' else simulate(data,plan['products'],policy,parameters,start,end)
                metrics=score(result,control if policy=='defensive' else None)
                filename=f'{cohort}-{policy}-{scenario}.json.gz'
                with gzip.open(directory/filename,'xt',encoding='utf-8') as f:f.write(canonical(result))
                out['results'].setdefault(policy,{})[scenario]={'score':metrics,'file':filename,'path_checksum':digest(result)}
                print(canonical({'cohort':cohort,'policy':policy,'scenario':scenario,'net':metrics['net_return'],
                                 'drawdown':metrics['max_close_drawdown'],'lower':metrics['monthly_log_mean_lower_95']}),flush=True)
        primary=out['results']['defensive']
        out['qualification']=qualification(*(primary[s]['score'] for s in SCENARIOS),coverage)
        report['cohorts'][cohort]=out
    report['checksum']=digest(report);write(directory/'report.json',report)
    print(canonical({'completed':True,'report_checksum':report['checksum']}),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['register','acquire','run','replay'])
    parser.add_argument('--destination',type=Path,default=DEST);args=parser.parse_args()
    directory=args.destination.resolve()
    if not directory.is_relative_to(ROOT/'artifacts'):raise ValueError('Use isolated artifacts')
    plan=register(directory)
    if args.action=='register':print(canonical({'registered':True,'checksum':plan['checksum']}))
    elif args.action=='acquire':acquire(directory,plan)
    elif args.action=='run':run(directory,plan)
    else:replay(directory,plan)


def replay(directory,plan):
    report=checked(directory/'report.json');manifest=checked(directory/'inputs.json');paths=0;orders=0
    for cohort,record in report['cohorts'].items():
        data={m:read_data(directory,manifest['cohorts'][cohort][m]) for m in MARKETS}
        for policy,cases in record['results'].items():
            for scenario,item in cases.items():
                result=simulate(data,plan['products'],policy,SCENARIOS[scenario],record['evaluation_start_us'],record['end_us'])
                with gzip.open(directory/item['file'],'rt',encoding='utf-8') as f:saved=json.load(f)
                if digest(result)!=item['path_checksum'] or result!=saved:raise ValueError('Offline path differs')
                if abs(result['reconciliation_error'])>1e-6:raise ValueError('Ledger reconciliation differs')
                paths+=1;orders+=len(result['orders'])
    proof={'protocol_checksum':plan['checksum'],'input_checksum':manifest['checksum'],'report_checksum':report['checksum'],
           'reproduced_paths':paths,'reproduced_orders':orders,'network_used':False,'live_db_used':False}
    proof['checksum']=digest(proof);write(directory/'replay-proof.json',proof);print(canonical(proof))


if __name__=='__main__':main()
