import pytest
from gold_observatory.risk_preview import RiskScenario,preview


def scenario(**changes):
    p={'side':'long','entry':100,'stop':98,'target':106,'equity':10000,'peak_equity':10000,
       'free_margin':5000,'day_pnl':0,'existing_open_risk':0,'existing_gross_notional':0,
       'correlated_gross_notional':0,'risk_budget':100,'daily_loss_limit':300,'drawdown_limit':500,
       'gross_notional_limit':20000,'correlated_notional_limit':10000,'contract_multiplier':1,
       'margin_per_unit':10,'round_trip_cost_per_unit':.1,'quantity_step':1,'minimum_quantity':1,
       'maximum_quantity':100,'minimum_rr':1.5}
    return RiskScenario(**{**p,**changes})


def test_size_floors_and_never_authorizes_orders():
    out=preview(scenario(),True)
    assert out['status']=='scenario_within_declared_limits' and out['quantity']==47
    assert out['maximum_loss_scenario']<=100
    assert out['dry_run_only'] and not out['execution_eligible']
    assert preview(scenario(day_pnl=-295),True)['quantity']==2
    assert preview(scenario(correlated_gross_notional=9950),True)['status']=='blocked'
    assert preview(scenario(free_margin=5),True)['status']=='blocked'
    assert preview(scenario(existing_open_risk=301),True)['status']=='blocked'


def test_unknown_costs_stale_data_wrong_geometry_and_nan_block():
    assert preview(scenario(round_trip_cost_per_unit=None),True)['status']=='blocked'
    assert preview(scenario(),False)['status']=='blocked'
    assert preview(scenario(stop=101),True)['status']=='blocked'
    assert preview(scenario(side='short',stop=102,target=94),True)['status']=='scenario_within_declared_limits'
    with pytest.raises(ValueError):scenario(equity=float('nan'))
