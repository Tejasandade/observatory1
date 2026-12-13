"""Independent ledger reconstruction and declared post-result diagnostics.

Never chooses/promotes a variant. The primary study and its failed gate remain
unchanged. Diagnostics separate the effects of friction and execution timing.
"""
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.defensive_swing import DAY, MARKETS, features, simulate, score
from scripts.study_defensive_swing import DEST, checked, read_data, digest, write, canonical, sha

CASES={
    'double_execution_cost_same_day':{'fee_multiplier':2.,'delay_days':1,'annual_carry':.1095},
    'delay_only_two_days':{'fee_multiplier':1.,'delay_days':2,'annual_carry':.1095},
    'double_cost_three_days':{'fee_multiplier':2.,'delay_days':3,'annual_carry':.1095},
    '40_percent_carry_double_cost_same_day':{'fee_multiplier':2.,'delay_days':1,'annual_carry':.40},
}


def independent_cash_ledger(result,data):
    """Spot cash+inventory equals derivative marked equity for unlevered longs.

    Does not call Account.order/mark, read its lots, or reuse its PnL equations.
    Every opening purchase pays its *whole* fill notional from cash; sales return
    whole proceeds. Daily funding debits are separate cash outflows.
    """
    idx={m:{b['end_us']:b['close'] for b in data[m]} for m in MARKETS}
    events=sorted(result['orders'],key=lambda e:e['time_us']);position=dict.fromkeys(MARKETS,0.)
    cash=10000.;cursor=0;last={};error=0.;holdings_min=0.
    for i,row in enumerate(result['history']):
        start=row['time_us']-DAY
        while cursor<len(events) and events[cursor]['time_us']<=start:
            e=events[cursor];m=e['market']
            if abs(position[m]-e['quantity_before'])>1e-9:raise ValueError('Order quantity continuity differs')
            quantity=e['quantity_after']-position[m]
            cash-=quantity*e['fill']+e['fee'];position[m]=e['quantity_after'];cursor+=1
            holdings_min=min(holdings_min,position[m])
        cash-=row['funding_debit']
        for m in MARKETS:
            if row['time_us'] in idx[m]:last[m]=idx[m][row['time_us']]
        if i==len(result['history'])-1:
            while cursor<len(events):
                e=events[cursor];m=e['market']
                if e['time_us']!=row['time_us'] or e['reason']!='terminal_liquidation':
                    raise ValueError('Unexpected post-history order')
                quantity=e['quantity_after']-position[m]
                cash-=quantity*e['fill']+e['fee'];position[m]=e['quantity_after'];cursor+=1
        equity=cash+sum(position[m]*last.get(m,0.) for m in MARKETS)
        error=max(error,abs(equity-row['equity']))
    if error>1e-6 or any(abs(q)>1e-9 for q in position.values()) or holdings_min<0:
        raise ValueError('Independent cash/inventory reconstruction failed')
    return error


def episodes(result):
    groups={}
    for t in result['closed_lots']:
        key=(t['market'],t['entry_us'])
        g=groups.setdefault(key,{'market':key[0],'entry_us':key[1],'last_exit_us':0,'net_pnl':0.,
                                  'fees':0.,'carry':0.,'partial_exit_fragments':0})
        g['last_exit_us']=max(g['last_exit_us'],t['exit_us']);g['net_pnl']+=t['net_pnl']
        g['fees']+=t['entry_fee']+t['exit_fee'];g['carry']+=t['funding_debit'];g['partial_exit_fragments']+=1
    return sorted(groups.values(),key=lambda g:(g['entry_us'],g['market']))


def main():
    plan=checked(DEST/'protocol.json');report=checked(DEST/'report.json');inputs=checked(DEST/'inputs.json')
    for file,h in plan['code_sha256'].items():
        if sha(ROOT/file)!=h:raise ValueError('Frozen producer changed')
    path=DEST/'audit-plan.json'
    if path.exists():audit=checked(path)
    else:
        audit={'registered_utc':datetime.now(timezone.utc).isoformat(),'parent_report':report['checksum'],
               'producer_code_sha256':plan['code_sha256'],'auditor_sha256':sha(Path(__file__)),
               'cases':CASES,'primary_rule_changed':False,'case_selection':'Post-result diagnostics; cost, timing and carry sensitivities, not new independent confirmation or a variant-selection tournament.',
               'start_end':'Unchanged primary spot transfer evaluation period','promotion_allowed':False}
        audit['checksum']=digest(audit);write(path,audit)
    if audit['parent_report']!=report['checksum'] or audit['auditor_sha256']!=sha(Path(__file__)):
        raise ValueError('Audit registration changed')
    output={'parent_report':report['checksum'],'audit_plan':audit['checksum'],'paths_checked':0,
            'maximum_cash_inventory_error':0.,'primary_episodes':{},'diagnostics':{}}
    for cohort,record in report['cohorts'].items():
        data={m:read_data(DEST,inputs['cohorts'][cohort][m]) for m in MARKETS}
        for policy,cases in record['results'].items():
            for scenario,meta in cases.items():
                with gzip.open(DEST/meta['file'],'rt') as f:result=json.load(f)
                if digest(result)!=meta['path_checksum']:raise ValueError('Saved path changed')
                e=independent_cash_ledger(result,data)
                output['maximum_cash_inventory_error']=max(e,output['maximum_cash_inventory_error']);output['paths_checked']+=1
                if policy=='defensive':
                    ep=episodes(result)
                    output['primary_episodes'][cohort+'-'+scenario]={'cycles':len(ep),'profitable_cycles':sum(e['net_pnl']>0 for e in ep),
                        'cycles_are_independent_trials':False,'rows':ep}
        if cohort!='spot_transfer':continue
        for name,parameters in audit['cases'].items():
            result=simulate(data,plan['products'],'defensive',parameters,record['evaluation_start_us'],record['end_us'])
            e=independent_cash_ledger(result,data)
            output['maximum_cash_inventory_error']=max(e,output['maximum_cash_inventory_error'])
            filename='audit-'+name+'.json.gz'
            with gzip.open(DEST/filename,'xt') as f:f.write(canonical(result))
            output['diagnostics'][name]={'score':score(result),'file':filename,'path_checksum':digest(result)}
            print(canonical({'diagnostic':name,'net':output['diagnostics'][name]['score']['net_return']}),flush=True)
        primary=report['cohorts'][cohort]['results']['defensive']['base']
        with gzip.open(DEST/primary['file'],'rt') as f:base=json.load(f)
        logs={}
        previous=10000.
        for h in base['history']:
            year=datetime.fromtimestamp((h['time_us']-1)/1e6,timezone.utc).year
            logs[year]=logs.get(year,0.)+__import__('math').log(h['equity']/previous);previous=h['equity']
        import math
        output['leave_one_calendar_year_out_diagnostic']={str(y):math.exp(sum(v for k,v in logs.items() if k!=y))-1 for y in logs}
        # This is a return attribution of the same path, not a re-invested
        # executable strategy that somehow knew which year to skip.
        output['leave_one_year_out_is_executable_test']=False
        output['asset_pnl_attribution']={m:sum(t['net_pnl'] for t in base['closed_lots'] if t['market']==m) for m in MARKETS}
    output['checksum']=digest(output);write(DEST/'audit.json',output)
    print(canonical({'audited_paths':output['paths_checked'],'max_independent_ledger_error':output['maximum_cash_inventory_error'],
                     'checksum':output['checksum']}),flush=True)


if __name__=='__main__':main()
