"""Post-window data qualification; no directional news model or broker action."""
import math

VERSION='post-news-data-v1'
MINUTE=60_000_000
RECOVERY_WINDOW=30*MINUTE
BAR_MAX_AGE=90_000_000


def recent_window(events,instrument,after_minutes,now):
    windows=[]
    for event in events:
        if event.get('instruments') and instrument not in event['instruments']:continue
        end=(event.get('end_us') or event['at_us'])+after_minutes*MINUTE
        if end<now<=end+RECOVERY_WINDOW:
            windows.append({'title':event['title'],'source':event.get('source',''),
                            'event_us':event['at_us'],'protected_until_us':end,
                            'recovery_until_us':end+RECOVERY_WINDOW})
    return max(windows,key=lambda w:w['protected_until_us']) if windows else None


def observation(engine,instrument,now):
    """Read the bounded native minute projection. Never fetch/rebuild history."""
    if engine is None:return None
    for event in reversed(engine.series.get((instrument,'1m'),[])):
        c=event.payload
        if (event.instrument==instrument and c.complete and c.timeframe=='1m'
            and c.end_us-c.start_us==MINUTE and c.end_us<=event.received_us<=now
            and event.event_us==c.end_us):
            return {'event_id':event.identity(),'instrument':instrument,'timeframe':'1m',
                    'start_us':c.start_us,'end_us':c.end_us,'received_us':event.received_us,
                    'volume':c.volume,'volume_unit':c.volume_unit,'price_basis':c.price_basis,
                    'range':c.high-c.low,'body_direction':'up' if c.close>c.open else 'down' if c.close<c.open else 'flat',
                    'historical_input':event.historical}
    return None


def assess(window,candidate,now,context):
    reasons=[];g=candidate.get('geometry') or {};p=candidate.get('plan') or {}
    result={'version':VERSION,'required':True,'window':window,'reasons':reasons,
            'role':'Post-event data/spread qualification only; no forecast, profitable edge or release-surprise interpretation.',
            'execution_eligible':False,'valid_until_us':min(now+5_000_000,window['recovery_until_us'])}
    valid=(context and context.get('instrument')==candidate['instrument'] and context.get('timeframe')=='1m'
           and context.get('event_id') and context.get('start_us',0)>=window['protected_until_us']
           and context.get('end_us',0)-context.get('start_us',0)==MINUTE
           and 0<=now-context.get('end_us',0)<=BAR_MAX_AGE
           and context['end_us']<=context.get('received_us',0)<=now)
    if not valid:
        reasons.append('Post-news checks: waiting for a fresh completed 1m candle starting after the restricted window.')
    else:
        result['reaction_candle']=context
        result['valid_until_us']=min(result['valid_until_us'],context['end_us']+BAR_MAX_AGE)
        volume=context.get('volume')
        if type(volume) not in (int,float) or not math.isfinite(volume) or volume<=0:
            reasons.append('Post-news checks: completed candle has no positive provider activity; waiting for observable activity.')
        if any(type(g.get(k)) not in (int,float) or not context['received_us']<g[k]<=now or now-g[k]>5_000_000 for k in ('quote_event_us','quote_received_us')):
            reasons.append('Post-news checks: a fresh assessed quote must follow the completed reaction candle receipt.')
    q=(candidate.get('paper') or {}).get('entry_quote') or candidate.get('last_quote') or {}
    entry,stop,bid,ask=g.get('entry'),p.get('stop'),q.get('bid'),q.get('ask')
    if not all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in (entry,stop,bid,ask)) or ask<bid or entry==stop:
        reasons.append('Post-news checks: valid assessed entry, stop and two-sided quote are required.')
    else:
        from .autonomous import PARAMETERS
        ratio=(ask-bid)/abs(entry-stop);result['spread_to_risk']=ratio
        if ratio>PARAMETERS['max_spread_risk']:
            reasons.append('Post-news checks: assessed spread remains above the entry engine limit.')
    result['status']='waiting' if reasons else 'qualified'
    return result
