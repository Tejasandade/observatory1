"""Separate cost from timing in the unchanged funded-spot research rule."""
from datetime import datetime,timezone
import gzip
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import funded_spot_swing as model
from gold_observatory.defensive_swing import score
from scripts.study_defensive_swing import checked,sha,digest,write,read_data,canonical
from scripts.verify_funded_spot_swing import marked_ledger

DEST=ROOT/'artifacts/funded-spot-swing-20261102';PARENT=ROOT/'artifacts/defensive-swing-20261102'


def main():
    plan=checked(DEST/'protocol.json');report=checked(DEST/'report.json');inputs=checked(PARENT/'inputs.json')
    spec={'registered_utc':datetime.now(timezone.utc).isoformat(),'parent_report':report['checksum'],
          'producer_hashes':plan['code_sha256'],'runner_sha256':sha(Path(__file__)),
          'cases':{'double_cost_same_day':{'fee_multiplier':2.,'delay_days':1},
                   'quadruple_cost_same_day':{'fee_multiplier':4.,'delay_days':1}},
          'purpose':'Post-primary one-factor execution-cost diagnostics. No strategy change, result-selected timing or live promotion.'}
    spec['checksum']=digest(spec);write(DEST/'cost-audit-plan.json',spec)
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen spot producer changed')
    data={new:read_data(PARENT,inputs['cohorts']['spot_transfer'][old]) for old,new in zip(model.ORIGINAL_MARKETS,model.MARKETS)}
    out={'plan_checksum':spec['checksum'],'cases':{}}
    for case,params in spec['cases'].items():
        r=model.simulate(data,plan['products'],'defensive',params,plan['start_us'],plan['end_us']);marked_ledger(r,data)
        file='cost-audit-'+case+'.json.gz'
        with gzip.open(DEST/file,'xt') as f:f.write(canonical(r))
        out['cases'][case]={'file':file,'score':score(r),'path_checksum':digest(r)}
        print(canonical({'case':case,'net':out['cases'][case]['score']['net_return'],
                         'lower':out['cases'][case]['score']['monthly_log_mean_lower_95']}),flush=True)
    out['checksum']=digest(out);write(DEST/'cost-audit.json',out)


if __name__=='__main__':main()
