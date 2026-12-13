"""One predeclared earlier-confirmation experiment. No live rule changes."""
from types import SimpleNamespace

from .entry_variants import AUDIT_FIELDS
from .entry_research import split_rows
from .market_sessions import snapshot
from .models import FRAMES,digest
from .performance import metrics
from .replay import simulate_replay

VERSION='entry-timing-structure-close-v1'
DEFINITION={'families':['failed_break_reclaim','break_retest'],'decision':'Qualifying reclaim or held directional retest close',
            'entry':'Next bar open only','chase_width_atr':.35,'stop_target':'Original frozen geometry',
            'directional_pullback':'Original later-close confirmation unchanged','minimum_risk_ticks':3,
            'costs':'Unchanged frozen fee/spread/slippage scenario','promotion_allowed':False}


def run(market,frame,bars,scenario,metadata=None):
    if len(bars)<100:return {'instrument':market,'timeframe':frame,'status':'insufficient_candles'}
    settings=SimpleNamespace(instrument=market,timeframe=frame,before=bars[-1]['end_us'],limit=600,minimum_rr=1.5,thesis=None,
                             costs=scenario['costs'],spread=scenario['spread'],slippage=scenario['slippage'],tick_size=scenario['tick'])
    b1,b2=bars[int(.6*len(bars))]['start_us'],bars[int(.8*len(bars))]['start_us'];embargo=FRAMES[frame]*1_000_000
    bounds={'development':(bars[0]['start_us'],b1,0),'validation':(b1,b2,embargo),'holdout':(b2,bars[-1]['end_us']+1,embargo)}
    variants={}
    for mode in ('followthrough','structure_close'):
        replay=simulate_replay(bars,settings,research_metadata=metadata,confirmation_mode=mode);trades=replay['trades']
        from collections import Counter
        buckets={}
        for t in trades:
            bucket='+'.join(snapshot(t['entry_us'])['active']) or 'outside_weekday_windows'
            buckets.setdefault(bucket,[]).append(t)
        variants[mode]={'summary':metrics(trades),'splits':{k:metrics(split_rows(trades,*v)) for k,v in bounds.items()},
            'skip_reasons':dict(Counter(r['reason'] for r in replay['skipped'])),
            'entry_audit_checksum':digest([{k:t.get(k) for k in AUDIT_FIELDS} for t in trades]),
            'sessions':{k:metrics(v) for k,v in buckets.items()},
            'family_metrics':{family:metrics([r for r in trades if r['family']==family]) for family in sorted({r['family'] for r in trades})}}
    reasons=[]
    for split in ('development','validation','holdout'):
        value=variants['structure_close']['splits'][split];base=variants['followthrough']['splits'][split]
        if value['resolved']<(20 if split=='development' else 30):reasons.append(split+': insufficient resolved sample')
        if value['mean_net_r'] is None or value['mean_net_r']<=max(0,base['mean_net_r'] or 0):reasons.append(split+': no positive net advantage over original timing')
    reasons.append('Previously inspected market periods reused; independent validation and quote/fill replication still required')
    return {'instrument':market,'timeframe':frame,'bars':len(bars),'scenario':dict(scenario),'variants':variants,
            'promotion_allowed':False,'promotion_reasons':reasons,'input_checksum':digest(bars),
            'session_basis':'Disjoint active-window combinations at entry; overlaps are not counted twice. Descriptive slices, not chosen filters.'}
