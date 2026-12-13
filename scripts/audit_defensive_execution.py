"""Declared extra execution allowance audit of the unchanged swing producer."""
from copy import deepcopy
from datetime import datetime, timezone
import gzip
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.defensive_swing import MARKETS, simulate, score
from scripts.study_defensive_swing import DEST, checked, sha, digest, write, read_data, canonical
from scripts.audit_defensive_swing import independent_cash_ledger, episodes


def main():
    parent=checked(DEST/'protocol.json');report=checked(DEST/'report.json');inputs=checked(DEST/'inputs.json')
    spec={'registered_utc':datetime.now(timezone.utc).isoformat(),'parent_protocol':parent['checksum'],
          'parent_report':report['checksum'],'producer_hashes':parent['code_sha256'],
          'runner_sha256':sha(Path(__file__)),
          'extra_round_trip_allowance_per_underlying_unit':{'delta:BTCUSD':120.,'delta:PAXGUSD':1.25},
          'interpretation':'Add half this allowance to adverse slippage on every turnover leg, in addition to all original taker/GST/friction/carry charges. Thus more conservative than using it as an all-in cost floor. Hypothetical allowance; not an observed fill.',
          'cases':{'allowance_base_timing':{'fee_multiplier':1.,'delay_days':1,'annual_carry':.1095},
                   'double_allowance_delayed_high_carry':{'fee_multiplier':2.,'delay_days':2,'annual_carry':.219}},
          'analysis':'Post-primary diagnostic, fixed before these results; no signal or threshold changes; no promotion.'}
    spec['checksum']=digest(spec);write(DEST/'execution-audit-plan.json',spec)
    for n,h in parent['code_sha256'].items():
        if sha(ROOT/n)!=h:raise ValueError('Frozen producer changed')
    products=deepcopy(parent['products'])
    for m,cost in spec['extra_round_trip_allowance_per_underlying_unit'].items():products[m]['slippage']+=cost/2
    c=report['cohorts']['spot_transfer'];data={m:read_data(DEST,inputs['cohorts']['spot_transfer'][m]) for m in MARKETS}
    out={'plan_checksum':spec['checksum'],'results':{}}
    for name,parameters in spec['cases'].items():
        r=simulate(data,products,'defensive',parameters,c['evaluation_start_us'],c['end_us'])
        independent_cash_ledger(r,data);filename='execution-audit-'+name+'.json.gz'
        with gzip.open(DEST/filename,'xt') as f:f.write(canonical(r))
        out['results'][name]={'score':score(r),'file':filename,'path_checksum':digest(r),
                              'completed_cycles':len(episodes(r))}
        print(canonical({'case':name,'net':out['results'][name]['score']['net_return']}),flush=True)
    out['checksum']=digest(out);write(DEST/'execution-audit.json',out)


if __name__=='__main__':main()
