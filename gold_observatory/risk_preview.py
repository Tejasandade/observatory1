"""Declared-account risk scenarios. Never an order authorization or broker state."""
import math
from pydantic import BaseModel, ConfigDict, Field


class RiskScenario(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    instrument: str = 'delta:PAXGUSD'
    side: str = Field(pattern='^(long|short)$')
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: float = Field(gt=0)
    equity: float|None = Field(default=None,gt=0)
    peak_equity: float|None = Field(default=None,gt=0)
    free_margin: float|None = Field(default=None,ge=0)
    day_pnl: float|None = None
    existing_open_risk: float|None = Field(default=None,ge=0)
    existing_gross_notional: float|None = Field(default=None,ge=0)
    correlated_gross_notional: float|None = Field(default=None,ge=0)
    risk_budget: float|None = Field(default=None,gt=0)
    daily_loss_limit: float|None = Field(default=None,gt=0)
    drawdown_limit: float|None = Field(default=None,gt=0)
    gross_notional_limit: float|None = Field(default=None,gt=0)
    correlated_notional_limit: float|None = Field(default=None,gt=0)
    contract_multiplier: float|None = Field(default=None,gt=0)
    margin_per_unit: float|None = Field(default=None,gt=0)
    round_trip_cost_per_unit: float|None = Field(default=None,ge=0)
    quantity_step: float|None = Field(default=None,gt=0)
    minimum_quantity: float|None = Field(default=None,gt=0)
    maximum_quantity: float|None = Field(default=None,gt=0)
    minimum_rr: float|None = Field(default=None,ge=0)


def preview(scenario, fresh_quote=False):
    p = scenario.model_dump() if isinstance(scenario,RiskScenario) else RiskScenario.model_validate(scenario).model_dump()
    missing = [k for k,v in p.items() if v is None]
    reasons = []
    if missing: reasons.append('Unconfigured account, policy or contract fields: '+', '.join(missing))
    if not fresh_quote: reasons.append('Fresh same-market server quote is required.')
    long = p['side']=='long'
    if not (p['stop']<p['entry']<p['target'] if long else p['target']<p['entry']<p['stop']):
        reasons.append('Entry, stop and target do not match the declared side.')
    result = {'status':'blocked','reasons':reasons,'missing_fields':missing,'dry_run_only':True,'execution_eligible':False,
              'basis':'Declared account and contract scenario only; not synchronized broker equity, positions, orders or verified protection. No order can be authorized by this result.'}
    if reasons:return result
    if p['peak_equity']<p['equity'] or p['minimum_quantity']>p['maximum_quantity']:
        result['reasons']=['Inconsistent peak equity or quantity bounds.'];return result
    loss = abs(p['entry']-p['stop'])*p['contract_multiplier']+p['round_trip_cost_per_unit']
    reward = abs(p['target']-p['entry'])*p['contract_multiplier']-p['round_trip_cost_per_unit']
    if reward<=0 or reward/loss<p['minimum_rr']:
        result['reasons']=['Net reward-to-risk is below the declared policy.'];return result
    daily = p['daily_loss_limit']-max(0,-p['day_pnl'])-p['existing_open_risk']
    drawdown = p['drawdown_limit']-(p['peak_equity']-p['equity'])-p['existing_open_risk']
    notional = p['entry']*p['contract_multiplier']
    ceilings = {'trade_risk':p['risk_budget']/loss,'equity':(p['equity']-p['existing_open_risk'])/loss,'daily_loss':daily/loss,'drawdown':drawdown/loss,
                'margin':p['free_margin']/p['margin_per_unit'],'quantity':p['maximum_quantity'],
                'gross_exposure':(p['gross_notional_limit']-p['existing_gross_notional'])/notional,
                'correlated_exposure':(p['correlated_notional_limit']-p['correlated_gross_notional'])/notional}
    raw = min(ceilings.values())
    quantity = max(0,math.floor(raw/p['quantity_step'])*p['quantity_step'])
    if quantity<p['minimum_quantity']:
        result['reasons']=['Remaining risk, loss, exposure or margin headroom is below the minimum quantity.']
        result['limiting_constraint']=min(ceilings,key=ceilings.get);return result
    result.update(status='scenario_within_declared_limits',quantity=quantity,maximum_loss_scenario=quantity*loss,
                  net_reward_scenario=quantity*reward,net_rr=reward/loss,notional=quantity*notional,
                  margin_scenario=quantity*p['margin_per_unit'],limiting_constraint=min(ceilings,key=ceilings.get))
    return result
