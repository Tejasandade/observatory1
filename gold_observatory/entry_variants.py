"""Predeclared entry-quality policies; research/shadow only, not learned probabilities."""
from bisect import bisect_right
from collections import Counter

from .entry_research import higher_direction,HIGHER,split_rows
from .models import FRAMES,digest
from .performance import metrics
from .replay import simulate_replay

VERSION='entry-rule-development-v1'
POLICIES=('baseline','structural_quality','higher_frame_cost','sweep_reclaim')
PARAMETERS={'structural_quality':{'body_fraction':.5,'range_atr_min':.5,'range_atr_max':2.5},
            'higher_frame_cost':{'maximum_cost_risk':.25},
            'sweep_reclaim':{'minimum_sweep_atr':.1,'body_fraction':.6,'maximum_cost_risk':.25}}
AUDIT_FIELDS=('id','side','family','timeframe','signal_us','entry_us','exit_us','outcome','net_r','cost_r')


def features_at(bars,cutoff):
    from .features import analyze
    from .models import Event,Candle
    index=bisect_right([b['end_us'] for b in bars],cutoff);rows=bars[max(0,index-21):index]
    if len(rows)<21 or rows[-1]['end_us']!=cutoff:return None
    events=[]
    for bar in rows:
        candle=Candle.model_validate({k:v for k,v in bar.items() if k in Candle.model_fields})
        # Feature arithmetic is market independent and isolated here. The public
        # Event allowlist is deliberately not expanded for ETH research.
        events.append(Event.model_construct(instrument='research:closed',event_us=candle.end_us,received_us=candle.end_us,channel='research',payload=candle))
    return analyze(events)


def decide(policy,side,family,observation,higher,risk,cost):
    """Only closed observations and the assessed/modelled entry geometry enter."""
    allowed=True;reason='Baseline strategy and cost checks remain in force'
    if policy not in POLICIES:raise ValueError('Unknown entry research policy')
    if policy!='baseline':
        atr=observation.get('prior_atr14');body=observation.get('body_ratio');ratio=observation.get('range_to_prior_atr')
        if not atr or body is None or ratio is None:
            allowed=False;reason='Closed decision context unavailable'
        elif policy=='structural_quality':
            allowed=family in ('break_retest','failed_break_reclaim') and body>=.5 and .5<=ratio<=2.5
            reason='Needs a structural break/reclaim, directional body and non-extreme signal range'
        elif policy=='higher_frame_cost':
            allowed=higher is not None and higher==(1 if side=='long' else -1) and risk>0 and cost/risk<=.25
            reason='Needs fresh closed higher-frame alignment and additional cost no more than 25% of price risk'
        elif policy=='sweep_reclaim':
            sweep=observation.get('sweep_depth_atr')
            allowed=family=='failed_break_reclaim' and body>=.6 and sweep is not None and sweep>=.1 and risk>0 and cost/risk<=.25
            reason='Needs a measured range sweep/reclaim with displacement and sufficient movement relative to costs'
    return {'policy':policy,'allowed':bool(allowed),'reason':'Research conditions pass; edge unvalidated' if allowed and policy!='baseline' else reason,
            'version':VERSION,'parameters_hash':digest(PARAMETERS)}


def policy_for(policy,bars,higher,settings):
    features={}
    def admission(trade):
        stamp=trade['signal_us']
        if stamp not in features:
            feature=features_at(bars,stamp)
            observation=dict(feature['observation']) if feature and feature['quality']['ready'] else {}
            features[stamp]=observation
        observation={**features[stamp],'sweep_depth_atr':sweep_depth(trade.get('origin',{}),trade['side'])}
        return decide(policy,trade['side'],trade['family'],observation,higher_direction(higher,stamp) if higher else None,trade['risk'],settings.costs)
    return admission


def sweep_depth(origin,side):
    atr=origin.get('atr')
    if not atr or not all(k in origin for k in ('lower','upper','structure')):return None
    return max(0,((origin['lower']-origin['structure']) if side=='long' else (origin['structure']-origin['upper']))/atr)


def diagnose(replay,bars,settings):
    skips=Counter(r['reason'] for r in replay['skipped']);states=Counter(r['stage'] for r in replay['timeline'])
    outcomes=Counter(t['outcome'] for t in replay['trades']);families={}
    for family in sorted({t['family'] for t in replay['trades']}):families[family]=metrics([t for t in replay['trades'] if t['family']==family])
    costs=[]
    for t in replay['trades']:
        if t['risk']>0:costs.append(settings.costs/t['risk'])
    return {'skip_reasons':dict(skips),'closed_state_counts':dict(states),'outcomes':dict(outcomes),'families':families,
            'mean_additional_cost_to_price_risk':sum(costs)/len(costs) if costs else None,
            'basis':'Skipped modeled fills and per-candle setup states, not missed broker executions or unique setup counts. Costs were not reduced to create entries.'}


