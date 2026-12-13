"""Causal, independent entry experiments. No orders or calibrated forecasts.

Frozen setup references, same-source quote paths and immutable decision evidence
are separate from the client-thesis assistant. Auxiliary markets are cited as
context only; they do not vote on a broker trade.
"""
from __future__ import annotations

import copy
import math

from pydantic import Field, model_validator

from .features import analyze
from .instruments import INSTRUMENTS
from .market_analyst import quote_for
from .models import Book, Candle, Event, FRAMES, StrictModel, canonical, digest, now_us

VERSION = 'independent-entry-v1'
PARAMETERS = {'context_bars':20, 'watch_bars':6, 'buffer_atr':.1,
              'retest_tolerance_atr':.15, 'max_chase_atr':.35,
              'max_spread_risk':.1, 'quote_max_age_s':5, 'path_gap_s':15,
              'entry_window_s':120, 'minimum_risk_ticks':3}
MARKETS = ('mt5:GOLD.i#', 'delta:BTCUSD', 'delta:PAXGUSD')
HORIZONS = {'scalp':('1m','5m'), 'intraday':('15m','1h'), 'swing':('4h','1d')}
HOLD_BARS = {'1m':20,'5m':12,'15m':16,'1h':12,'4h':12,'1d':10}
TERMINAL = {'expired','invalidated','cancelled','suspended','stopped','target_reached','time_exit'}


class CostProfile(StrictModel):
    instrument: str
    allowance: float | None = Field(default=None, ge=0, le=100000)
    minimum_rr: float = Field(default=1.5, ge=.5, le=10)
    paper_enabled: bool = False
    label: str = Field(default='Unconfigured additional-cost scenario', min_length=1, max_length=120)

    @model_validator(mode='after')
    def valid_profile(self):
        if self.instrument not in MARKETS:
            raise ValueError('Independent paper experiments support XM demo, Delta BTC and Delta PAXG')
        if self.paper_enabled and self.allowance is None:
            raise ValueError('Set an explicit round-trip allowance before enabling paper capture')
        return self


def grid(price, tick, upward):
    return round((math.ceil(price/tick-1e-9) if upward else math.floor(price/tick+1e-9))*tick, 10)


def product_tick(product):
    # Delta product metadata encodes decimals as JSON strings; broker metadata
    # supplies numbers. Invalid/missing specifications block, never crash capture.
    try:
        value=float((product or {}).get('tick_size'))
        return value if math.isfinite(value) and value>0 else None
    except (ValueError,TypeError):
        return None


def quote_event(event, now):
    if not event or event.historical or event.payload.kind not in ('quote','book'):
        return None
    # Receipt AND market time must be usable. A newly received old quote is old.
    if not 0 <= now-event.event_us <= PARAMETERS['quote_max_age_s']*1e6 or not 0 <= now-event.received_us <= PARAMETERS['quote_max_age_s']*1e6:
        return None
    p=event.payload
    bid,ask=(p.bids[0].price,p.asks[0].price) if isinstance(p,Book) else (p.bid,p.ask)
    return {'bid':bid,'ask':ask,'spread':ask-bid,'event_us':event.event_us,
            'received_us':event.received_us,'input_event_id':event.identity()}


def seed_rule(event, feature, prior):
    """Pure rule proposal on an eligible close. All levels precede outcomes."""
    o,c=feature['observation'],event.payload
    if not feature['quality']['ready'] or not o['prior_atr14'] or o['prior_atr14']<=0:
        return None
    atr,upper,lower=o['prior_atr14'],o['prior_high20'],o['prior_low20']
    if upper<=lower or o['range_to_prior_atr'] is None or o['range_to_prior_atr']>3:
        return None
    patterns=feature['interpretation']['patterns']
    base={'upper':upper,'lower':lower,'atr':atr,'bars_waited':0,
          'origin_end_us':c.end_us,'origin_available_us':feature['available_us'],
          'origin_event_id':event.identity(),'origin_feature_id':feature['id']}
    if 'close_above_prior_range' in patterns or 'close_below_prior_range' in patterns:
        long=c.close>upper
        return {**base,'family':'break_retest','side':'long' if long else 'short',
                'phase':'awaiting_retest','boundary':upper if long else lower,
                'structure':c.low if long else c.high,'trigger':None,
                'objective':upper+(upper-lower) if long else lower-(upper-lower),
                'target_rationale':'One frozen pre-break range width projected beyond its broken edge; experimental measured-move objective.'}
    long='lower_range_rejection' in patterns and c.close>c.open and (o['close_location'] or 0)>=.6
    short='upper_range_rejection' in patterns and c.close<c.open and o['close_location'] is not None and o['close_location']<=.4
    if long != short:
        return {**base,'family':'failed_break_reclaim','side':'long' if long else 'short',
                'phase':'awaiting_followthrough','boundary':lower if long else upper,
                'structure':c.low if long else c.high,'trigger':c.high if long else c.low,
                'objective':upper if long else lower,
                'target_rationale':'Opposite edge of the frozen prior 20-bar range; no guarantee it will be reached.'}
    direction=prior['interpretation']['state'] if prior else None
    long=direction=='directional_up' and c.close<c.open
    short=direction=='directional_down' and c.close>c.open
    if long != short:
        return {**base,'family':'directional_pullback','side':'long' if long else 'short',
                'phase':'awaiting_followthrough','boundary':None,
                'structure':c.low if long else c.high,'trigger':c.high if long else c.low,
                'objective':upper if long else lower,
                'target_rationale':'Frozen prior 20-bar directional extreme after a counter-direction candle; an experimental continuation objective.'}
    return None


