"""Client-conditioned, causal entry hypotheses. No orders, fills or edge claims.

One deliberately simple falsifiable rule family: contact -> reclaim -> a
subsequent close through the reclaim candle's extreme. Never infer a client's
target/invalidation, silently move them, or optimize a stop for attractive R:R.
"""
from __future__ import annotations

from typing import Literal
from uuid import uuid4
from pydantic import Field, model_validator
from .models import StrictModel, Candle, Book, Quote, INSTRUMENTS, FRAMES, now_us

VERSION = 'client-entry-v2'
PARAMETERS = {'confirmation_bars': 3, 'entry_window_bars': 3,
              'maximum_chase_atr': .5, 'maximum_quote_age_s': 5,
              'maximum_spread_fraction_of_risk': .1}


def latest_quote(engine,instrument):
    return max((e for e in (engine.latest.get((instrument,'book')),engine.latest.get((instrument,'quote'))) if e),
               key=lambda e:(e.event_us,e.received_us),default=None)


class ThesisInput(StrictModel):
    instrument: str
    label: str = Field(min_length=1, max_length=80)
    side: Literal['long', 'short']
    horizon: Literal['scalp', 'intraday', 'swing'] = 'intraday'
    timeframe: Literal['1m', '5m', '15m', '1h', '4h', '1d'] = '5m'
    lower: float = Field(gt=0)
    upper: float = Field(gt=0)
    invalidation: float = Field(gt=0)
    target: float = Field(gt=0)
    minimum_rr: float = Field(ge=.5, le=10, default=2)
    cost_allowance: float | None = Field(ge=0, default=None)
    watch_hours: float = Field(ge=1, le=720, default=24)
    maximum_hold_minutes: int | None = Field(default=None, ge=1, le=43200)
    notes: str = Field(max_length=1000, default='')
    drawing_id: str | None = Field(max_length=64, default=None)

    @model_validator(mode='after')
    def geometry(self):
        if self.instrument not in INSTRUMENTS:
            raise ValueError('Unsupported market')
        if self.lower > self.upper:
            raise ValueError('Lower must not exceed upper')
        if self.side == 'long' and not self.invalidation < self.lower <= self.upper < self.target:
            raise ValueError('Long: invalidation below zone and target above zone required')
        if self.side == 'short' and not self.target < self.lower <= self.upper < self.invalidation:
            raise ValueError('Short: target below zone and invalidation above zone required')
        return self


def geometry(thesis, entry):
    direction = 1 if thesis['side'] == 'long' else -1
    risk = direction*(entry-thesis['invalidation'])
    reward = direction*(thesis['target']-entry)
    cost = thesis['cost_allowance']
    return {'entry': entry, 'stop': thesis['invalidation'], 'target': thesis['target'],
        'risk_distance': risk, 'reward_distance': reward,
        'gross_rr': reward/risk if risk > 0 else None,
        'estimated_net_rr': (reward-cost)/(risk+cost) if cost is not None and risk > 0 else None,
        'cost_allowance': cost, 'price_unit': 'USD per quoted unit',
        'cost_basis': 'User allowance for round-trip fees, slippage and financing in price units; entry already uses ask/bid. No sizing or cash P&L.'}


