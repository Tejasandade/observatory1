"""Isolated final-revision OHLC research. Never writes to the live journal.

The real entry engines see only each completed candle in chronological order.
Entries are tested at the NEXT bar open under explicit spread/slippage assumptions.
OHLC cannot establish order when both exits touch; ambiguous outcomes stay unknown.
"""
import copy
from collections import Counter
from typing import Literal
from pydantic import Field,model_validator
from .models import StrictModel,Candle,Event,FRAMES,INSTRUMENTS,digest
from .features import MarketEngine
from .autonomous import AutonomousEngine,HOLD_BARS,VERSION,PARAMETERS,grid
from .entry_assistant import EntryAssistant,ThesisInput,geometry as thesis_geometry
from .storage import Store
from .performance import metrics,grouped


class ReplayInput(StrictModel):
    instrument:str
    timeframe:Literal['1m','5m','15m','1h','4h','1d']='5m'
    before:int=Field(gt=0)
    limit:int=Field(default=600,ge=30,le=600)
    costs:float=Field(default=0,ge=0,le=100000)
    spread:float=Field(default=0,ge=0,le=100000)
    slippage:float=Field(default=0,ge=0,le=100000)
    tick_size:float=Field(gt=0,le=100000)
    minimum_rr:float=Field(default=1.5,ge=.5,le=10)
    thesis:ThesisInput|None=None

    @model_validator(mode='after')
    def valid_market(self):
        if self.instrument not in INSTRUMENTS:raise ValueError('Unsupported market')
        if self.thesis and (self.thesis.instrument,self.thesis.timeframe)!=(self.instrument,self.timeframe):
            raise ValueError('Replay thesis must use the selected market and timeframe')
        return self


def fill_candidate(candidate,bar,settings):
    long=candidate['side']=='long';direction=1 if long else -1;p=candidate['plan']
    # Broker OHLC is Bid; venue trade OHLC is assumed midpoint for the declared scenario.
    base=bar['open']+(settings.spread if long else 0) if bar.get('price_basis')=='broker_bid' else bar['open']+direction*settings.spread/2
    entry=base+direction*settings.slippage
    risk=direction*(entry-p['stop']);reward=direction*(p['target']-entry)
    if entry<=0 or risk<=0 or reward<=0:return None,'Stop or target is behind the next-open entry.'
    if p.get('entry_low') is not None and not p['entry_low']<=entry<=p['entry_high']:return None,'Next open is outside the frozen entry band.'
    if settings.spread>.1*risk:return None,'Assumed spread exceeds 10% of price risk.'
    if (reward-settings.costs)/(risk+settings.costs)<settings.minimum_rr:return None,'Net reward/risk fails the configured minimum.'
    return {**copy.deepcopy(candidate),'entry':entry,'entry_us':bar['start_us'],'risk':risk,'outcome':'open','net_r':None,
            'held':0,'ambiguous':False,'costs':settings.costs,'last_end_us':bar['start_us']},None


def advance_trade(trade,bar,settings,manual_exit=False):
    if trade['outcome']!='open':return trade
    if bar['start_us']!=trade['last_end_us']:
        trade.update(outcome='unknown_gap',net_r=None,exit_us=bar['start_us']);return trade
    long=trade['side']=='long';direction=1 if long else -1
    offset=(0 if long else settings.spread) if bar.get('price_basis')=='broker_bid' else -direction*settings.spread/2
    low,high,opening,closing=[bar[k]+offset for k in ('low','high','open','close')]
    stop,target=trade['plan']['stop'],trade['plan']['target']
    hit_stop=low<=stop if long else high>=stop;hit_target=high>=target if long else low<=target
    trade['held']+=1;trade['last_end_us']=bar['end_us']
    # Opening gap has known precedence over later intrabar extrema.
    if (opening<=stop if long else opening>=stop):outcome,price='stop',opening
    elif (opening>=target if long else opening<=target):outcome,price='target',target
    elif hit_stop and hit_target:
        trade.update(outcome='ambiguous',ambiguous=True,net_r=None,exit_us=bar['end_us']);return trade
    elif hit_stop:outcome,price='stop',stop
    elif hit_target:outcome,price='target',target
    elif manual_exit or trade['held']>=HOLD_BARS[trade['timeframe']]:outcome,price='time_exit',closing
    else:return trade
    price-=direction*settings.slippage
    gross=direction*(price-trade['entry']);denominator=trade['risk']+settings.costs
    trade.update(outcome=outcome,exit=price,exit_us=bar['end_us'],gross_r=gross/trade['risk'],
        net_r=(gross-settings.costs)/denominator,cost_r=settings.costs/denominator)
    return trade