def levels(setup, tick):
    long=setup['side']=='long';atr=setup['atr']
    stop=grid(setup['structure']+(-1 if long else 1)*PARAMETERS['buffer_atr']*atr,tick,not long)
    # Target is rounded toward entry, never expanded to manufacture R:R.
    target=grid(setup['objective'],tick,not long)
    trigger=setup.get('trigger')
    if trigger is None:
        return {'stop':stop,'target':target,'trigger':None,'entry_low':None,'entry_high':None}
    trigger=grid(trigger+(tick if long else -tick),tick,long)
    far=trigger+(1 if long else -1)*PARAMETERS['max_chase_atr']*atr
    return {'stop':stop,'target':target,'trigger':trigger,
            'entry_low':grid(min(trigger,far),tick,True),'entry_high':grid(max(trigger,far),tick,False)}


def geometry(setup, quote, profile):
    p=setup['plan'];long=setup['side']=='long'
    entry=quote['ask'] if long else quote['bid']
    risk=entry-p['stop'] if long else p['stop']-entry
    reward=p['target']-entry if long else entry-p['target']
    cost=profile.get('allowance')
    return {'entry':entry,'risk':risk,'reward':reward,
            'gross_rr':reward/risk if risk>0 else None,
            'scenario_net_rr':(reward-cost)/(risk+cost) if cost is not None and risk>0 else None,
            'additional_cost':cost,'quote_event_id':quote['input_event_id'],
            'quote_event_us':quote['event_us'],'quote_received_us':quote['received_us']}


def evidence(engine, instrument, now, product, clock, blocked=None, metadata=None):
    metadata=metadata or INSTRUMENTS
    try:
        canonical(product)
        recorded_product=copy.deepcopy(product)
    except (ValueError,TypeError):
        recorded_product={'status':'invalid_nonfinite_specification','tick_size':None}
        blocked=blocked or 'Product specification is invalid; no setup admission.'
    sources=[]
    markets=MARKETS if instrument=='delta:BTCUSD' else ('mt5:GOLD.i#','tiingo:XAUUSD','delta:PAXGUSD')
    if instrument.startswith('delta:'): markets=(instrument,)
    for market in markets:
        q=quote_for(engine,market,now)
        # Never cite a future receipt, including contextual references.
        if q.get('received_us',0)>now or q.get('event_us',0)>now:
            q={'status':'unavailable','fresh':False}
        fs=engine.features.get((market,'5m'),[])
        f=next((f for f in reversed(fs) if f['available_us']<=now and f['event_us']<=now),None)
        sources.append({'instrument':market,'role':'primary price source' if market==instrument else 'separate context, no trade vote',
                        'quote':q,'feature':f,'volume_label':metadata[market]['volume_label']})
    horizons=[]
    for name,frames in HORIZONS.items():
        for frame in frames:
            fs=engine.features.get((instrument,frame),[])
            f=next((f for f in reversed(fs) if f['available_us']<=now and f['event_us']<=now),None)
            horizons.append({'horizon':name,'timeframe':frame,'feature':f})
    row={'version':VERSION,'parameters':PARAMETERS,'instrument':instrument,'available_us':now,
         'sources':sources,'horizons':horizons,'product':recorded_product,
         'clock':copy.deepcopy(clock),'blocked':blocked,
         'policy':'No cross-market price/volume mixing or untested confirmation votes. Broker time mapping remains estimated.'}
    row['id']=digest(row)
    return row


