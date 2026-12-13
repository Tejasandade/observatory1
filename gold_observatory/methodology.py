"""Closed-bar adaptation of the supplied MTL V48 state machine.

Annotations only. C1 uses the full selected leg, so it is retrospective context,
never a point-in-time signal feature. No claim of Pine execution parity.
"""
from dataclasses import dataclass
from .timeframes import VIEW_FRAMES, aggregate, base_frame
from .models import digest
from types import SimpleNamespace

VERSION = "mtl-closed-v5"
# The supplied script has 18 fixed slots and Current Chart last. Extra chart
# intervals remain opt-in; selecting all defaults now includes its 2H slot.
PINE_FRAMES = ['12M','6M','3M','1M','1w','1d','4h','3h','2h','1h','45m','30m','15m','10m','5m','3m','2m','1m']


@dataclass
class State:
    first: object = None
    second: object = None

    def process(self, bar, bullish):
        # Reflect prices for the bearish mirror of the bullish state machine.
        def h(b): return b.high if bullish else -b.low
        def l(b): return b.low if bullish else -b.high
        def c(b): return b.close if bullish else -b.close
        if self.first is None:
            self.first = bar
            return None
        ref = self.second or self.first
        if h(bar) <= h(ref) and l(bar) >= l(ref):
            return None
        if l(bar) < l(ref):
            self.first, self.second = bar, None
            return None
        if c(bar) > h(ref):
            if self.second is None:
                self.second = bar
                return None
            found = None
            if h(self.first) < l(bar):
                bounds = (self.first.high, bar.low) if bullish else (bar.high, self.first.low)
                found = {"lower": bounds[0], "upper": bounds[1],
                         "start_us": self.first.start_us, "confirmed_us": bar.end_us,
                         "c1_extreme": self.first.low if bullish else self.first.high,
                         'origin_low':self.first.low,'origin_high':self.first.high}
            self.first, self.second = self.second, bar
            return found
        if h(bar) > h(ref):
            self.first, self.second = bar, None
        return None


def bars_for(engine, instrument, frame):
    # Avoid computing unrelated candle features on every methodology refresh.
    base = base_frame(instrument,frame)
    rows = [{**e.payload.model_dump(), 'received_us':e.received_us} for e in engine.series.get((instrument,base),[])]
    return [SimpleNamespace(**r) for r in aggregate(rows,frame,base_override=base)[0]]


