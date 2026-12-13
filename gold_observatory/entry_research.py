"""Predeclared, chronological filter study on frozen final-revision candles.

This study reuses the actual entry rules and conservative OHLC replay. It is
not forward quote evidence, an exact historical order book, or automatic model
promotion. Filters are evaluated on frozen baseline entries, not retrained paths.
"""
from bisect import bisect_right
from collections import defaultdict
from types import SimpleNamespace

from .models import FRAMES,digest
from .replay import simulate_replay
from .performance import metrics

VERSION='entry-context-study-v1'
FILTERS=('baseline','higher_frame_alignment','moderate_range','strong_body','aligned_moderate','measured_peer_alignment')
HIGHER={'1m':'5m','5m':'15m','15m':'1h','1h':'4h','4h':'1d','1d':None}


def higher_direction(bars,cutoff):
    ends=[b['end_us'] for b in bars];index=bisect_right(ends,cutoff)
    rows=bars[max(0,index-4):index]
    if len(rows)<4 or any(a['end_us']!=b['start_us'] for a,b in zip(rows,rows[1:])):return None
    if cutoff-rows[-1]['end_us']>rows[-1]['end_us']-rows[-1]['start_us']:return None
    change=rows[-1]['close']-rows[0]['close']
    return 1 if change>0 else -1 if change<0 else 0


def peer_alignment(own,peer,trade):
    import math
    cutoff=trade['signal_us'];duration=3600_000_000
    def returns(bars):
        end=bisect_right([b['end_us'] for b in bars],cutoff);rows=bars[max(0,end-61):end]
        return {b['end_us']:math.log(b['close']/a['close']) for a,b in zip(rows,rows[1:]) if a['end_us']==b['start_us']}
    a,b=returns(own),returns(peer);times=sorted(a.keys()&b.keys())
    if len(times)<30 or cutoff-times[-1]>duration:return None
    x=[a[t] for t in times];y=[b[t] for t in times];xm=sum(x)/len(x);ym=sum(y)/len(y)
    den=math.sqrt(sum((v-xm)**2 for v in x)*sum((v-ym)**2 for v in y))
    if den<=0:return None
    rho=sum((v-xm)*(w-ym) for v,w in zip(x,y))/den
    if abs(rho)<.3 or abs(y[-1])<1e-12:return None
    return (rho*y[-1]>0)==(trade['side']=='long')


def flags(trade,feature,higher_bars,own_hourly=(),peer_hourly=()):
    direction=1 if trade['side']=='long' else -1
    htf=higher_direction(higher_bars,trade['signal_us']) if higher_bars else None
    observation=feature.get('observation',{});ratio=observation.get('range_to_prior_atr');body=observation.get('body_ratio')
    moderate=bool(ratio is not None and .5<=ratio<=2)
    aligned=None if htf is None else htf==direction
    return {'baseline':True,'higher_frame_alignment':aligned,'moderate_range':moderate,
            'strong_body':None if body is None else body>=.6,
            'aligned_moderate':None if aligned is None else aligned and moderate,
            'measured_peer_alignment':peer_alignment(own_hourly,peer_hourly,trade)}


def split_rows(trades,start,end,embargo=0):
    # Outcomes extending across a split are purged, never used to choose a filter.
    return [t for t in trades if start+embargo<=t['entry_us']<end and t.get('exit_us',end)>=t['entry_us'] and t.get('exit_us',end)<end]


