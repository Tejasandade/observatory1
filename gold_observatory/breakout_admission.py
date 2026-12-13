"""Separate causal breakout-admission research; no live engine override.

The measured-move objective and origin-candle structural stop are fixed before
entry. Unlike the held-retest producer this experiment admits after the break,
with a full additional bar of delay and explicit cost/spread feasibility.
"""
from collections import deque
from datetime import datetime, timezone
import math
import random

VERSION='closed-break-admission-v1'
FRAMES={'5m':300_000_000,'15m':900_000_000,'1h':3600_000_000}
HOLD={'5m':12,'15m':16,'1h':12}
SCENARIOS={'base':{'lag_bars':1,'cost_multiplier':1.,'worst_bar_stop':False},
           'stress':{'lag_bars':2,'cost_multiplier':2.,'worst_bar_stop':True}}
SETTINGS={'prior_bars':20,'atr_bars':14,'maximum_origin_range_atr':3.,
          'stop_buffer_atr':.1,'maximum_cost_share_of_total_risk':.25,
          'maximum_spread_share_of_price_risk':.1,'annual_adverse_carry':.1095,
          'bootstrap_draws':5000,'bootstrap_day_block':7,'lower_tail':.025,'seed':20261102}


def grid(v,t,up):return (math.ceil(v/t-1e-9) if up else math.floor(v/t+1e-9))*t


def proposals(bars,frame,tick):
    prior=deque(maxlen=20);previous=None
    for i,c in enumerate(bars):
        if c['end_us']-c['start_us']!=FRAMES[frame]:raise ValueError('Incorrect native bar duration')
        if previous and c['start_us']!=previous['end_us']:prior.clear()
        if len(prior)==20:
            p=list(prior);ranges=[max(b['high']-b['low'],abs(b['high']-a['close']),abs(b['low']-a['close'])) for a,b in zip(p[:-1],p[1:])]
            atr=sum(ranges[-14:])/14;hi=max(x['high'] for x in p);lo=min(x['low'] for x in p)
            side=1 if c['close']>hi else -1 if c['close']<lo else 0
            if side and atr>0 and hi>lo and (c['high']-c['low'])/atr<=3:
                stop=grid(c['low']-.1*atr,tick,True) if side==1 else grid(c['high']+.1*atr,tick,False)
                target=grid(hi+(hi-lo),tick,True) if side==1 else grid(lo-(hi-lo),tick,False)
                yield {'index':i,'frame':frame,'origin_us':c['end_us'],'side':side,'atr':atr,
                       'stop':stop,'target':target,'boundary':hi if side==1 else lo}
        prior.append(c);previous=c


def path(bars,proposal,product,scenario,start,end):
    i=proposal['index'];frame=proposal['frame'];duration=FRAMES[frame];side=proposal['side'];long=side==1
    entry_i=i+1+scenario['lag_bars'];last_i=entry_i+HOLD[frame]-1
    if last_i>=len(bars) or bars[last_i]['end_us']>end:return {'status':'outside_fixed_window'}
    first=bars[entry_i]
    if not start<=first['start_us']<end:return {'status':'outside_fixed_window'}
    stop,target=proposal['stop'],proposal['target'];tick=product['tick'];half=product['spread']/2
    # The source candle and deliberately delayed interval must not already
    # consume the frozen objective or invalidate the structure.
    for j in range(i,entry_i):
        b=bars[j]
        if j>i and b['start_us']!=bars[j-1]['end_us']:return {'status':'missing_before_entry'}
        if (b['high']-half>=target if long else b['low']+half<=target):return {'status':'objective_before_entry'}
        if j>i and (b['low']-half<=stop if long else b['high']+half>=stop):return {'status':'invalidated_before_entry'}
    entry=grid(first['open']+side*(half+tick),tick,long)
    risk=side*(entry-stop);reward=side*(target-entry)
    if risk<3*tick or reward<=0:return {'status':'invalid_geometry'}
    cost_floor=product['declared_cost'];mul=scenario['cost_multiplier'];rate=product['taker_rate']*1.18
    declared=max(cost_floor,rate*(entry+max(stop,target)))*mul
    if declared/(risk+declared)>.25 or 2*half>.1*risk:return {'status':'cost_or_spread_blocked'}
    if reward<=declared:return {'status':'reward_consumed_by_cost'}
    status='time_exit';exit_price=None;exit_us=None;ambiguous=False;max_price=entry
    for j in range(entry_i,last_i+1):
        c=bars[j]
        if j>entry_i and c['start_us']!=bars[j-1]['end_us']:
            return {'status':'unknown_path','entry_us':first['start_us'],'exit_us':bars[last_i]['end_us']}
        max_price=max(max_price,c['high'])
        hit_stop=c['low']-half<=stop if long else c['high']+half>=stop
        hit_target=c['high']-half>=target if long else c['low']+half<=target
        if hit_stop:
            status='stop';ambiguous=hit_target
            if scenario['worst_bar_stop']:exit_price=c['low']-half-tick if long else c['high']+half+tick
            else:exit_price=min(stop,c['open']-half)-tick if long else max(stop,c['open']+half)+tick
        elif hit_target:status='target';exit_price=target-side*tick
        elif j==last_i:exit_price=c['close']-side*(half+tick)
        if exit_price is not None:
            exit_price=grid(exit_price,tick,not long);exit_us=c['end_us'];break
    cost=max(cost_floor,rate*(entry+exit_price))*mul
    carry=max_price*SETTINGS['annual_adverse_carry']*(exit_us-first['start_us'])/(365*86400_000_000)
    net=side*(exit_price-entry)-cost-carry
    return {'status':status,'entry_us':first['start_us'],'exit_us':exit_us,'origin_us':proposal['origin_us'],
            'frame':frame,'side':side,'entry':entry,'stop':stop,'target':target,'exit':exit_price,
            'additional_cost':cost,'carry':carry,'risk':risk,'net_r':net/(risk+declared),
            'dual_barrier_stop_first':ambiguous,'entry_lag_bars':scenario['lag_bars']}


