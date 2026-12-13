"""Fully paid spot implementation of the frozen slow-horizon signal.

Cash purchases pay the complete notional plus commission. No shorts, loans,
leverage, perpetual funding or cash yield are permitted. No broker adapter.
"""
from datetime import datetime,timezone
import math

from .defensive_swing import DAY,features,targets as original_targets,MARKETS as ORIGINAL_MARKETS,score
from .persistent_portfolio import round_quantity

VERSION='funded-spot-swing-v1'
MARKETS=('spot:PAXGUSDT','spot:BTCUSDT')
POLICIES=('defensive','vol_long_control','cash_control')
SCENARIOS={'base':{'fee_multiplier':1.,'delay_days':1},
           'double_cost_delay':{'fee_multiplier':2.,'delay_days':2},
           'quadruple_cost_delay':{'fee_multiplier':4.,'delay_days':3}}


def weights(policy,context):
    old={o:context.get(m) for o,m in zip(ORIGINAL_MARKETS,MARKETS)}
    result=original_targets(policy,old)
    return {m:result[o] for o,m in zip(ORIGINAL_MARKETS,MARKETS)}


class CashAccount:
    def __init__(self,products,scenario):
        self.products=products;self.scenario=scenario;self.cash=10000.;self.q=dict.fromkeys(MARKETS,0.)
        self.lots={};self.orders=[];self.closed=[];self.fees=0.;self.friction=0.;self.turnover=0.;self.minimum_cash=10000.

    def equity(self,prices):return self.cash+sum(self.q[m]*prices.get(m,0.) for m in MARKETS)

    def order(self,m,target,mid,stamp,reason):
        p=self.products[m];mul=self.scenario['fee_multiplier'];old=self.q[m];step=p['contract_value']
        target=round_quantity(max(0.,target),step);delta=target-old
        if abs(delta)<step/2:return
        direction=1 if delta>0 else -1
        friction=(p['spread']/2+p['slippage'])*mul
        fill=(math.ceil((mid+friction)/p['tick']-1e-9) if direction>0 else math.floor((mid-friction)/p['tick']+1e-9))*p['tick']
        rate=p['taker_rate']*1.18*mul # An explicit 18% fee buffer, not personal-tax modeling.
        if delta>0:
            affordable=round_quantity(self.cash/(fill*(1+rate)),step)
            delta=min(delta,affordable);target=old+delta
        if abs(delta)*fill<p['min_notional'] or abs(delta)<step/2:return
        fee=abs(delta)*fill*rate;before=self.cash;self.cash-=delta*fill+fee
        if self.cash < -1e-7:raise ValueError('Spot purchase borrowed cash')
        self.cash=max(0.,self.cash);self.minimum_cash=min(self.minimum_cash,self.cash)
        self.fees+=fee;self.friction+=delta*(fill-mid);self.turnover+=abs(delta)*mid
        if delta>0:
            lot=self.lots.get(m)
            if lot:
                lot['average']=(lot['average']*old+fill*delta)/target;lot['fees']+=fee
            else:self.lots[m]={'entry_us':stamp,'average':fill,'fees':fee}
        else:
            lot=self.lots[m];sold=-delta;fraction=sold/old;entry_fee=lot['fees']*fraction
            gross=sold*(fill-lot['average'])
            self.closed.append({'market':m,'entry_us':lot['entry_us'],'exit_us':stamp,'quantity':sold,
                'entry':lot['average'],'exit':fill,'gross_pnl':gross,'entry_fee':entry_fee,'exit_fee':fee,
                'funding_debit':0.,'net_pnl':gross-entry_fee-fee,'reason':reason})
            if target>step/2:lot['fees']-=entry_fee
            else:self.lots.pop(m);target=0.
        self.q[m]=target
        self.orders.append({'market':m,'time_us':stamp,'quantity_before':old,'quantity_after':target,
            'fill':fill,'fee':fee,'friction':delta*(fill-mid),'reason':reason,'cash_before':before,'cash_after':self.cash})


def simulate(data,products,policy,scenario,start,end):
    idx={m:{b['start_us']:b for b in data[m]} for m in MARKETS};ctx={m:features(data[m]) for m in MARKETS}
    a=CashAccount(products,scenario);pending=[];decisions=[];history=[];unknown=[];last={};previous_time=None
    stamps=sorted({t for v in idx.values() for t in v if start<=t<end})
    for stamp in stamps:
        bars={m:idx[m].get(stamp) for m in MARKETS}
        if previous_time is not None and stamp!=previous_time+DAY and any(a.q.values()):unknown.append({'time_us':stamp,'reason':'Missing held day'})
        for m,b in bars.items():
            if b is None and a.q[m]:unknown.append({'time_us':stamp,'market':m,'reason':'Missing held asset day'})
        opens={m:b['open'] if b else last.get(m,0.) for m,b in bars.items()}
        due=[p for p in pending if p['execute_us']<=stamp];pending=[p for p in pending if p['execute_us']>stamp]
        if due:
            d=due[-1];q=d['quantities']
            for m in sorted(MARKETS,key=lambda m:q[m]-a.q[m]):
                if bars[m]:a.order(m,q[m],opens[m],stamp,'weekly_'+policy)
                elif q[m] or a.q[m]:unknown.append({'time_us':stamp,'reason':'Scheduled spot fill missing'})
        low=a.cash+sum(a.q[m]*(bars[m]['low'] if bars[m] else last.get(m,0.)) for m in MARKETS)
        for m,b in bars.items():
            if b:last[m]=b['close']
        equity=a.equity(last)
        if equity<=0:raise ValueError('Spot account insolvent')
        held={m:a.q[m]*last.get(m,0.)/equity for m in MARKETS};close=stamp+DAY
        if datetime.fromtimestamp(close/1e6,timezone.utc).weekday()==0:
            ready={m:ctx[m].get(close) for m in MARKETS};w=weights(policy,ready)
            if max(abs(w[m]-held[m]) for m in MARKETS)>=.05:
                q={m:round_quantity(w[m]*equity/last[m],products[m]['contract_value']) if w[m] and m in last else 0. for m in MARKETS}
                d={'decision_us':close,'execute_us':close+scenario['delay_days']*DAY,'weights':w,'quantities':q,'context':ready}
                decisions.append(d);pending.append(d)
        history.append({'time_us':close,'equity':equity,'cash':a.cash,'low_equity_bound':low,
                        'gross_weight':sum(held.values()),'weights':held,'funding_debit':0.})
        previous_time=stamp
    if history:
        for m in MARKETS:
            if a.q[m]:a.order(m,0.,last[m],history[-1]['time_us'],'terminal_liquidation')
        if any(a.q.values()):raise ValueError('Terminal spot dust cannot be liquidated under the frozen notional filter')
        history[-1]['equity']=a.cash;history[-1]['cash']=a.cash
        history[-1]['low_equity_bound']=min(history[-1]['low_equity_bound'],a.cash)
    return {'version':VERSION,'execution_contract':'fully_funded_spot','quote_currency':'USDT',
        'policy':policy,'scenario':scenario,'history':history,'decisions':decisions,'orders':a.orders,'closed_lots':a.closed,
        'unknown':unknown,'final_equity':a.cash,'fees':a.fees,'friction':a.friction,'carry_debits':0.,'turnover':a.turnover,
        'minimum_cash':a.minimum_cash,'borrowing_enabled':False,'cash_yield':0.,
        'reconciliation_error':a.cash-10000-sum(t['net_pnl'] for t in a.closed)}
