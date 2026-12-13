from copy import deepcopy

from gold_observatory import breakout_admission_v2 as b


def candles(n=80):
    return [{'start_us':i*b.FRAMES['5m'],'end_us':(i+1)*b.FRAMES['5m'],
             'open':100.,'high':101.,'low':99.,'close':100.,'volume':10} for i in range(n)]


def test_seeds_are_prefix_causal_and_targets_never_expand_from_grid_rounding():
    rows=candles();rows[20].update(open=100.2,high=102.03,low=100.,close=101.53)
    original=list(b.proposals(rows,'5m',.1));altered=deepcopy(rows)
    for r in altered[40:]:
        for k in ('open','high','low','close'):r[k]+=30
    assert [p for p in original if p['index']<40]==[p for p in b.proposals(altered,'5m',.1) if p['index']<40]
    p=original[0]
    assert p['target']<=103. and p['stop']<=100.-.1*p['atr']+1e-8


def test_objective_consumed_before_the_delayed_entry_is_not_a_trade():
    rows=candles();seed={'index':20,'frame':'5m','origin_us':rows[20]['end_us'],'side':1,'stop':97.,'target':104.}
    rows[21]['high']=105.
    product={'tick':.1,'spread':.1,'taker_rate':.0001,'declared_cost':.1}
    assert b.path(rows,seed,product,b.SCENARIOS['base'],0,rows[-1]['end_us'])['status']=='objective_before_entry'


def test_dual_barrier_uses_stop_first_and_spread_tick_and_costs_are_charged():
    rows=candles();seed={'index':20,'frame':'5m','origin_us':rows[20]['end_us'],'side':1,'stop':97.,'target':104.}
    rows[22].update(open=100.,high=105.,low=96.,close=102.)
    product={'tick':.1,'spread':.1,'taker_rate':.0001,'declared_cost':.1}
    result=b.path(rows,seed,product,b.SCENARIOS['base'],0,rows[-1]['end_us'])
    assert result['status']=='stop' and result['dual_barrier_stop_first'] and result['net_r']<0
    assert result['entry']>100. and result['exit']<97. and result['additional_cost']>=.1
    assert result['carry']>0


def test_overlapping_horizons_cannot_make_simultaneous_positions_in_one_asset():
    rows=[{'market':'PAXG','entry_us':100,'exit_us':300,'frame':'5m'},
          {'market':'PAXG','entry_us':100,'exit_us':400,'frame':'15m'},
          {'market':'BTC','entry_us':110,'exit_us':200,'frame':'5m'},
          {'market':'PAXG','entry_us':350,'exit_us':500,'frame':'5m'}]
    taken,skipped=b.portfolio(rows)
    assert skipped==2 and [r['market'] for r in taken]==['PAXG','BTC']
    assert taken[0]['frame']=='15m'