def explain(t, s, now, fresh=False, unavailable=False):
    """Readable checks from the actual frozen assessment, never a confidence score."""
    p=s.get('plan') or {};confirm=s.get('confirmation') or {}
    if p and not all(0<=now-p.get(k,0)<=PARAMETERS['maximum_quote_age_s']*1e6 for k in ('quote_event_us','quote_received_us')):p={}
    long=t['side']=='long';entry=p.get('entry');risk=p.get('risk_distance')
    def check(label, passed, detail):
        return {'label':label,'status':'passed' if passed is True else 'blocked' if passed is False else 'pending','detail':detail}
    checks=[check('Zone contact',bool(s.get('touch')),f"{t['lower']:g}–{t['upper']:g}"),
        check('Directional closed reclaim',bool(s.get('reaction')),'Close beyond the zone in the intended direction.'),
        check('Later follow-through',bool(confirm),'A later close through the reclaim candle extreme.'),
        check('Fresh post-confirmation quote',(fresh and not unavailable and bool(p) and
              p.get('quote_event_us',0)>confirm.get('confirmed_us',0) and p.get('quote_received_us',0)>confirm.get('confirmed_us',0)) if confirm else None,
              'Current same-market bid/ask; market and receipt times within 5 seconds, both after confirmation.'),
        check('Entry window',now<confirm['expires_us'] if confirm else None,'Three confirmation-timeframe bars after follow-through.'),
        check('Chase distance',(entry-confirm['reference_entry'])*(1 if long else -1)<=.5*confirm['atr'] if entry is not None and confirm else None,'At most 0.5 prior ATR beyond the confirmation close.'),
        check('Spread',(p.get('spread',0)<=.1*risk) if risk and risk>0 else None,'At most 10% of the planned price risk.'),
        check('Round-trip costs',t.get('cost_allowance') is not None,'User-declared fees, slippage and financing allowance.'),
        check('Net reward / risk',p['estimated_net_rr']>=t['minimum_rr'] if p.get('estimated_net_rr') is not None else None,f"Minimum {t['minimum_rr']:g}R; target and stop stay fixed.")]
    return {'checks':checks,'next':s['reason'],'assessed_us':s.get('assessed_us'),
            'confirmation_timeframe':t['timeframe'],'horizon':t['horizon'],
            'rule':'Contact → closed reclaim → later follow-through → quote/risk checks',
            'entry_trigger':s.get('reaction',{}).get('high' if long else 'low') if s.get('reaction') else None,
            'invalidation':t['invalidation'],'target':t['target'],'rule_version':VERSION}