def cohort_study(market,frame,bars,higher,costs,tick,spread,slippage,metadata=None,own_hourly=(),peer_hourly=()):
    if len(bars)<100:return {'instrument':market,'timeframe':frame,'status':'insufficient_candles','bars':len(bars)}
    bars=sorted(bars,key=lambda b:b['start_us'])
    settings=SimpleNamespace(instrument=market,timeframe=frame,before=bars[-1]['end_us'],limit=600,
        costs=costs,tick_size=tick,spread=spread,slippage=slippage,minimum_rr=1.5,thesis=None)
    replay=simulate_replay(bars,settings,research_metadata=metadata)
    features={r['end_us']:r['feature'] for r in replay['timeline']}
    trades=[]
    for trade in replay['trades']:
        row=dict(trade);row['filter_flags']=flags(row,features.get(row['signal_us'],{}),higher,own_hourly,peer_hourly)
        trades.append(row)
    b1,b2=bars[int(len(bars)*.6)]['start_us'],bars[int(len(bars)*.8)]['start_us']
    # Prevent carryover trades and an immediate boundary-dependent entry cohort.
    embargo=FRAMES[frame]*1_000_000
    bounds={'selection':(bars[0]['start_us'],b1,0),'validation':(b1,b2,embargo),'holdout':(b2,bars[-1]['end_us']+1,embargo)}
    results={}
    for split,(start,end,gap) in bounds.items():
        sample=split_rows(trades,start,end,gap);results[split]={}
        for name in FILTERS:
            kept=[r for r in sample if r['filter_flags'][name] is True]
            results[split][name]={**metrics(kept),'coverage':len(kept)/len(sample) if sample else None,
                                  'missing_context':sum(r['filter_flags'][name] is None for r in sample)}
    eligible=[f for f in FILTERS[1:] if results['selection'][f]['resolved']>=20]
    winner=max(eligible,key=lambda f:results['selection'][f]['mean_net_r']) if eligible else None
    reasons=[]
    if winner is None:reasons.append('No context filter has 20 resolved selection trades')
    else:
        for split in ('validation','holdout'):
            row=results[split][winner];base=results[split]['baseline']
            if row['resolved']<30:reasons.append(split+': fewer than 30 resolved filtered trades')
            if row['mean_net_r'] is None or row['mean_net_r']<=0 or base['mean_net_r'] is None or row['mean_net_r']<=base['mean_net_r']:
                reasons.append(split+': no positive net expectancy improvement')
        # Selecting from multiple filters remains exploratory even if these
        # checks pass: a new pre-registered independent cohort is still needed.
        reasons.append('Independent forward/replication cohort and fill/cost verification still required')
    summary={**metrics(trades),'baseline_entries':len(trades),'skipped_entries':len(replay['skipped']),
             'unresolved_entries':sum(t.get('net_r') is None for t in trades),
             'gap_count':sum(a['end_us']!=b['start_us'] for a,b in zip(bars,bars[1:]))}
    result={'instrument':market,'timeframe':frame,'status':'experimental','bars':len(bars),'checksum':digest(bars),
        'window':{'start_us':bars[0]['start_us'],'end_us':bars[-1]['end_us'],'selection_end_us':b1,'validation_end_us':b2},
        'scenario':{'costs':costs,'spread':spread,'slippage':slippage,'tick_size':tick},
        'summary':summary,'splits':results,'selected_on_first_60_percent':winner,
        'promotion_allowed':False,'promotion_reasons':reasons,
        'entry_records':[{k:t.get(k) for k in ('id','side','family','timeframe','signal_us','entry_us','exit_us','outcome','net_r','cost_r','filter_flags')} for t in trades]}
    # Cost sensitivity reuses the frozen baseline entries; it does not pretend
    # that a more expensive scenario would admit exactly the same positions.
    stress=[]
    for t in trades:
        if t.get('net_r') is None:continue
        gross=(t['exit']-t['entry'])*(1 if t['side']=='long' else -1)
        stress.append((gross-2*costs-2*slippage)/(t['risk']+2*costs))
    result['double_cost_stress']={'resolved':len(stress),'mean_net_r':sum(stress)/len(stress) if stress else None,
                                  'basis':'Same frozen trades, doubled additional costs and extra per-fill slippage; sensitivity only'}
    return result


def study(datasets,scenarios,metadata=None):
    results=[]
    for market in sorted(datasets):
        for frame in FRAMES:
            bars=datasets[market].get(frame,[]);higher=datasets[market].get(HIGHER[frame],[]) if HIGHER[frame] else []
            scenario=scenarios[market]
            peer='delta:BTCUSD' if market!='delta:BTCUSD' else 'delta:PAXGUSD'
            results.append(cohort_study(market,frame,bars,higher,**scenario,
                           own_hourly=datasets[market].get('1h',[]),peer_hourly=datasets.get(peer,{}).get('1h',[]),
                           metadata={market:metadata[market]} if metadata and market in metadata else None))
    report={'version':VERSION,'filters':list(FILTERS),'cohorts':results,'promotion_allowed':False,
        'basis':'Frozen final stored OHLC revisions; existing setup rules, modeled next-open fills, explicit costs/spread/slippage. Both-exit candles and gaps remain unknown. 60/20/20 time split, crossing outcomes purged, one-bar boundary embargo. Closed higher-frame observations only. Filters subset baseline entries; this is not a re-optimized alternative trading path. Historical news/depth/correlation features are excluded when as-of input records are unavailable.'}
    report['checksum']=digest(report)
    return report
