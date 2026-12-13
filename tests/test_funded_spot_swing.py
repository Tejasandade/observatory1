from copy import deepcopy

import pytest

from gold_observatory import funded_spot_swing as fs
from test_defensive_swing import prices,products


def inputs():
    p=products();data=prices()
    return ({m:data[o] for o,m in zip(fs.ORIGINAL_MARKETS,fs.MARKETS)},
            {m:{**p[o],'min_notional':10.,'taker_rate':.002} for o,m in zip(fs.ORIGINAL_MARKETS,fs.MARKETS)})


def test_cash_purchase_pays_whole_notional_and_cannot_borrow():
    _,p=inputs();a=fs.CashAccount(p,fs.SCENARIOS['quadruple_cost_delay']);m=fs.MARKETS[0]
    a.order(m,100000.,100.,0,'buy')
    e=a.orders[-1];bought=e['quantity_after']
    assert bought<100 and a.cash>=0 and a.cash+bought*e['fill']+e['fee']==pytest.approx(10000.)
    assert e['cash_before']-bought*e['fill']-e['fee']==pytest.approx(e['cash_after'])
    a.order(m,0.,110.,1,'sell')
    assert not a.lots and not a.q[m]
    assert a.cash-10000==pytest.approx(sum(t['net_pnl'] for t in a.closed))


def test_partial_exits_reconcile_and_no_funding_is_invented():
    data,p=inputs()
    r=fs.simulate(data,p,'defensive',fs.SCENARIOS['base'],300*fs.DAY,850*fs.DAY)
    assert r['orders'] and r['carry_debits']==0 and r['borrowing_enabled'] is False
    assert r['minimum_cash']>=0 and abs(r['reconciliation_error'])<1e-6
    assert all(h['cash']>=0 and 0<=h['gross_weight']<=1+1e-9 for h in r['history'])
    assert all(o['quantity_after']>=0 for o in r['orders'])
    assert sum(t['entry_fee']+t['exit_fee'] for t in r['closed_lots'])==pytest.approx(r['fees'])
    assert all(t['funding_debit']==0 for t in r['closed_lots'])


def test_signal_targets_are_unchanged_by_the_execution_contract():
    from gold_observatory.defensive_swing import targets
    c={m:{'volatility':.20,'participation':1.} for m in fs.MARKETS}
    expected=targets('defensive',{o:c[m] for o,m in zip(fs.ORIGINAL_MARKETS,fs.MARKETS)})
    assert fs.weights('defensive',c)=={m:expected[o] for o,m in zip(fs.ORIGINAL_MARKETS,fs.MARKETS)}


def test_minimum_notional_and_no_yield_on_idle_cash():
    data,p=inputs();a=fs.CashAccount(p,fs.SCENARIOS['base']);m=fs.MARKETS[0]
    a.order(m,.001,100.,0,'too_small');assert not a.orders and a.cash==10000
    r=fs.simulate(data,p,'cash_control',fs.SCENARIOS['base'],300*fs.DAY,850*fs.DAY)
    assert r['final_equity']==10000 and not r['orders']


def test_spot_features_do_not_use_future_closes():
    data,p=inputs();r=fs.simulate(data,p,'defensive',fs.SCENARIOS['base'],300*fs.DAY,700*fs.DAY)
    changed=deepcopy(data)
    for bars in changed.values():
        for row in bars[650:]:
            for k in ('open','high','low','close'):row[k]*=2
    altered=fs.simulate(changed,p,'defensive',fs.SCENARIOS['base'],300*fs.DAY,700*fs.DAY)
    assert [d for d in r['decisions'] if d['decision_us']<=650*fs.DAY]==[d for d in altered['decisions'] if d['decision_us']<=650*fs.DAY]