class EntryAssistant:
    def __init__(self, store, clock=now_us):
        self.store, self.clock = store, clock
        self.items = {t['id']: t for t in store.theses() if t['status'] == 'active'}
        self.states = {}
        for t in self.items.values():
            prior = store.latest_entry_assessment(t['id'])
            if prior and prior['thesis_version'] == t['version'] and prior['stage'] in ('invalidated', 'target_reached', 'expired'):
                self.states[t['id']] = prior
            else:
                self._reset(t, 'Monitor restarted: waiting for new zone contact; previous evidence remains in history.')

    def _reset(self, t, reason):
        s = {'id': t['id'], 'thesis_version': t['version'], 'thesis_label': t['label'], 'instrument': t['instrument'],
             'rule_version': VERSION, 'parameters': PARAMETERS, 'armed_us': self.clock(),
             'stage': 'watching', 'reason': reason, 'last_end_us': None,
             'touch': None, 'reaction': None, 'confirmation': None,
             'plan': None, 'input_event_ids': [], 'probability': None, 'validated': False}
        self.states[t['id']] = s
        self._save(s)

    def _save(self, s):
        s['assessed_us'] = self.clock()
        self.store.save_entry_assessment(s)

    def put(self, data, identifier=None):
        identifier = identifier or str(uuid4())
        old = next((x for x in self.store.theses() if x['id'] == identifier), None)
        now = self.clock()
        t = {**data, 'id': identifier, 'version': (old['version']+1 if old else 1),
             'created_us': now, 'expires_us': now+int(data['watch_hours']*3600e6), 'status': 'active'}
        self.store.save_thesis(t)
        self.items[identifier] = t
        self._reset(t, 'Waiting for new zone contact after this thesis was armed.')
        return t

    def archive(self, identifier):
        if identifier not in self.items:
            return False
        t = self.items.pop(identifier)
        t = {**t, 'version': t['version']+1, 'status': 'archived', 'created_us': self.clock()}
        self.store.save_thesis(t)
        self.states.pop(identifier, None)
        return True

    def on_candle(self, event, feature):
        c = event.payload
        if not isinstance(c, Candle) or not c.complete or event.historical or event.ingest_revision:
            return
        now = self.clock()
        if not 0 <= now-event.event_us <= 120e6 or feature['available_us'] > now:
            return
        for t in self.items.values():
            if (t['instrument'], t['timeframe']) != (event.instrument, c.timeframe):
                continue
            s = self.states[t['id']]
            if c.start_us < max(t['created_us'], s['armed_us']) or s['stage'] in ('invalidated', 'target_reached', 'expired'):
                continue
            if s['last_end_us'] and c.start_us != s['last_end_us']:
                s.update(touch=None, reaction=None, confirmation=None, input_event_ids=[],plan=None)
            s['last_end_us'] = c.end_us
            if now >= t['expires_us']:
                s.update(stage='expired', reason='Watch window expired. Create or edit a thesis to re-arm.')
                self._save(s); continue
            long = t['side'] == 'long'
            if (c.low <= t['invalidation'] if long else c.high >= t['invalidation']):
                s.update(stage='invalidated', reason='Observed candle crossed the client hard invalidation; no new entry.')
            elif (c.high >= t['target'] if long else c.low <= t['target']):
                s.update(stage='target_reached', reason='Client target already traded; no fresh entry. This is not a recorded trade outcome.')
            elif not feature['quality']['ready'] or not feature['observation']['prior_atr14']:
                s.update(stage='warming_up', reason='Need 20 contiguous prior closed candles.', touch=None, reaction=None, confirmation=None, input_event_ids=[])
            elif s['confirmation']:
                if (c.close <= t['upper'] if long else c.close >= t['lower']):
                    s.update(stage='watching', reason='Confirmed close lost the zone reclaim. Waiting for a new contact and confirmation.',
                             touch=None, reaction=None, confirmation=None, input_event_ids=[], plan=None)
                else:
                    continue
            else:
                reaction = s['reaction']
                if reaction and c.end_us-reaction['end_us'] > PARAMETERS['confirmation_bars']*FRAMES[c.timeframe]*1e6:
                    s.update(touch=None, reaction=None, input_event_ids=[])
                    reaction = None
                if not reaction and s['touch'] and c.end_us-s['touch']['end_us'] > PARAMETERS['confirmation_bars']*FRAMES[c.timeframe]*1e6:
                    s.update(touch=None, input_event_ids=[])
                if reaction and c.end_us > reaction['end_us'] and (c.close > reaction['high'] if long else c.close < reaction['low']):
                    atr = feature['observation']['prior_atr14']
                    s['confirmation'] = {'end_us': c.end_us, 'reference_entry': c.close, 'atr': atr,
                                         'confirmed_us':now,
                                         'expires_us': c.end_us+int(PARAMETERS['entry_window_bars']*FRAMES[c.timeframe]*1e6)}
                    s['input_event_ids'].append(event.identity())
                    s['confirmation']['feature_id'] = feature['id']
                    s['confirmation']['reference_event_ids'] = feature['input_event_ids']
                    s.update(stage='confirmed', reason='A subsequent closed candle broke the reclaim candle extreme. Waiting for a fresh quote and risk checks.')
                else:
                    if c.low <= t['upper'] and c.high >= t['lower']:
                        if not s['touch']:
                            s['touch'] = {'end_us': c.end_us, 'event_id': event.identity()}
                            s['input_event_ids'].append(event.identity())
                    if s['touch'] and (c.close > t['upper'] and c.close > c.open if long else c.close < t['lower'] and c.close < c.open):
                        s['reaction'] = {'end_us': c.end_us, 'high': c.high, 'low': c.low}
                        s['input_event_ids'] = list(dict.fromkeys(s['input_event_ids']+[event.identity()]))
                        s.update(stage='reclaimed', reason='Closed candle reclaimed the zone in the expected direction; waiting for a later close through its extreme.')
                    elif s['touch']:
                        s.update(stage='testing', reason='Zone contact observed; a directional close beyond the zone is still missing.')
                    else:
                        s.update(stage='watching', reason='Waiting for a closed candle to contact the client zone.')
            self._save(s)

    def tick(self, engine, unavailable=False, blocked=None):
        now = self.clock()
        for t in self.items.values():
            s = self.states[t['id']]
            if s['stage'] in ('invalidated', 'target_reached', 'expired'):
                continue
            stage, reason = s['stage'], s['reason']
            if now >= t['expires_us']:
                stage, reason = 'expired', 'Watch window expired.'
            elif s['confirmation'] and now >= s['confirmation']['expires_us']:
                s.update(touch=None, reaction=None, confirmation=None, input_event_ids=[], plan=None)
                stage, reason = 'watching', 'Entry window expired without a recorded fill. Waiting for new zone contact.'
            elif unavailable or (blocked and t['instrument'] in blocked):
                stage, reason = 'feed_blocked', (blocked or {}).get(t['instrument'], 'Capture unavailable or offline; live entry checks suspended.')
            else:
                if stage == 'feed_blocked' and not s['confirmation']:
                    stage, reason = 'watching', 'Capture resumed; waiting for new zone contact.'
                event = latest_quote(engine,t['instrument'])
                fresh = event and not event.historical and 0 <= now-event.event_us <= PARAMETERS['maximum_quote_age_s']*1e6 and 0 <= now-event.received_us <= PARAMETERS['maximum_quote_age_s']*1e6
                if event and isinstance(event.payload, Book):
                    bid, ask = event.payload.bids[0].price, event.payload.asks[0].price
                elif event and isinstance(event.payload, Quote):
                    bid, ask = event.payload.bid, event.payload.ask
                else:
                    fresh = False
                long = t['side'] == 'long'
                if fresh and (bid <= t['invalidation'] if long else ask >= t['invalidation']):
                    stage, reason = 'invalidated', 'Fresh same-market bid/ask crossed the client hard invalidation.'
                elif fresh and (bid >= t['target'] if long else ask <= t['target']):
                    stage, reason = 'target_reached', 'Client target reached before a recorded trade; no fresh entry.'
                elif s['confirmation']:
                    if not fresh:
                        stage, reason = 'quote_blocked', 'Quote unavailable, stale or timestamp ahead of the decision clock; entry check blocked.'
                    elif not s['confirmation'].get('confirmed_us') or event.event_us<=s['confirmation']['confirmed_us'] or event.received_us<=s['confirmation']['confirmed_us']:
                        stage, reason = 'quote_blocked', 'Waiting for a same-market quote observed after the completed confirmation decision.'
                    else:
                        entry = ask if long else bid
                        plan = geometry(t, entry)
                        confirm = s['confirmation']
                        extension = (entry-confirm['reference_entry'])*(1 if long else -1)
                        # No accidental entry below the zone following failed confirmation.
                        boundary_ok = entry > t['upper'] if long else entry < t['lower']
                        s['plan'] = {**plan, 'reference_entry': confirm['reference_entry'],
                                     'quote_event_id': event.identity(), 'quote_event_us': event.event_us,
                                     'quote_received_us': event.received_us, 'spread': ask-bid,
                                     'bid':bid,'ask':ask,
                                     'expires_us': confirm['expires_us']}
                        if not boundary_ok:
                            stage, reason = 'watching', 'Fresh quote lost the zone reclaim. Waiting for new contact and confirmation.'
                            s.update(touch=None, reaction=None, confirmation=None, input_event_ids=[], plan=None)
                        elif extension > PARAMETERS['maximum_chase_atr']*confirm['atr']:
                            stage, reason = 'do_not_chase', 'Price moved more than 0.5 prior ATR beyond confirmation; wait for a pullback within the entry window.'
                        elif plan['risk_distance'] <= 0 or plan['reward_distance'] <= 0:
                            stage, reason = 'risk_blocked', 'Target or invalidation is already behind the available entry.'
                        elif ask-bid > PARAMETERS['maximum_spread_fraction_of_risk']*plan['risk_distance']:
                            stage, reason = 'spread_blocked', 'Spread exceeds 10% of the planned price risk.'
                        elif plan['estimated_net_rr'] is None:
                            stage, reason = 'costs_missing', 'Confirmation observed; supply a round-trip cost allowance before estimated net R:R can qualify.'
                        elif plan['estimated_net_rr'] < t['minimum_rr']:
                            stage, reason = 'rr_blocked', 'Estimated R:R is below the client minimum; target and stop have not been moved.'
                        else:
                            stage, reason = 'entry_candidate', 'Rule conditions and configured risk checks qualify. Experimental candidate, not a validated recommendation or trade fill.'
            if (stage, reason) != (s['stage'], s['reason']):
                s.update(stage=stage, reason=reason)
                self._save(s)

    def snapshot(self, instrument, unavailable=False, engine=None, live_for_frame=None, include_history=True):
        now = self.clock()
        event = latest_quote(engine,instrument) if engine else None
        quote = None
        if event and not unavailable and not event.historical and 0 <= now-event.received_us <= PARAMETERS['maximum_quote_age_s']*1e6 and 0 <= now-event.event_us <= PARAMETERS['maximum_quote_age_s']*1e6:
            if isinstance(event.payload, Book):
                quote = {'bid': event.payload.bids[0].price, 'ask': event.payload.asks[0].price}
            elif isinstance(event.payload, Quote):
                quote = event.payload.model_dump()
        def item(t):
            context, preview, developing = None, None, None
            if quote:
                midpoint = (quote['bid']+quote['ask'])/2
                distance = midpoint-t['upper'] if midpoint>t['upper'] else midpoint-t['lower'] if midpoint<t['lower'] else 0
                context = {**quote, 'midpoint_distance_to_zone': distance, 'event_us': event.event_us,
                           'clock_ahead_s': max(0, (event.event_us-now)/1e6),
                           'zone_state': 'above_zone' if midpoint>t['upper'] else 'below_zone' if midpoint<t['lower'] else 'inside_zone'}
                preview = {**geometry(t,quote['ask'] if t['side']=='long' else quote['bid']),
                           'version':'live-risk-preview-v1','quote_event_us':event.event_us,
                           'basis':'Unconfirmed risk preview at current ask for long / bid for short. Client stop and target are unchanged.'}
                live = live_for_frame(t['timeframe']) if live_for_frame else {}
                bar = live.get('forming')
                if bar and 0 <= now-bar.get('received_us',0) <= 10e6:
                    armed = max(t['created_us'],self.states[t['id']]['armed_us'])
                    contact = bar['start_us'] >= armed and bar['low'] <= t['upper'] and bar['high'] >= t['lower']
                    reclaimed = contact and (bar['close']>t['upper'] if t['side']=='long' else bar['close']<t['lower'])
                    status = 'developing_reclaim' if reclaimed else 'live_zone_contact' if contact or context['zone_state']=='inside_zone' else 'outside_zone'
                    developing = {'state':status,'confirmed':False,'end_us':bar['end_us'],
                                  'remaining_s':max(0,(bar['end_us']-now)/1e6),
                                  'text':'Intrabar reaction can change before close; it does not advance the confirmed entry rule.'}
            return {**t, 'assessment': self.states[t['id']], 'explanation':explain(t,self.states[t['id']],now,bool(quote) and event.event_us<=now,unavailable), 'live_context': context,
                    'live_plan':preview,'developing':developing}
        return {'version': VERSION, 'parameters': PARAMETERS, 'execution_feed': False,
            'time_basis':'Broker-session mapping estimated; quote freshness uses local observation time. Closed-bar admission delayed 30s.' if instrument.startswith('mt5:') else 'Source event time',
            'unavailable': unavailable, 'validated': False,
            'items': [item(t) for t in self.items.values() if t['instrument'] == instrument],
            'history': self.store.entry_history(instrument) if include_history else []}
