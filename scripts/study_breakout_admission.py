"""Freeze and test a new admission contract; original producers stay unchanged."""
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.breakout_admission import VERSION,FRAMES,HOLD,SCENARIOS,SETTINGS,proposals,path,portfolio,score
from scripts.study_defensive_swing import checked,read_data,canonical,digest,write,sha,stamp

DEST=ROOT/'artifacts/breakout-admission-20261102'
INPUTS=ROOT/'artifacts/trade-quality-inputs-20261102'
PERIODS={'development':['2026-03-01T00:00:00Z','2026-07-01T00:00:00Z'],
         'qualification':['2026-07-01T00:00:00Z','2026-09-01T00:00:00Z'],
         'evaluation':['2026-09-01T00:00:00Z','2026-11-01T00:00:00Z']}
CODE=['gold_observatory/breakout_admission.py','scripts/study_breakout_admission.py']


def load_rows(meta):
    p=INPUTS/meta['file'];raw=gzip.decompress(p.read_bytes())
    if hashlib.sha256(raw).hexdigest()!=meta['sha256_json_lines']:raise ValueError('Native input changed')
    rows=[json.loads(line) for line in raw.splitlines()]
    if len(rows)!=meta['rows']:raise ValueError('Native row count differs')
    return rows


def main():
    DEST.mkdir(exist_ok=True)
    source=checked(INPUTS/'manifest.json');old=checked(ROOT/'artifacts/persistent-portfolio-20261102/protocol.json')
    products={m:{**p,'declared_cost':120. if m.endswith('BTCUSD') else 1.25} for m,p in old['products'].items()}
    core={'version':VERSION,'registered_utc':datetime.now(timezone.utc).isoformat(),'code_sha256':{f:sha(ROOT/f) for f in CODE},
          'input_checksum':source['checksum'],'products':products,'frames':FRAMES,'hold_bars':HOLD,'settings':SETTINGS,'scenarios':SCENARIOS,'periods':PERIODS,
          'primary':'Pooled BTC/PAXG single position per asset, closed break admission. No parameter fitting or variant selection.',
          'rule':'Frozen preceding 20-bar range; close outside, origin range<=3 prior ATR; stop origin opposite extreme +/- .1 prior ATR; target one frozen range beyond boundary. No retest requirement. Full extra native-bar delay before next open, two bars in stress. Objective consumed before entry disqualifies. Max cost share 25%, spread share 10%; no fabricated price-level entry or minimum reward/risk discount in the live producer.',
          'costs':'Original sampled spread, adverse tick per fill, max(declared BTC120/PAXG1.25, both current taker legs +18% GST), adverse 10.95% annual notional carry. Stress doubles cost and uses adverse entire exit-bar extreme for stops. Dual-barrier bars always stop first. Native traded OHLC, not executable historical bid/ask or verified funding settlements.',
          'qualification':'At least 100 evaluation admissions, 40 entry dates, zero unknown paths; positive netR both assets, positive 97.5% lower seven-day-block daily netR in qualification and evaluation; stress evaluation lower bound also positive. No auto-promotion.',
          'limits':'All these price periods have been inspected previously; this is exploratory chronological testing, not certified untouched. Current screenshots on 2 November are excluded from the evaluation period. Multiple past strategy searches are not erased by within-test resampling. No actual-account return claimed from netR evidence.',
          'promotion_allowed':False,'execution_enabled':False}
    pp=DEST/'protocol.json'
    if not pp.exists():core['checksum']=digest(core);write(pp,core)
    plan=checked(pp)
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen breakout producer changed')
    if plan['input_checksum']!=source['checksum']:raise ValueError('Input binding changed')
    candidates={p:{s:[] for s in SCENARIOS} for p in PERIODS};counts={p:{s:Counter() for s in SCENARIOS} for p in PERIODS};rows_read=0
    for market,product in products.items():
        for frame in FRAMES:
            bars=load_rows(source['markets'][market]['native'][frame]);rows_read+=len(bars)
            for seed in proposals(bars,frame,product['tick']):
                for period,(lo,hi) in PERIODS.items():
                    start,end=stamp(lo),stamp(hi)
                    if not start<=seed['origin_us']<end:continue
                    for scenario,parameters in SCENARIOS.items():
                        r=path(bars,seed,product,parameters,start,end);counts[period][scenario][r['status']]+=1
                        if r.get('entry_us') is not None:candidates[period][scenario].append({**r,'market':market})
            print(canonical({'cohort':market+' '+frame,'native_rows':len(bars)}),flush=True)
    report={'protocol_checksum':plan['checksum'],'native_rows':rows_read,'results':{},'promotion_allowed':False,'execution_enabled':False}
    for period,(lo,hi) in PERIODS.items():
        report['results'][period]={}
        for scenario,items in candidates[period].items():
            admitted,skipped=portfolio(items);metrics=score(admitted,stamp(lo),stamp(hi));name=period+'-'+scenario+'.json.gz'
            data={'rows':admitted,'score':metrics,'overlap_skipped':skipped,'proposal_counts':dict(counts[period][scenario])}
            with gzip.open(DEST/name,'xt',encoding='utf-8') as f:f.write(canonical(data))
            report['results'][period][scenario]={'score':metrics,'file':name,'checksum':digest(data),'overlap_skipped':skipped,'proposal_counts':dict(counts[period][scenario])}
            print(canonical({'period':period,'scenario':scenario,'admissions':metrics['admissions'],'net_r':metrics['sum_net_r'],'lower':metrics['daily_sum_net_r_lower_97_5']}),flush=True)
    q=report['results']['qualification']['base']['score'];e=report['results']['evaluation']['base']['score'];s=report['results']['evaluation']['stress']['score']
    checks={'evaluation_admissions_100':e['admissions']>=100,'entry_dates_40':e['entry_days']>=40,
            'zero_unknown':all(x['unknown_paths']==0 for x in (q,e,s)),
            'both_assets_positive':len(e['by_market'])==2 and all(x['sum_net_r']>0 for x in e['by_market'].values()),
            'qualification_lower_positive':(q['daily_sum_net_r_lower_97_5'] or -1)>0,
            'evaluation_lower_positive':(e['daily_sum_net_r_lower_97_5'] or -1)>0,
            'stress_lower_positive':(s['daily_sum_net_r_lower_97_5'] or -1)>0}
    report['qualification_checks']=checks;report['historical_evidence_gate_passed']=all(checks.values());report['checksum']=digest(report);write(DEST/'report.json',report)
    print(canonical({'completed':True,'checks':checks,'checksum':report['checksum']}),flush=True)


if __name__=='__main__':main()