def selected_leg(engine, instrument, drawing):
    a, b = sorted(p["time_us"] for p in drawing["anchors"])
    source_bars = bars_for(engine,instrument,drawing['timeframe'])
    leg_bars = [c for c in source_bars if a <= c.start_us <= b]
    if not leg_bars:
        return {"version": VERSION, "zones": [], "message": "Selected leg is outside retained candle history."}
    if a<source_bars[0].start_us or any(x.end_us!=y.start_us for x,y in zip(leg_bars,leg_bars[1:])):
        return {'version':VERSION,'zones':[],'leg_id':drawing.get('id'),'message':'Incomplete closed-candle coverage for A–B. Missing intervals or the archive read limit prevent reliable leg extremes.'}
    provisional = b>source_bars[-1].start_us
    leg_low, leg_high = min(c.low for c in leg_bars), max(c.high for c in leg_bars)
    zones = []
    enabled = drawing.get('mtl_frames')
    if enabled is None:
        enabled = list(dict.fromkeys([*PINE_FRAMES,drawing['timeframe']]))
    # Selecting 4H enables Pine's explicit 4H slot even on a 4H chart.
    # Deduplicating it as only the last Current Chart slot incorrectly let
    # 3H/1H win. Rank by duration, not dictionary insertion order (custom
    # intervals were appended to VIEW_FRAMES after its standard slots).
    ranked = sorted(set(enabled),key=lambda f: VIEW_FRAMES[f][0] or int(f[:-1])*31*86400,reverse=True)
    scanned = {}
    for rank,frame in enumerate(ranked):
        bull, bear, previous, receipt = State(), State(), None, 0
        scanned[frame] = bars_for(engine,instrument,frame)
        for bar in scanned[frame]:
            if previous is not None and previous.end_us != bar.start_us:
                bull, bear = State(), State()
                receipt = 0
            previous = bar
            receipt = max(receipt,bar.received_us)
            for bullish, machine in ((True, bull), (False, bear)):
                found = machine.process(bar, bullish)
                # Higher frames become known at close; current-chart Pine uses bar time.
                detection = bar.end_us
                if found and found['start_us']<=b and detection>=a:
                    outside = found['start_us']<a
                    if outside and not drawing.get('mtl_outside',False):
                        continue
                    edge = found["upper"] if bullish else found["lower"]
                    identifier = digest({'frame':frame,'direction':bullish,'start':found['start_us'],'confirmation':found['confirmed_us']})
                    zones.append({**found, 'id':identifier,'rank':rank,'outside':outside,
                                  "timeframe": frame, "direction": "bullish" if bullish else "bearish",
                                  "midpoint": (found["upper"] + found["lower"]) / 2,
                                  "c1": ((leg_low if bullish else leg_high) + edge) / 2,
                                  "c2": (found["c1_extreme"] + edge) / 2,
                                  "available_us": max(receipt,bar.end_us,drawing['created_us'],*(c.received_us for c in leg_bars))})
    winners = {}
    for z in zones:
        group = (z['direction'],z['outside'])
        winners[group] = min(winners.get(group,z['rank']),z['rank'])
    zones = [z for z in zones if z['rank']==winners[(z['direction'],z['outside'])]]
    hidden = set(drawing.get('mtl_hidden',[]))
    visible = [z for z in zones if z['id'] not in hidden]
    counts = {}
    for z in zones:
        group=(z['direction'],z['outside'])
        counts[group]=counts.get(group,0)+1
        z['number']=counts[group]
    for z in visible[-100:]:
        status, touch, invalidated, expected, path_gap, known = 'untouched',None,None,z['confirmed_us'],False,z['available_us']
        for c in scanned[z['timeframe']]:
            if c.start_us<z['confirmed_us']:
                continue
            path_gap |= c.start_us!=expected
            expected = c.end_us
            known = max(known,c.received_us,c.end_us)
            if touch is None and c.low<=z['origin_high'] and c.high>=z['origin_low']:
                touch,status = c.end_us,'overlapped'
            if (z['direction']=='bullish' and c.close<z['origin_low']) or (z['direction']=='bearish' and c.close>z['origin_high']):
                invalidated,status = c.end_us,'invalidated'
                break
        if status=='untouched' and path_gap:
            status='unknown_gap'
        z.update(origin_proxy_version='fvg-origin-v1',origin_status=status,origin_first_observed_overlap_us=touch,origin_invalidated_us=invalidated,
                 origin_path_gap=path_gap,origin_status_available_us=known)
    return {"version": VERSION, "zones": visible[-100:], 'candidate_count':len(zones),
            'hidden_count':len(zones)-len(visible),'leg_id':drawing.get('id'),'enabled_frames':enabled,
            'truncated_count':max(0,len(visible)-100),
            'extend_right':drawing.get('extend_right',True),
            'extend_boxes':drawing.get('mtl_extend_boxes',False),
            'provisional':provisional,'observed_through_us':leg_bars[-1].end_us,
            'line_end_us':source_bars[-1].start_us,
            'frame_coverage':{f:len(rows) for f,rows in scanned.items()},
            'frame_gaps':{f:sum(x.end_us!=y.start_us for x,y in zip(rows,rows[1:])) for f,rows in scanned.items()},
            "leg_low": leg_low, "leg_high": leg_high,
            "message": ('B extends beyond observed candles; leg extremes and C1 will update as the leg develops. ' if provisional else '')+'Pine V48 state rules: highest enabled frame separately for bullish/bearish and inside/outside groups. An enabled fixed frame keeps its priority even when it is the chart interval. C1 is retrospective; closed bars and UTC frame boundaries only.'}