class _ResearchScratchStore(Store):
    """Write-only evidence is unnecessary for offline aggregate research.

    The independent engine keeps its current state in memory. No live journal
    can use this private in-memory store; detailed UI replays use Store as before.
    """
    def __init__(self):
        super().__init__(':memory:')

    def save_decision_evidence(self, row):
        pass

    def save_autonomous(self, row):
        pass


def simulate_replay(bars,settings,*,research_metadata=None,admission_policy=None,confirmation_mode='followthrough',retain_details=True):
    if confirmation_mode not in ('followthrough','structure_close'):raise ValueError('Unknown research confirmation mode')
    if confirmation_mode!='followthrough' and settings.thesis:raise ValueError('Research confirmation applies only to independent setups')
    if not retain_details and settings.thesis:raise ValueError('Compact research supports independent setups only')
    stamp=[bars[0]['start_us'] if bars else settings.before]
    store=Store(':memory:') if retain_details else _ResearchScratchStore();engine=MarketEngine()
    auto=AutonomousEngine(store,clock=lambda:stamp[0],research_markets=(settings.instrument,) if research_metadata else None,metadata=research_metadata)
    entry=EntryAssistant(store,clock=lambda:stamp[0])
    trades=[];timeline=[];active=None;pending=None;skipped=[];events=[];stages=Counter()
    if settings.thesis:
        t=settings.thesis.model_dump();t.update(cost_allowance=settings.costs,minimum_rr=settings.minimum_rr,watch_hours=720,drawing_id=None)
        thesis=entry.put(t)
        # A research watch spans this chosen window. It is not the expiry of the
        # currently armed live thesis; each replay uses its own starting clock.
        thesis['expires_us']=max(thesis['expires_us'],settings.before+1)
    try:
        for i,bar in enumerate(bars):
            if pending and active is None:
                if i and bars[i-1]['end_us']!=bar['start_us']:
                    skipped.append({'time_us':bar['start_us'],'reason':'Missing interval before next-open entry.'})
                else:
                    active,reason=fill_candidate(pending,bar,settings)
                    if active and confirmation_mode!='followthrough' and active['risk']<3*settings.tick_size:
                        active=None;reason='Research entry has fewer than three ticks of structural risk.'
                    if reason:skipped.append({'time_us':bar['start_us'],'family':pending.get('family'),'reason':reason})
                    if active and admission_policy:
                        # The policy receives only a modeled fill and the frozen
                        # prior-close signal. No current-bar H/L/C is exposed.
                        verdict=admission_policy(active)
                        if not verdict['allowed']:
                            skipped.append({'time_us':bar['start_us'],'family':pending.get('family'),
                                            'reason':verdict['reason'],'research_policy':verdict['policy']})
                            active=None;auto.items.clear()
                    if active:trades.append(active)
                pending=None
            if active:
                advance_trade(active,bar,settings)
                if active['outcome']!='open':
                    active=None
                    # New setups only after the last trade outcome; never overlap.
                    auto.items.clear()
                    if settings.thesis:entry._reset(thesis,'Replay watch re-armed after the last simulated trade.')
            stamp[0]=bar['end_us']
            c=Candle.model_validate({k:v for k,v in bar.items() if k in Candle.model_fields})
            values=dict(instrument=settings.instrument,event_us=c.end_us,received_us=c.end_us,channel='replay',payload=c)
            # Extra instruments exist only in this isolated, explicitly supplied
            # research registry. The public Event/ReplayInput allowlists remain
            # unchanged; every candle has already passed Candle validation.
            e=Event.model_construct(**values) if research_metadata and settings.instrument not in INSTRUMENTS else Event(**values)
            if retain_details:events.append(e)
            fs=engine.apply(e);f=fs[-1] if fs else engine.features[(settings.instrument,settings.timeframe)][-1]
            if settings.thesis:
                entry.on_candle(e,f);s=entry.states[thesis['id']];stage=s['stage'];reason=s['reason']
                if s.get('confirmation') and active is None:
                    confirm=s['confirmation'];p=thesis_geometry(thesis,c.close)
                    long=thesis['side']=='long';far=confirm['reference_entry']+(1 if long else -1)*.5*confirm['atr']
                    pending={'id':digest([i,settings.instrument,'thesis']),'side':thesis['side'],'family':'client_thesis',
                        'timeframe':settings.timeframe,'horizon':thesis['horizon'],
                        'plan':{**p,'entry_low':thesis['upper'] if long else far,'entry_high':far if long else thesis['lower']},'signal_us':c.end_us}
                    entry._reset(thesis,'Replay watch re-armed after the next-open entry attempt.')
            else:
                if active is None:auto.on_candle(e,f,engine,{'tick_size':settings.tick_size,'available_us':bars[0]['start_us']},{'basis':'reconstructed closed-bar clock'})
                item=next((x for x in reversed(list(auto.items.values())) if x['timeframe']==settings.timeframe),None)
                if item and confirmation_mode=='structure_close' and not item.get('confirmed_us') and item['stage'] not in ('expired','invalidated','suspended'):
                    reclaim=item['family']=='failed_break_reclaim' and item['origin_end_us']==c.end_us
                    retest=item['family']=='break_retest' and item.get('retest_event_id')==e.identity()
                    if reclaim or retest:
                        # Isolated experiment: confirm on the qualifying reclaim
                        # or held-retest CLOSE, instead of a later extreme break.
                        # Stop/target and chase WIDTH stay frozen. The entry band
                        # is anchored earlier at this close, not widened.
                        long=item['side']=='long';trigger=grid(c.close,item['tick_size'],long)
                        far=trigger+(1 if long else -1)*PARAMETERS['max_chase_atr']*item['atr']
                        item['plan']={**item['plan'],'trigger':trigger,'entry_low':grid(min(trigger,far),item['tick_size'],True),'entry_high':grid(max(trigger,far),item['tick_size'],False)}
                        item.update(confirmed_us=stamp[0],stage='candidate',reason='Research structure-close confirmation; next-open cost/risk gates still required.')
                stage=item['stage'] if item else 'warming_up' if not f['quality']['ready'] else 'watching'
                reason=item['reason'] if item else 'No eligible frozen-rule setup at this close.'
                if item and item.get('confirmed_us')==stamp[0] and active is None:
                    pending={k:copy.deepcopy(item[k]) for k in ('id','side','family','timeframe','horizon','plan')};pending['signal_us']=c.end_us
                    # Original sweep geometry predates confirmation. Preserve it
                    # for isolated admission studies, rather than measuring a
                    # different sweep from the later confirmation candle.
                    pending['origin']={k:item[k] for k in ('origin_end_us','atr','upper','lower','structure')}
            stages[stage]+=1
            if retain_details:
                timeline.append({'end_us':c.end_us,'stage':stage,'reason':reason,'context':f['interpretation']['state'],
                    'prior_bars':f['quality']['contiguous_prior_bars'],'active_trade_id':active['id'] if active else None,
                    'plan':copy.deepcopy(pending['plan']) if pending else None,
                    'feature':copy.deepcopy(f)})
        patterns=None
        if retain_details:
            from .chart_patterns import current_chart
            # Presentation filters confirmation times from the revealed prefix.
            patterns=current_chart(events,settings.instrument,settings.timeframe,zone_limit=settings.limit)
        result={'version':VERSION,'timeline':timeline,'chart_patterns':patterns,'trades':trades,'skipped':skipped,'summary':metrics(trades),'groups':grouped(trades)}
        if not retain_details:
            result['diagnostics']={'closed_state_counts':dict(stages),'bars':len(bars),
                'skip_reasons':dict(Counter(r['reason'] for r in skipped)),
                'detail_retention':'Aggregate independent research; chart/evidence histories omitted. Entry and exit arithmetic unchanged.'}
        return result
    finally:store.close()


def load_replay(databases,cache,settings):
    from .chart_history import history_page
    page=history_page(databases,settings.instrument,settings.timeframe,before=settings.before,limit=settings.limit,download_cache=cache)
    bars=[c for c in page['candles'] if c['complete'] and c['end_us']<=settings.before]
    result=simulate_replay(bars,settings)
    return {**result,'bars':bars,'instrument':settings.instrument,'timeframe':settings.timeframe,'settings':settings.model_dump(),
        'sources':page['sources'],'checksum':digest(bars),'gaps':sum(a['end_us']!=b['start_us'] for a,b in zip(bars,bars[1:])),
        'basis':'Final stored candle revisions; assumed next-open fills. Costs/spread/slippage are explicit scenarios. No historical quotes, trade-side splits, depth or broker fills are reconstructed. Only completed selected-timeframe bars enter each decision. No other timeframe votes. A client thesis is armed at the window start, watched through this window, and re-armed after an entry attempt or exit; hard invalidation ends that watch. Results are research, not validated performance.'}
