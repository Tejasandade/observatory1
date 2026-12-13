"""Causal, descriptive market analysis; independent of client drawings.

Confirmed range watches freeze the range at the break. Provisional intrabar
changes are display-only. No probability, order, or claim of predictive edge.
"""
from collections import deque
from statistics import median
import math
from .features import analyze
from .instruments import INSTRUMENTS
from .models import Book, digest

VERSION = 'live-analyst-v1'
PARAMETERS = {'range_bars':20, 'watch_bars':6, 'direction_efficiency':.4,
              'expansion_atr':1.5, 'spread_atr_attention':.1, 'quote_max_age_s':15}
HORIZONS = {'scalp':('1m','5m'), 'intraday':('15m','1h'), 'swing':('4h','1d')}


def closed_assessment(bars):
    """Reproducible from exactly the cited, already available candle revisions."""
    if not bars:
        return None
    bars = bars[-27:]
    feature = analyze(bars)
    state, watch = 'warming_up', None
    if feature['quality']['ready']:
        state = 'inside_range'
        for i in range(max(20,len(bars)-7),len(bars)):
            f = analyze(bars[:i+1])
            if not f['quality']['ready']:
                watch = None
                continue
            c, o = bars[i].payload, f['observation']
            if watch and watch['status'] not in ('failed_break','expired'):
                watch['bars_since_break'] += 1
                outside = c.close > watch['boundary'] if watch['side']=='up' else c.close < watch['boundary']
                if not outside:
                    watch['status'] = 'failed_break'
                elif watch['bars_since_break'] > PARAMETERS['watch_bars']:
                    watch['status'] = 'expired'
                else:
                    watch['status'] = 'holding_outside'
                continue
            watch = None
            if c.close > o['prior_high20'] or c.close < o['prior_low20']:
                side = 'up' if c.close > o['prior_high20'] else 'down'
                watch = {'side':side, 'boundary':o['prior_high20'] if side=='up' else o['prior_low20'],
                         'upper':o['prior_high20'], 'lower':o['prior_low20'], 'break_end_us':c.end_us,
                         'break_available_us':f['available_us'], 'bars_since_break':0, 'status':'break_awaiting_followthrough'}
        patterns = feature['interpretation']['patterns']
        state = watch['status'] if watch else 'two_sided_rejection' if all(x in patterns for x in ('upper_range_rejection','lower_range_rejection')) else 'upper_rejection' if 'upper_range_rejection' in patterns else 'lower_rejection' if 'lower_range_rejection' in patterns else state
    row = {'version':VERSION, 'parameters':PARAMETERS, 'instrument':feature['instrument'],
           'timeframe':feature['timeframe'], 'event_us':feature['event_us'],
           'available_us':max(e.received_us for e in bars), 'input_event_ids':[e.identity() for e in bars],
           'historical_input':any(e.historical for e in bars), 'quality':feature['quality'],
           'observation':feature['observation'], 'direction':feature['interpretation']['state'],
           'state':state, 'watch':watch, 'prediction':{'status':'not_validated'}}
    row['id'] = digest(row)
    return row


def current(row, now):
    if not row or row['available_us'] > now:
        return False
    from .timeframes import VIEW_FRAMES,bounds
    seconds = VIEW_FRAMES[row['timeframe']][0]
    if seconds is None:
        shift=10800_000_000 if row['instrument'].startswith('mt5:') else 0
        next_end=bounds(row['event_us']+shift,row['timeframe'])[1]-shift
        return row['event_us']<=now<=next_end+120e6
    return 0 <= now-row['event_us'] <= (seconds+120)*1e6


def quote_for(engine, instrument, now):
    choices = [engine.latest.get((instrument,k)) for k in ('book','quote')]
    event = max((e for e in choices if e), key=lambda e:e.event_us, default=None)
    if not event:
        return {'status':'unavailable','fresh':False,'age_s':None,'receipt_age_s':None}
    age, receipt = (now-event.event_us)/1e6, (now-event.received_us)/1e6
    fresh = -5 <= age <= 15 and 0 <= receipt <= 15
    p = event.payload
    bid, ask = (p.bids[0].price,p.asks[0].price) if isinstance(p,Book) else (p.bid,p.ask)
    return {'status':'fresh' if fresh else 'stale', 'fresh':fresh, 'age_s':age,
            'receipt_age_s':receipt, 'bid':bid, 'ask':ask, 'spread':ask-bid,
            'event_us':event.event_us,'received_us':event.received_us,'input_event_id':event.identity()}