class AutonomousEngine:
    def __init__(self, store, clock=now_us, *, research_markets=None, metadata=None):
        self.store,self.clock=store,clock
        from .validation_gate import code_hashes
        self.research_code_hashes=code_hashes()
        if research_markets and store.db.execute('PRAGMA database_list').fetchone()[2]:
            raise ValueError('Extra research markets require an isolated in-memory journal')
        self.supported=tuple(research_markets or MARKETS);self.metadata=metadata or INSTRUMENTS
        if any(m not in self.metadata for m in self.supported):raise ValueError('Research market metadata is missing')
        self.items={};self.seen={};self.profiles=store.cost_profiles();self._stats={}
        # There is no observed quote path across a process restart. Never
        # reconstruct paper fills/outcomes from later candles.
        for item in store.autonomous_rows(limit=10000,active_only=True):
            item.pop('cursor',None);self.items[item['id']]=item
            self.change(item,'suspended','Process restart; intervening quote path is unknown.')
        self.items={}

    def profile(self, instrument):
        if instrument in self.supported and instrument not in MARKETS:
            return {'instrument':instrument,'allowance':None,'minimum_rr':1.5,'paper_enabled':False,'label':'Research only; no live admission'}
        return self.profiles.get(instrument,CostProfile(instrument=instrument).model_dump()) if instrument in MARKETS else None

    def configure(self, value):
        value=CostProfile.model_validate(value).model_dump()
        prior=self.profiles.get(value['instrument'],{})
        row={**value,'version':prior.get('version',0)+1,'configured_us':self.clock(),
             'basis':'User-declared round-trip fees/slippage/financing scenario, USD per quoted unit. Spread is already in bid/ask fills; no broker cost verification.'}
        row['id']=digest(row);self.store.save_cost_profile(row);self.profiles[row['instrument']]=row
        return row

    def change(self, item, stage, reason, evidence_id=None):
        item.setdefault('research_code_hashes',self.research_code_hashes)
        item.update(stage=stage,reason=reason,updated_us=self.clock())
        if evidence_id:item['last_evidence_id']=evidence_id
        body=copy.deepcopy(item);body.pop('audit_hash',None);body['audit_hash']=digest(body)
        self.store.save_autonomous(body)
        self._stats.pop(item['instrument'],None)

    def on_candle(self, event, feature, engine, product=None, clock_status=None, blocked=None):
        if event.instrument not in self.supported or not isinstance(event.payload,Candle) or event.payload.timeframe not in HOLD_BARS:
            return
        now=self.clock();c=event.payload;key=(event.instrument,c.timeframe)
        if event.historical or event.ingest_revision or not c.complete or event.event_us<=self.seen.get(key,0):return
        self.seen[key]=event.event_us
        if not 0<=now-event.event_us<=120e6 or not 0<=now-event.received_us<=120e6 or feature['available_us']>now:return
        bars=engine.series.get(key,[]);prior=analyze(bars[:-1][-21:]) if len(bars)>1 else None
        ev=evidence(engine,event.instrument,now,product or {},clock_status or {},blocked,self.metadata)
        ev['decision_feature']=copy.deepcopy(feature);ev['prior_feature']=prior;ev.pop('id');ev['id']=digest(ev)
        self.store.save_decision_evidence(ev)
        item=next((x for x in self.items.values() if x['instrument']==event.instrument and x['timeframe']==c.timeframe and x['stage'] not in TERMINAL),None)
        if item and item.get('paper'):
            return # quote-based exits only, not optimistic bar reconstructions
        if item:
            if blocked or c.start_us!=item['last_end_us'] or not feature['quality']['ready']:
                self.change(item,'suspended',blocked or 'Missing closed interval; setup confirmation path is unknown.',ev['id']);return
            item['last_end_us']=c.end_us;item['bars_waited']+=1
            long=item['side']=='long'
            if (c.close<=item['plan']['stop'] if long else c.close>=item['plan']['stop']):
                self.change(item,'invalidated','A completed candle crossed the frozen structural invalidation.',ev['id']);return
            if item['bars_waited']>PARAMETERS['watch_bars']:
                self.change(item,'expired','Setup confirmation window elapsed.',ev['id']);return
            if item.get('confirmed_us'):
                return
            if item['phase']=='awaiting_retest':
                outside=c.close>item['boundary'] if long else c.close<item['boundary']
                if not outside:
                    self.change(item,'invalidated','Close returned through the frozen break boundary before a held retest.',ev['id']);return
                touch=c.low<=item['boundary']+PARAMETERS['retest_tolerance_atr']*item['atr'] if long else c.high>=item['boundary']-PARAMETERS['retest_tolerance_atr']*item['atr']
                directional=c.close>c.open if long else c.close<c.open
                if touch and directional:
                    item.update(phase='awaiting_followthrough',structure=c.low if long else c.high,
                                trigger=c.high if long else c.low,retest_event_id=event.identity())
                    item['plan']=levels(item,item['tick_size'])
                    self.change(item,'confirmation_pending','Retest closed outside the boundary; a later close must cross the retest extreme.',ev['id'])
                else:self.change(item,'setup_developing','Waiting for a directional closed retest of the frozen break boundary.',ev['id'])
                return
            trigger=item['plan']['trigger']
            crossed=c.close>=trigger if long else c.close<=trigger
            if not crossed:
                self.change(item,'confirmation_pending','Waiting for a later completed candle through the frozen confirmation price.',ev['id']);return
            item.update(confirmed_us=now,confirmation_event_id=event.identity(),confirmation_feature_id=feature['id'],
                        entry_deadline_us=now+min(PARAMETERS['entry_window_s'],frame_seconds(c.timeframe))*1_000_000)
            self.change(item,'candidate','Closed follow-through confirmed; waiting for a fresh post-decision quote and risk checks.',ev['id'])
            return
        if blocked or not feature['quality']['ready']:return
        tick=product_tick(product)
        if tick is None or (product or {}).get('available_us',0)>now:return
        proposal=seed_rule(event,feature,prior)
        if not proposal:return
        item={**proposal,'id':digest([VERSION,event.instrument,c.timeframe,event.identity(),proposal['family']]),
              'version':VERSION,'parameters':dict(PARAMETERS),'instrument':event.instrument,'timeframe':c.timeframe,
              'horizon':next(h for h,fs in HORIZONS.items() if c.timeframe in fs),
              'created_us':now,'last_end_us':c.end_us,'tick_size':tick,'evidence_id':ev['id'],
              'validated':False,'probability':None,'price_basis':c.price_basis,
              'interval_basis':c.interval_basis,'clock_offset_s':c.clock_offset_s,'paper':None}
        item['plan']=levels(item,tick);self.items[item['id']]=item
        self.change(item,'setup_developing' if proposal['phase']=='awaiting_retest' else 'confirmation_pending',
                    'New independent setup. Frozen references; confirmation and risk checks still required.',ev['id'])
        # Terminal history lives in SQLite, never in an unbounded live array.
        self.items={k:v for k,v in self.items.items() if v['stage'] not in TERMINAL or now-v['updated_us']<30e6}

    def on_quote(self, event, engine, product=None, clock_status=None, blocked=None):
        if event.instrument not in self.supported:return
        now=self.clock();q=quote_event(event,now)
        if not q:return
        for item in list(self.items.values()):
            if item['instrument']!=event.instrument or item['stage'] in TERMINAL:continue
            if q['event_us']<=item['created_us'] or q['received_us']<=item['created_us']:continue
            item['last_quote']=q
            if product_tick(product)!=item['tick_size'] or product.get('available_us',0)>now or (item['instrument'].startswith('mt5:') and product.get('clock_offset_s',item['clock_offset_s'])!=item['clock_offset_s']):
                self.change(item,'suspended','Product specification unavailable or changed; re-establish the feed before a new experiment.');continue
            if blocked:
                self.change(item,'suspended',blocked);continue
            paper=item.get('paper');long=item['side']=='long';p=item['plan']
            if paper:
                if q['event_us']<=paper['last_quote_us']:continue
                if q['event_us']-paper['last_quote_us']>PARAMETERS['path_gap_s']*1e6:
                    self.change(item,'suspended','Observed quote gap exceeded 15s; intervening stop/target path is unknown.');continue
                paper['last_quote_us']=q['event_us'];paper['last_quote_id']=q['input_event_id']
                exit_price=q['bid'] if long else q['ask']
                move=(exit_price-paper['entry'])*(1 if long else -1)
                if move>paper['mfe']:paper.update(mfe=move,mfe_quote=q)
                if move<paper['mae']:paper.update(mae=move,mae_quote=q)
                stop=exit_price<=p['stop'] if long else exit_price>=p['stop']
                target=exit_price>=p['target'] if long else exit_price<=p['target']
                stage='stopped' if stop else 'target_reached' if target else 'time_exit' if now>=paper['hold_deadline_us'] else None
                if stage:
                    paper.update(exit=exit_price,exit_us=now,exit_quote=q,
                                 gross_r=move/paper['risk'],net_r=(move-paper['additional_cost'])/(paper['risk']+paper['additional_cost']))
                    self.change(item,stage,'First observed eligible exit quote; scenario cost deducted. This is not a broker fill.')
                continue
            exit_price=q['bid'] if long else q['ask']
            if (exit_price<=p['stop'] if long else exit_price>=p['stop']):
                self.change(item,'invalidated','Fresh same-source quote crossed the structural invalidation before entry.');continue
            if not item.get('confirmed_us'):continue
            if now>item['entry_deadline_us']:
                self.change(item,'expired','Post-confirmation entry window elapsed.');continue
            if q['event_us']<=item['confirmed_us'] or q['received_us']<=item['confirmed_us']:continue
            profile=self.profile(event.instrument);g=geometry(item,q,profile)
            item['geometry']=g
            risk,reward=g['risk'],g['reward']
            if not p['entry_low']<=g['entry']<=p['entry_high']:
                # A price inside the original range may retest later, but a
                # chase beyond the band cancels this particular opportunity.
                chased=g['entry']>p['entry_high'] if long else g['entry']<p['entry_low']
                stage='cancelled' if chased else 'confirmation_pending'
                reason='Price passed the permitted entry band; do not chase.' if chased else 'Quote has not entered the permitted band; watch the frozen conditions.'
            elif p['stop']<=0 or p['target']<=0 or risk<item['tick_size']*PARAMETERS['minimum_risk_ticks'] or reward<=0:
                stage,reason='risk_blocked','Insufficient structural risk distance or objective lies behind entry.'
            elif abs(g['entry']/item['tick_size']-round(g['entry']/item['tick_size']))>1e-6:
                stage,reason='risk_blocked','Entry quote does not match the verified product price grid.'
            elif q['spread']>PARAMETERS['max_spread_risk']*risk:
                stage,reason='risk_blocked','Spread exceeds 10% of structural risk distance.'
            elif profile['allowance'] is None:
                stage,reason='risk_blocked','Additional costs unknown. Configure an explicit cost scenario; no paper entry is admitted.'
            elif g['scenario_net_rr']<profile['minimum_rr']:
                stage,reason='risk_blocked','Scenario net R:R is below the configured minimum.'
            else:stage,reason='candidate','Confirmation and current quote/risk checks pass under the declared cost scenario; edge remains unvalidated.'
            if stage=='candidate' and profile['paper_enabled']:
                item['paper']={'entry':g['entry'],'entry_us':now,'entry_quote':q,'risk':risk,
                    'additional_cost':profile['allowance'],'cost_profile':copy.deepcopy(profile),
                    'last_quote_us':q['event_us'],'last_quote_id':q['input_event_id'],
                    'hold_deadline_us':now+HOLD_BARS[item['timeframe']]*frame_seconds(item['timeframe'])*1_000_000,
                    'mfe':0.,'mae':0.,'basis':'Sampled opposite-side quote exits. Additional costs are a declared scenario, not verified fees or fill slippage.'}
                stage,reason='paper_active','Experimental paper entry on the first qualifying post-confirmation same-source quote.'
            if item['stage']!=stage or item['reason']!=reason:
                ev=evidence(engine,event.instrument,now,product or {},clock_status or {},blocked,self.metadata)
                if stage in ('candidate','paper_active'):
                    from .signal_intelligence import entry_context
                    from .entry_variants import shadow_checks
                    item['context_checks']=entry_context(engine,event.instrument,item['timeframe'],item['side'],now)
                    item['context_checks']['entry_policy_shadow']=shadow_checks(engine,item,risk,profile['allowance'],now)
                    ev['entry_context']=copy.deepcopy(item['context_checks'])
                ev['decision_quote']=q;ev['cost_profile']=copy.deepcopy(profile);ev.pop('id');ev['id']=digest(ev)
                self.store.save_decision_evidence(ev);self.change(item,stage,reason,ev['id'])

    def tick(self, blocked=None, unavailable=False):
        now=self.clock();blocked=blocked or {}
        for item in self.items.values():
            if item['stage'] in TERMINAL:continue
            reason='Live capture/UTC unavailable; quote path is unknown.' if unavailable else blocked.get(item['instrument'])
            if reason:self.change(item,'suspended',reason);continue
            if item.get('paper'):
                if now-item['paper']['last_quote_us']>PARAMETERS['path_gap_s']*1e6:
                    self.change(item,'suspended','No usable quote for 15s; paper path is unknown.')
            elif item.get('confirmed_us') and now>item['entry_deadline_us']:
                self.change(item,'expired','Entry window elapsed without a qualifying quote.')
            elif now-item['created_us']>(PARAMETERS['watch_bars']+1)*frame_seconds(item['timeframe'])*1e6+120e6:
                self.change(item,'expired','Setup watch elapsed without usable confirmation.')
        self.items={k:v for k,v in self.items.items() if v['stage'] not in TERMINAL}

    def snapshot(self, engine, instrument, now, blocked=None, live_getter=None, product=None):
        if instrument not in self.supported:
            return {'version':VERSION,'supported':False,'server_us':now,'items':[],
                    'message':'Independent entry experiments currently run on XM demo gold, Delta BTC and Delta PAXG. This source remains separate market context.'}
        q=quote_for(engine,instrument,now)
        fresh=q.get('fresh') and 0<=q.get('age_s',999)<=5 and 0<=q.get('receipt_age_s',999)<=5
        blocked=blocked or (None if fresh else 'Same-market quote is unavailable or older than 5s.')
        if product is not None and product_tick(product) is None:
            blocked=blocked or 'Verified product tick size is unavailable; setup admission is blocked.'
        frames=[]
        for horizon,tfs in HORIZONS.items():
            for frame in tfs:
                f=(engine.features.get((instrument,frame)) or [None])[-1]
                age=(now-f['event_us'])/1e6 if f else None
                context_current=f and f['available_us']<=now and 0<=age<=frame_seconds(frame)+120
                stage='data_blocked' if blocked else 'waiting' if not f else 'stale_context' if not context_current else 'warming_up' if not f['quality']['ready'] else 'scanning'
                reason=blocked or 'No qualifying setup; rules wait for a new eligible close.'
                if not blocked:
                    if stage=='waiting':reason='No completed candles available for this horizon.'
                    elif stage=='stale_context':reason='Last admitted close is too old for current confirmation.'
                    elif stage=='warming_up':reason=f"{f['quality']['contiguous_prior_bars']}/20 contiguous prior bars. Gaps reset confirmation."
                item=next((x for x in self.items.values() if x['instrument']==instrument and x['timeframe']==frame and x['stage'] not in TERMINAL),None)
                frames.append({'horizon':horizon,'timeframe':frame,'stage':item['stage'] if item and not blocked else stage,
                               'reason':(blocked or item['reason']) if item else reason,
                               'event_us':f['event_us'] if f else None,'available_us':f['available_us'] if f else None,
                               'contiguous_prior_bars':f['quality']['contiguous_prior_bars'] if f else 0})
        items=[copy.deepcopy(x) for x in self.items.values() if x['instrument']==instrument and x['stage'] not in TERMINAL]
        cached=self._stats.get(instrument)
        if not cached or now-cached[0]>30e6:
            cached=(now,self.store.autonomous_stats(instrument));self._stats[instrument]=cached
        if not blocked:
            for item in items:
                if item.get('paper'):continue
                item['live_preview']=geometry(item,q,self.profile(instrument))
                if live_getter:
                    live=live_getter(item['timeframe']);forming=live.get('forming')
                    if forming and live.get('status')=='forming' and forming['start_us']>=item['last_end_us']:
                        trigger=item['plan']['trigger']
                        crosses=trigger is not None and (forming['close']>=trigger if item['side']=='long' else forming['close']<=trigger)
                        item['developing']={'crosses_trigger':crosses,'remaining_s':max(0,(forming['end_us']-now)/1e6),
                                            'basis':'Forming provider snapshot; provisional only. A completed eligible close is required.'}
        return {'version':VERSION,'parameters':PARAMETERS,'supported':True,'server_us':now,
                'status':'data_blocked' if blocked or not fresh else 'live',
                'block_reason':blocked,
                'quote':q,'frames':frames,'items':items,'cost_profile':copy.deepcopy(self.profile(instrument)),
                'statistics':cached[1],'validation':{'status':'not_validated','probability':None},
                'basis':'Independent closed-bar experiments plus live quote gates. Forming candles are provisional; references stay frozen. No orders or client thesis required.'}


def frame_seconds(frame):
    return FRAMES[frame]