def portfolio(candidates):
    """Chronological single position per asset, longer-frame tie precedence.

    Exit-bar end is conservatively used for availability. A future result never
    admits another seed before its simulated resolution time.
    """
    rows=[];busy={};skipped=0
    for r in sorted(candidates,key=lambda x:(x['entry_us'],-FRAMES[x['frame']],x['market'])):
        if r['entry_us']<busy.get(r['market'],0):skipped+=1;continue
        busy[r['market']]=r['exit_us'];rows.append(r)
    return rows,skipped


def lower_day_mean(values):
    if len(values)<14:return None
    rng=random.Random(SETTINGS['seed']);n=len(values);draws=[]
    for _ in range(SETTINGS['bootstrap_draws']):
        sample=[]
        while len(sample)<n:
            k=rng.randrange(n);sample.extend(values[(k+j)%n] for j in range(7))
        draws.append(sum(sample[:n])/n)
    draws.sort();return draws[int(SETTINGS['lower_tail']*len(draws))]


def score(rows,start,end):
    resolved=[r for r in rows if r['status']!='unknown_path'];byday={};markets={};frames={}
    for r in rows:
        day=r['entry_us']//86400_000_000;byday[day]=byday.get(day,0.)+(r.get('net_r') if r.get('net_r') is not None else -1.)
        if r['status']!='unknown_path':
            for key,out in [(r['market'],markets),(r['frame'],frames)]:
                x=out.setdefault(key,{'trades':0,'sum_net_r':0.});x['trades']+=1;x['sum_net_r']+=r['net_r']
    daily=[byday.get(d,0.) for d in range(start//86400_000_000,end//86400_000_000)]
    gains=sum(max(0.,r['net_r']) for r in resolved);losses=-sum(min(0.,r['net_r']) for r in resolved)
    return {'admissions':len(rows),'resolved':len(resolved),'unknown_paths':len(rows)-len(resolved),
            'sum_net_r':sum(r['net_r'] for r in resolved),'mean_net_r':sum(r['net_r'] for r in resolved)/len(resolved) if resolved else None,
            'winning_trades':sum(r['net_r']>0 for r in resolved),'profit_factor':gains/losses if losses else None,
            'entry_days':len(byday),'calendar_days':len(daily),'daily_sum_net_r_lower_97_5':lower_day_mean(daily),
            'dual_barrier_stop_first':sum(r.get('dual_barrier_stop_first',False) for r in resolved),'by_market':markets,'by_frame':frames,
            'unknown_diagnostic':'Unknown paths receive -1R only in the resampling diagnostic, not a guaranteed gap-loss bound. Any unknown blocks qualification.',
            'portfolio_return_claimed':False}
