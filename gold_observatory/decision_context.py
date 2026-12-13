"""Explain measured conditions; never manufactures probabilities or entry advice."""
from .instruments import INSTRUMENTS


def decision_context(instrument, frame, bars, feature, oi, quote, now):
    meta=INSTRUMENTS[instrument]
    observation=(feature or {}).get('observation',{})
    ready=bool(feature and feature['quality']['ready'])
    current=bool(feature and bars and 0<=now-feature['event_us']<=max(120_000_000,bars[-1].payload.end_us-bars[-1].payload.start_us+120_000_000))
    cards=[]
    efficiency=observation.get('efficiency20')
    if ready and current and efficiency is not None:
        direction=feature['interpretation']['state']
        cards.append({'title':'Price path','value':f"Efficiency {efficiency:.2f}",'text':
            'The last 20-bar path was choppy. A brief push alone does not demonstrate sustained direction.' if direction=='low_directional_efficiency' else
            f"The last 20-bar path was directionally {'up' if direction=='directional_up' else 'down'}. This describes past movement, not the next move."})
    else:cards.append({'title':'Price path','value':'Waiting / stale','text':'Current contiguous closed-bar history is required before interpreting direction.'})
    ratio=observation.get('range_to_prior_atr')
    cards.append({'title':'Movement size','value':f"{ratio:.2f} x prior ATR" if ratio is not None and current else 'Unavailable',
        'text':('The closed bar was large relative to recent movement. Review whether your planned stop and entry chase fit the changed range.' if current and ratio is not None and ratio>=1.5 else
                'Compare your planned stop and entry distance with recent movement; ATR is a scale reference, not a recommended stop.')})
    rv=observation.get('relative_volume20')
    interest=next((r for r in reversed(oi) if feature and r['end_us']==feature['event_us']),None)
    label=meta.get('volume_label','Venue volume')
    participation=f"{label} {rv:.2f} x prior 20-bar mean." if rv is not None and current else f'{label} unavailable.'
    if interest and current:participation+=f" OI change {interest['close']-interest['open']:+.3f} provider units over that same interval."
    cards.append({'title':'Participation','value':f"{rv:.2f} x volume" if rv is not None and current else 'Unavailable',
        'text':participation+' '+meta.get('activity_note','')+' Volume and OI do not identify institutional intent or predict direction.'})
    fresh=quote and -5_000_000<=now-quote['event_us']<=15_000_000 and 0<=now-quote['received_us']<=15_000_000
    spread=quote['ask']-quote['bid'] if fresh else None
    cards.append({'title':'Execution conditions','value':f"Spread ${spread:.2f}" if spread is not None else 'Quote stale / unavailable',
        'text':'Compare spread and costs with the risk distance of your manual plan. These quotes belong to this venue; account cash risk is not configured.' if fresh else
        'An old quote cannot establish current entry cost. Check the feed before relying on displayed prices.'})
    recent=[]
    for e in reversed(bars):
        if recent and e.payload.end_us!=recent[0].payload.start_us:break
        recent.insert(0,e)
        if len(recent)==20:break
    reference={'upper':max(e.payload.high for e in recent),'lower':min(e.payload.low for e in recent),
        'bars':20,'available_us':max(e.received_us for e in recent)} if len(recent)==20 and current else None
    return {'instrument':instrument,'timeframe':frame,'cards':cards,'range_reference':reference,
        'basis':'Latest confirmed closed bars and separately timestamped quote; descriptive, not a trade signal',
        'venue_note':"PAXG is tokenized gold. Its weekend activity does not mean the client's MT5 gold market is open." if meta['asset_class']=='tokenized_gold' else meta['note']}