def run_cohort(market,frame,bars,higher,scenario,metadata=None):
    from types import SimpleNamespace
    if len(bars)<100:return {'instrument':market,'timeframe':frame,'status':'insufficient_candles','bars':len(bars)}
    settings=SimpleNamespace(instrument=market,timeframe=frame,before=bars[-1]['end_us'],limit=600,minimum_rr=1.5,thesis=None,
                             costs=scenario['costs'],spread=scenario['spread'],slippage=scenario['slippage'],tick_size=scenario['tick'])
    b1,b2=bars[int(.6*len(bars))]['start_us'],bars[int(.8*len(bars))]['start_us']
    splits={'development':(bars[0]['start_us'],b1,0),'validation':(b1,b2,FRAMES[frame]*1_000_000),
            'holdout':(b2,bars[-1]['end_us']+1,FRAMES[frame]*1_000_000)}
    results={};diagnostics=None
    for policy in POLICIES:
        replay=simulate_replay(bars,settings,research_metadata=metadata,
            admission_policy=None if policy=='baseline' else policy_for(policy,bars,higher,settings))
        if policy=='baseline':diagnostics=diagnose(replay,bars,settings)
        rows=replay['trades'];result={'summary':metrics(rows),'entry_attempt_skips':len(replay['skipped']),
                                    'splits':{name:metrics(split_rows(rows,*bounds)) for name,bounds in splits.items()}}
        result['entry_audit_checksum']=digest([{k:r.get(k) for k in AUDIT_FIELDS} for r in rows])
        result['double_cost_sensitivity']=metrics([{**r,'net_r':((r['exit']-r['entry'])*(1 if r['side']=='long' else -1)-2*settings.costs-2*settings.slippage)/(r['risk']+2*settings.costs)}
                                                   for r in rows if r.get('net_r') is not None])
        results[policy]=result
    eligible=[p for p in POLICIES[1:] if results[p]['splits']['development']['resolved']>=20]
    selected=max(eligible,key=lambda p:results[p]['splits']['development']['mean_net_r']) if eligible else None
    reasons=[]
    if selected:
        for name in ('validation','holdout'):
            score=results[selected]['splits'][name];base=results['baseline']['splits'][name]
            if score['resolved']<30:reasons.append(name+': fewer than 30 resolved trades')
            if score['mean_net_r'] is None or score['mean_net_r']<=max(0,base['mean_net_r'] or 0):reasons.append(name+': no positive advantage over baseline')
    else:reasons.append('No variant has 20 resolved development trades')
    reasons.append('No independent forward replication/fill verification; research only')
    return {'instrument':market,'timeframe':frame,'status':'experimental','bars':len(bars),'input_checksum':digest(bars),'diagnostics':diagnostics,
            'scenario':dict(scenario),'window':{'start_us':bars[0]['start_us'],'end_us':bars[-1]['end_us']},
            'policies':results,'selected_on_development_only':selected,'promotion_allowed':False,'promotion_reasons':reasons,
            'split_boundaries':{'development_end_us':b1,'validation_end_us':b2}}


def shadow_checks(engine,item,risk,cost,now):
    """Record prospective decisions on baseline entries, never send extra trades."""
    instrument,frame,side,family=(item[k] for k in ('instrument','timeframe','side','family'))
    cutoff=item['confirmed_us']
    feature=next((f for f in reversed(engine.features.get((instrument,frame),[]))
                  if f['id']==item['confirmation_feature_id'] and f['available_us']<=cutoff and f['event_us']<=cutoff),None)
    observation=dict(feature['observation']) if feature and feature['quality']['ready'] else {}
    observation['sweep_depth_atr']=sweep_depth(item,side)
    higher_frame=HIGHER.get(frame);higher_rows=engine.series.get((instrument,higher_frame),[]) if higher_frame else []
    bars=[e.payload.model_dump() for e in higher_rows if e.received_us<=cutoff and e.payload.end_us<=cutoff and e.event_us<=cutoff]
    direction=higher_direction(bars,cutoff) if bars else None
    return {'version':VERSION,'recorded_us':now,'source':'baseline admission subset; not an independent variant portfolio',
            'policies':[decide(p,side,family,observation,direction,risk,cost) for p in POLICIES[1:]],'execution_eligible':False}