def background_path(bars, now):
    """Display-only observed-close path; never substitutes for contiguous rules."""
    rows=[e for e in bars if e.event_us<=now and e.received_us<=now][-21:]
    if len(rows)<2:
        return None
    closes=[e.payload.close for e in rows]
    distance=sum(abs(b-a) for a,b in zip(closes,closes[1:]))
    gaps=sum(a.payload.end_us!=b.payload.start_us for a,b in zip(rows,rows[1:]))
    return {'version':'observed-close-path-v1','bars':len(rows),
            'momentum_bps':math.log(closes[-1]/closes[0])*10000,
            'efficiency':abs(closes[-1]-closes[0])/distance if distance else 0,
            'gap_count':gaps,'event_us':rows[-1].event_us,
            'basis':'Observed closes, including disclosed gaps. Background only; not contiguous entry confirmation.'}


def describe(row, now):
    if not current(row,now):
        return {'status':'stale' if row else 'waiting','text':'Current closed-bar context is unavailable.'}
    if not row['quality']['ready']:
        return {'status':'warming_up','text':f"{row['quality']['contiguous_prior_bars']}/20 contiguous prior bars. Gaps reset interpretation."}
    labels = {'directional_up':'upward path','directional_down':'downward path',
              'low_directional_efficiency':'choppy path'}
    states = {'inside_range':'inside its rolling range', 'upper_rejection':'upper-range rejection',
              'lower_rejection':'lower-range rejection','two_sided_rejection':'both range edges rejected',
              'break_awaiting_followthrough':'closed range break; follow-through pending',
              'holding_outside':'later closes holding beyond the frozen break boundary',
              'failed_break':'closed back through the frozen break boundary', 'expired':'range watch expired'}
    return {'status':'current','text':f"{labels.get(row['direction'],'unclassified path')} · {states.get(row['state'],row['state'])}",
            'efficiency':row['observation']['efficiency20'],'momentum_bps':row['observation']['momentum20_bps']}


