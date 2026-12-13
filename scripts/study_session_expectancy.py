"""Separately frozen policy correction, reuses every original model prediction."""
from datetime import datetime,timezone
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import session_expectancy_policy as policy
from gold_observatory.session_net_engine import SCENARIOS
from gold_observatory.breakout_admission import score
from scripts.study_session_net_engine import PERIODS
from scripts.study_defensive_swing import checked,write,digest,sha,stamp,canonical

PARENT=ROOT/'artifacts/session-net-engine-20261103'
DEST=ROOT/'artifacts/session-expectancy-20261103'


def main():
    DEST.mkdir(exist_ok=True);parent=checked(PARENT/'protocol.json');original=checked(PARENT/'report.json')
    path=DEST/'protocol.json'
    if not path.exists():
        plan={'version':policy.VERSION,'registered_utc':datetime.now(timezone.utc).isoformat(),
              'parent_protocol':parent['checksum'],'parent_report':original['checksum'],
              'code_sha256':{**parent['code_sha256'],'gold_observatory/session_expectancy_policy.py':sha(ROOT/'gold_observatory/session_expectancy_policy.py'),
                            'scripts/study_session_expectancy.py':sha(Path(__file__))},
              'prediction_files':{n:sha(PARENT/(n+'-predictions.jsonl.gz')) for n in SCENARIOS},
              'change':'Remove the fixed 55% profit-hit-rate filter from a net-expectancy objective. Same models, actual calibrated probabilities, minimum expected net 0.15R, costs, stops, horizon, side selection and dates. No new fit or threshold search.',
              'reason':'Positive expected net payoff does not require a majority of profitable trades. Profit probability is not candle-colour probability.',
              'selection_bias':'Policy change followed seeing zero admissions and score distributions from the primary study. This is explicitly post-primary research, not independent holdout proof.',
              'gate':'June calibration must have >=12 admissions and >=10 entry dates with positive 97.5% seven-day-block daily netR lower bound. July-August and September-October each need >=30 trades and >=20 entry dates, both assets net positive, zero unknown paths, positive lower bounds. Evaluation stress lower bound must also be positive. Failure in any period forbids promotion.',
              'promotion_allowed':False,'execution_enabled':False}
        plan['checksum']=digest(plan);write(path,plan)
    plan=checked(path)
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen expectancy producer changed')
    result={'protocol_checksum':plan['checksum'],'parent_report':original['checksum'],'results':{},
            'promotion_allowed':False,'execution_enabled':False}
    for scenario in SCENARIOS:
        source=PARENT/(scenario+'-predictions.jsonl.gz')
        if sha(source)!=plan['prediction_files'][scenario]:raise ValueError('Parent predictions changed')
        with gzip.open(source,'rt') as f:rows=[json.loads(line) for line in f]
        expected=[r['expected_net_r'] for r in rows];prob=[r['probability_positive_net'] for r in rows]
        for period in ('probability_calibration','qualification','evaluation'):
            lo,hi=[stamp(s) for s in PERIODS[period]];admissions,skips=policy.select(rows,expected,prob,lo,hi,SCENARIOS[scenario]);metrics=score(admissions,lo,hi)
            name=period+'-'+scenario+'.json.gz';payload={'rows':admissions,'score':metrics,'skipped':skips}
            with gzip.open(DEST/name,'xt') as f:f.write(canonical(payload))
            result['results'].setdefault(period,{})[scenario]={'score':metrics,'file':name,'checksum':digest(payload)}
            print(canonical({'period':period,'scenario':scenario,'trades':metrics['admissions'],'net_r':metrics['sum_net_r'],'lower':metrics['daily_sum_net_r_lower_97_5']}),flush=True)
    c=result['results']['probability_calibration']['base']['score'];q=result['results']['qualification']['base']['score'];e=result['results']['evaluation']['base']['score'];s=result['results']['evaluation']['stress']['score']
    checks={'calibration_sample':c['admissions']>=12 and c['entry_days']>=10,
            'later_samples':all(r['admissions']>=30 and r['entry_days']>=20 for r in (q,e)),
            'both_assets_positive_both_later_periods':all(len(r['by_market'])==2 and all(v['sum_net_r']>0 for v in r['by_market'].values()) for r in (q,e)),
            'all_required_lower_bounds_positive':all((r['daily_sum_net_r_lower_97_5'] or -1)>0 for r in (c,q,e,s)),
            'zero_unknown':all(r['unknown_paths']==0 for r in (c,q,e,s))}
    result['checks']=checks;result['historical_gate_passed']=all(checks.values());result['checksum']=digest(result);write(DEST/'report.json',result)
    print(canonical({'complete':True,'checks':checks,'checksum':result['checksum']}),flush=True)


if __name__=='__main__':main()
