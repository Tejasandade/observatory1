from copy import deepcopy
import math

import pytest

from gold_observatory import defensive_swing as ds


def prices(n=900):
    output={}
    for j,m in enumerate(ds.MARKETS):
        rows=[]
        for i in range(n):
            o=100*math.exp(.001*i)+j
            c=o*math.exp(.001)
            rows.append({'start_us':i*ds.DAY,'end_us':(i+1)*ds.DAY,
                         'open':o,'high':c*1.002,'low':o*.998,'close':c,'volume':100})
        output[m]=rows
    return output


def products():
    return {m:{'spread':.1,'slippage':.02,'tick':.01,'taker_rate':.0005,
               'contract_value':.001,'interval_hours':8} for m in ds.MARKETS}


def test_feature_prefix_is_causal_and_gap_requires_full_new_context():
    data=prices();m=ds.MARKETS[0];original=ds.features(data[m]);changed=deepcopy(data[m])
    for row in changed[500:]:
        for key in ('open','high','low','close'):row[key]*=2
    altered=ds.features(changed)
    assert {t:c for t,c in original.items() if t<=500*ds.DAY}=={t:c for t,c in altered.items() if t<=500*ds.DAY}
    gapped=ds.features(data[m][:400]+data[m][401:])
    assert not any(401*ds.DAY<=t<654*ds.DAY for t in gapped)
    assert 654*ds.DAY in gapped


def test_target_rules_never_short_or_lever_and_missing_asset_stays_cash():
    context={m:{'volatility':.05,'participation':1.} for m in ds.MARKETS}
    w=ds.targets('defensive',context)
    assert sum(w.values())==pytest.approx(.995)
    assert all(0<=x<=.60 for x in w.values())
    context[ds.MARKETS[0]]['participation']=0
    w=ds.targets('defensive',context)
    assert w[ds.MARKETS[0]]==0 and w[ds.MARKETS[1]]==.60
    assert ds.targets('defensive',{})==dict.fromkeys(ds.MARKETS,0.)


def test_delayed_frozen_orders_carry_and_lots_reconcile():
    result=ds.simulate(prices(),products(),'defensive',ds.SCENARIOS['base'],300*ds.DAY,850*ds.DAY)
    assert result['decisions'] and result['orders']
    first=result['decisions'][0];fill=result['orders'][0]
    assert fill['time_us']>=first['decision_us']+ds.DAY
    assert all(o['quantity_after']>=0 for o in result['orders'])
    assert result['carry_debits']>0 and result['fees']>0
    assert abs(result['reconciliation_error'])<1e-7
    assert sum(x['funding_debit'] for x in result['closed_lots'])==pytest.approx(result['carry_debits'])
    assert sum(x['entry_fee']+x['exit_fee'] for x in result['closed_lots'])==pytest.approx(result['fees'])


def test_cash_control_and_unobserved_held_days_are_not_fabricated_profit():
    data=prices()
    cash=ds.simulate(data,products(),'cash_control',ds.SCENARIOS['base'],300*ds.DAY,850*ds.DAY)
    assert cash['final_equity']==10000 and not cash['orders']
    for m in ds.MARKETS:data[m]=[b for b in data[m] if b['start_us']!=500*ds.DAY]
    result=ds.simulate(data,products(),'defensive',ds.SCENARIOS['base'],300*ds.DAY,850*ds.DAY)
    assert result['unknown']


def test_stress_costs_and_delay_actually_change_execution():
    data=prices();p=products()
    a=ds.simulate(data,p,'defensive',ds.SCENARIOS['base'],300*ds.DAY,850*ds.DAY)
    b=ds.simulate(data,p,'defensive',ds.SCENARIOS['execution_stress'],300*ds.DAY,850*ds.DAY)
    assert b['orders'][0]['time_us']==a['orders'][0]['time_us']+ds.DAY
    assert b['fees']>a['fees']
    assert b['final_equity']<a['final_equity']


def test_failed_coverage_or_statistical_gate_cannot_qualify():
    good={'months':60,'unknown_intervals':0,'net_return':.1,'monthly_log_mean_lower_95':.001,
          'max_close_drawdown':.1,'max_daily_low_drawdown_bound':.12,
          'year_returns':{'2021':.1,'2022':-.02,'2023':.1,'2024':.1,'2025':.1},
          'reconciliation_error':0,'paired_excess_monthly_log_lower_95':-.001}
    q=ds.qualification(good,good,good,dict.fromkeys(ds.MARKETS,800))
    assert q['historical_profit_qualified'] and not q['benchmark_relative_evidence']
    assert not q['forward_execution_validated'] and not q['live_execution_enabled']
    bad={**good,'monthly_log_mean_lower_95':-.001}
    assert not ds.qualification(bad,good,good,dict.fromkeys(ds.MARKETS,800))['historical_profit_qualified']
    assert not ds.qualification(good,good,good,dict.fromkeys(ds.MARKETS,30))['historical_profit_qualified']


def test_independent_inventory_reconstruction_detects_a_corrupt_fill_fee():
    from scripts.audit_defensive_swing import independent_cash_ledger, episodes
    data=prices()
    result=ds.simulate(data,products(),'defensive',ds.SCENARIOS['base'],300*ds.DAY,850*ds.DAY)
    assert independent_cash_ledger(result,data)<1e-6
    grouped=episodes(result)
    assert sum(g['net_pnl'] for g in grouped)==pytest.approx(result['final_equity']-10000)
    assert len(grouped)<len(result['closed_lots'])
    broken=deepcopy(result);broken['orders'][0]['fee']+=10
    with pytest.raises(ValueError,match='reconstruction'):
        independent_cash_ledger(broken,data)


def test_input_parser_quarantines_partial_days_and_refuses_duplicate_timestamps():
    from scripts.study_defensive_swing import decode
    spot=[0,'100','102','99','101','10',86_399_999]
    valid,bad=decode([spot],'spot_transfer',0,ds.DAY)
    assert len(valid)==1 and not bad
    shortened=list(spot);shortened[6]-=60_000
    valid,bad=decode([shortened],'spot_transfer',0,ds.DAY)
    assert not valid and len(bad)==1
    with pytest.raises(ValueError,match='timestamp'):
        decode([spot,spot],'spot_transfer',0,ds.DAY)