class MarketAnalyst:
    def __init__(self, store):
        self.store, self.cache, self.quotes = store, {}, {}

    def observe_quote(self, event):
        if event.payload.kind not in ('quote','book') or event.historical:
            return
        if not -5e6 <= event.received_us-event.event_us <= 15e6:
            return
        rows = self.quotes.setdefault(event.instrument,deque(maxlen=256))
        if rows and event.event_us <= rows[-1]['event_us']:
            return
        p=event.payload
        bid,ask=(p.bids[0].price,p.asks[0].price) if isinstance(p,Book) else (p.bid,p.ask)
        rows.append({'event_us':event.event_us,'received_us':event.received_us,'mid':(bid+ask)/2,'spread':ask-bid})

    def quote_motion(self, instrument, now):
        rows=[r for r in self.quotes.get(instrument,[]) if 0 <= now-r['event_us'] <= 60e6 and r['received_us']<=now]
        if not rows or now-rows[-1]['event_us']>15e6:
            return None
        last=rows[-1]
        earlier=next((r for r in reversed(rows) if 8e6 <= last['event_us']-r['event_us'] <= 15e6),None)
        return {'window_s':(last['event_us']-earlier['event_us'])/1e6 if earlier else None,
                'mid_change':last['mid']-earlier['mid'] if earlier else None,
                'spread_median':median(r['spread'] for r in rows) if len(rows)>=20 and rows[-1]['event_us']-rows[0]['event_us']>=30e6 else None,
                'samples':len(rows),'coverage_s':(last['event_us']-rows[0]['event_us'])/1e6,
                'basis':'Observed broker/venue quote snapshots; sampled, not a complete trade or tick tape'}

    def assessment(self, instrument, frame, bars):
        key = (instrument,frame)
        signature = tuple((e.identity(),e.received_us) for e in bars[-27:])
        if key not in self.cache or self.cache[key][0] != signature:
            self.cache[key] = (signature,closed_assessment(bars))
        return self.cache[key][1]

    def record(self, event, engine):
        row = self.assessment(event.instrument,event.payload.timeframe,engine.series[(event.instrument,event.payload.timeframe)])
        # One immutable assessment per new live close, not per quote or browser
        # refresh. Bootstrap/restart history never manufactures live alerts.
        if row and not event.historical:
            self.store.save_market_assessment(row)

    def snapshot(self, engine, instrument, frame, bars, live, now, blocked=None, horizon_live=None):
        meta = INSTRUMENTS[instrument]
        row = self.assessment(instrument,frame,bars)
        view = describe(row,now)
        quote = quote_for(engine,instrument,now)
        inspector = live.get('inspector',{})
        forming = live.get('forming')
        o = inspector.get('observation') or {}
        atr = o.get('prior_atr14') or (inspector.get('lagged_reference') or {}).get('atr14')
        live_fresh = bool(forming and live.get('status')=='forming' and
                          0 <= now-forming.get('received_us',0) <= 10e6 and quote['fresh'] and not blocked)
        closed_current = view['status']=='current'
        latest = bars[-1].payload if bars else None
        reference = None
        if closed_current:
            reference = row['watch'] or {'upper':max(e.payload.high for e in bars[-20:]),
                                         'lower':min(e.payload.low for e in bars[-20:])}
        headline = 'Waiting for current measurements'
        observations, cautions, scenarios = [], [], []
        if blocked:
            cautions.append(blocked)
        if not quote['fresh']:
            cautions.append('Current bid/ask unavailable or stale. Entry-cost checks are suspended.')
        if not closed_current:
            cautions.append(view['text'])
        if live_fresh:
            change = o.get('open_return_bps',0)
            headline = 'Developing upward move' if change > 0 else 'Developing downward move' if change < 0 else 'Developing candle unchanged from open'
            observations.append(f"Forming candle: {change:+.2f} bps from open; range ${o.get('range',0):.2f}; {inspector.get('remaining_s',0):.0f}s to its scheduled close.")
            if reference:
                hi, lo = reference['upper'],reference['lower']
                if forming['high']>hi and forming['low']<lo:
                    headline = 'Developing candle crossed both range edges'
                elif forming['high']>hi:
                    headline = 'Developing push above the range' if forming['close']>hi else 'Developing upper-range rejection'
                elif forming['low']<lo:
                    headline = 'Developing push below the range' if forming['close']<lo else 'Developing lower-range rejection'
                observations.append(f"Range reference: ${lo:.2f}–${hi:.2f}. {'Frozen at the confirmed break' if row['watch'] else 'Last 20 confirmed candles'}.")
            if atr:
                ratio = o.get('range',0)/atr
                observations.append(f"Range so far is {ratio:.2f}× prior confirmed ATR (${atr:.2f}).")
                if ratio>=1.5:
                    cautions.append('The forming range is already large relative to recent movement; review chase distance and stop assumptions.')
            volume = forming.get('volume')
            if volume is not None:
                observations.append(f"{meta.get('volume_label','Source activity')}: {volume:,.0f} {'quote updates' if forming.get('volume_unit')=='ticks' else 'contracts'} so far; incomplete bar.")
            if inspector.get('lagged_reference'):
                cautions.append('Previous XM close is awaiting the 30s admission delay; ATR uses the explicitly older confirmed reference.')
        elif closed_current:
            headline = 'Latest confirmed context: '+view['text']
            cautions.append('No fresh developing candle. The explanation below is confirmed history, not a live candle measurement.')
        if closed_current:
            observations.append('Confirmed '+frame+': '+view['text']+'.')
            watch = row['watch']
            if watch and watch['status']!='expired':
                boundary, side = watch['boundary'],watch['side']
                scenarios = [f"Continuation test: a later confirmed {frame} close stays {'above' if side=='up' else 'below'} ${boundary:.2f}; a retest must also hold on a subsequent close.",
                             f"Failure test: a confirmed {frame} close returns {'to or below' if side=='up' else 'to or above'} ${boundary:.2f}. This is a failed range break, not proof of a stop hunt."]
            elif reference:
                scenarios = [f"Upward test: close above ${reference['upper']:.2f}, then check a later close for persistence or a held retest.",
                             f"Downward test: close below ${reference['lower']:.2f}, then check a later close for persistence or a held retest.",
                             'A wick through an edge followed by a close inside describes rejection. Intrabar excursions can still change before close.']
        if quote['fresh']:
            observations.append(f"Current displayed spread ${quote['spread']:.2f} on this feed.")
            if atr and quote['spread']/atr>=PARAMETERS['spread_atr_attention']:
                cautions.append(f"Spread is {quote['spread']/atr*100:.1f}% of recent ATR. Small stop distances may be dominated by spread; fees and slippage are additional.")
        motion=self.quote_motion(instrument,now) if quote['fresh'] and not blocked else None
        if motion and motion['mid_change'] is not None:
            observations.append(f"Observed quote midpoint moved ${motion['mid_change']:+.2f} over {motion['window_s']:.1f}s (sampled quote path, not trade flow).")
        if motion and motion['spread_median'] and quote['spread']>=2*motion['spread_median']:
            cautions.append(f"Displayed spread is at least twice the recent snapshot median (${motion['spread_median']:.2f}); execution conditions have widened.")
        horizons = []
        directions = []
        for name, frames in HORIZONS.items():
            rows = []
            for f in frames:
                frame_bars=engine.series.get((instrument,f),[])
                item = self.assessment(instrument,f,frame_bars)
                summary = describe(item,now)
                preview=(horizon_live or {}).get(f,live if f==frame else {})
                developing=preview.get('forming')
                preview_fresh=bool(developing and preview.get('status')=='forming' and quote['fresh'] and not blocked
                    and 0<=now-developing.get('received_us',0)<=10e6)
                provisional=None
                if preview_fresh:
                    provisional={'open':developing['open'],'now':developing['close'],
                        'change_bps':math.log(developing['close']/developing['open'])*10000,
                        'range':developing['high']-developing['low'],'volume':developing.get('volume'),
                        'volume_unit':developing.get('volume_unit'),'received_us':developing['received_us'],
                        'remaining_s':max(0,(developing.get('end_us',now)-now)/1e6)}
                rows.append({'timeframe':f,**summary,'event_us':item['event_us'] if item else None,
                             'available_us':item['available_us'] if item else None,
                             'live_preview':provisional,
                             'update_basis':'Confirmed state changes on admitted candle closes; developing measurements are provisional.',
                             'background':background_path(frame_bars,now) if summary['status']!='current' else None})
                if summary['status']=='current' and item['direction'] in ('directional_up','directional_down'):
                    directions.append(item['direction'])
            horizons.append({'name':name,'frames':rows})
        if 'directional_up' in directions and 'directional_down' in directions:
            cautions.append('Directional frames disagree. A local bounce can oppose the broader measured path; no frame is automatically an entry signal.')
        sources = []
        peers = ('mt5:GOLD.i#','tiingo:XAUUSD','delta:PAXGUSD') if meta['asset_class'] != 'crypto' else (instrument,)
        # Registry asset names vary; BTC is always a separate market.
        if instrument=='delta:BTCUSD':
            peers = (instrument,)
        for peer in peers:
            q = quote_for(engine,peer,now)
            context = self.assessment(peer,'5m',engine.series.get((peer,'5m'),[]))
            summary = describe(context,now)
            sources.append({'instrument':peer,'label':INSTRUMENTS[peer]['selector_label'],
                            'role':'Primary broker gold context' if peer=='mt5:GOLD.i#' else 'OTC price reference' if peer=='tiingo:XAUUSD' else 'Separate venue market context',
                            'quote_status':q['status'],'quote_age_s':q['age_s'],
                            'receipt_age_s':q['receipt_age_s'],'spread':q.get('spread') if q['fresh'] else None,
                            'context':summary['text'],'context_status':summary['status'],
                            'volume_label':INSTRUMENTS[peer].get('volume_label','Volume unavailable')})
        return {'version':VERSION,'server_us':now,'instrument':instrument,'timeframe':frame,
                'status':'live' if live_fresh else 'confirmed_only' if closed_current and not blocked else 'limited',
                'headline':headline,'observations':observations,'cautions':cautions,'scenarios':scenarios,
                'horizons':horizons,'sources':sources,'reference':reference,'closed_assessment':row,'quote_motion':motion,
                'basis':'Observations and descriptive, unvalidated interpretations. Conditional watches are not predictions or entry instructions.',
                'source_policy':'Quotes, returns, volume and depth remain source-specific. Stale inputs are excluded from live conclusions. XM broker session alignment is estimated; no cross-feed lead/lag, price averaging or volume summation.'}
