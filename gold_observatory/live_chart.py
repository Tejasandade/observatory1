"""Display-only forming bars, seeded by provider OHLC and reconciled by REST.

Never promotes partial bars into the feature or paper engines. Trade receipts
update a preview close/range, not volume: this unsequenced tape cannot safely be
summed. Native interval starts always come from REST, not a WS publish timestamp.
"""
import time

from .instruments import INSTRUMENTS, packet_instrument
from .models import Candle, FRAMES
from .timeframes import VIEW_FRAMES, bounds, base_frame, broker_bounds

VERSION = "forming-preview-v2"


class LiveChart:
    def __init__(self):
        self.seeds = {}
        self.requests = {}
        self.last_trade = {}

    def touch(self, instrument, frame):
        if INSTRUMENTS[instrument]["source"] == "delta":
            self.requests[(instrument,VIEW_FRAMES[frame][1])] = time.monotonic()

    def wanted(self):
        now=time.monotonic()
        self.requests={k:t for k,t in self.requests.items() if now-t<20}
        return list(self.requests)

    def observe_rest(self, packet, raw_id):
        instrument=packet_instrument(packet)
        if packet.source!='delta':return
        frame=packet.channel.split(':')[1]
        duration=FRAMES[frame]*1_000_000
        rows=packet.body['result']
        if not isinstance(rows,list):raise ValueError('Invalid live OHLC result')
        if not rows:return
        row=max(rows,key=lambda x:int(x['time']))
        if row.get('symbol',INSTRUMENTS[instrument]['symbol'])!=INSTRUMENTS[instrument]['symbol']:
            raise ValueError('Unexpected live candle symbol')
        start=int(row['time'])*1_000_000
        if start>packet.received_us+5_000_000:raise ValueError('Future live interval')
        # A recently completed interval is not a new forming candle.
        if start+duration<=packet.received_us:return
        candle=Candle(timeframe=frame,start_us=start,end_us=start+duration,
            open=row['open'],high=row['high'],low=row['low'],close=row['close'],
            volume=row.get('volume'),volume_unit='contracts' if row.get('volume') is not None else None,
            complete=False,price_basis='venue_trades')
        self.seeds[(instrument,frame)]={**candle.model_dump(),'received_us':packet.received_us,
            'rest_received_us':packet.received_us,'raw_id':raw_id,'last_trade_us':None,
            'basis':'Provider OHLC snapshot; subsequent received trades preview price only',
            'volume_basis':'Provider REST snapshot; no trade-receipt summation'}

    def observe_trade(self, event):
        if event.historical or event.payload.kind!='trade':return
        prior=self.last_trade.get(event.instrument)
        if prior is None or event.event_us>=prior.event_us:self.last_trade[event.instrument]=event
        for (instrument,_),bar in self.seeds.items():
            if instrument!=event.instrument or event.received_us<=bar['rest_received_us']:continue
            if not bar['start_us']<=event.event_us<bar['end_us']:continue
            if bar['last_trade_us'] and event.event_us<bar['last_trade_us']:continue
            price=event.payload.price
            bar.update(high=max(bar['high'],price),low=min(bar['low'],price),close=price,
                received_us=event.received_us,last_trade_us=event.event_us)

    def snapshot(self, engine, instrument, frame, now, offline=False):
        base=base_frame(instrument,frame)
        seed=self.seeds.get((instrument,base))
        active=seed and seed['start_us']<=now<seed['end_us'] and 0<=now-seed['rest_received_us']<90_000_000
        forming=None
        if active and not offline:
            shift=seed.get('clock_offset_s',0)*1_000_000 if seed.get('interval_basis')=='broker_session_estimate' else 0
            if frame == base:
                start,end=seed['start_us'],seed['end_us']
            else:
                start,end=bounds(seed['start_us']+shift,frame)
                start,end=start-shift,end-shift
            rows=[{**e.payload.model_dump(),'received_us':e.received_us} for e in engine.series.get((instrument,base),[])
                  if start<=e.payload.start_us<seed['start_us']]
            rows.append(seed)
            rows.sort(key=lambda r:r['start_us'])
            if rows[0]['start_us']==start and all(a['end_us']==b['start_us'] for a,b in zip(rows,rows[1:])):
                volume=sum(r['volume'] for r in rows) if all(r.get('volume') is not None for r in rows) else None
                forming={**seed,'timeframe':frame,'start_us':start,'end_us':end,
                    'open':rows[0]['open'],'high':max(r['high'] for r in rows),'low':min(r['low'] for r in rows),
                    'volume':volume,'volume_unit':seed['volume_unit'] if volume is not None else None,
                    'source_frame':base,'complete':False}
        trade=self.last_trade.get(instrument) or engine.latest.get((instrument,'trade'))
        last_trade={'price':trade.payload.price,'event_us':trade.event_us,'received_us':trade.received_us,
                    'coverage':'live unsequenced receipt'} if trade else None
        sample=engine.latest.get((instrument,'trade_snapshot'))
        if sample and (not trade or sample.event_us>trade.event_us):
            row=sample.payload.trades[-1]
            last_trade={'price':row.payload.price,'event_us':row.event_us,'received_us':sample.received_us,
                        'coverage':'recent REST sample'}
        shift=seed.get('clock_offset_s',0)*1_000_000 if seed and seed.get('interval_basis')=='broker_session_estimate' else 0
        period_start,period_end=(broker_bounds if shift else bounds)(now+shift,frame)
        return {'instrument':instrument,'timeframe':frame,'server_us':now,'forming':forming,
            'last_trade':last_trade,
            'period':{'start_us':period_start-shift,'end_us':period_end-shift},
            'time_basis':'Estimated broker-session clock mapping; raw timestamps preserved' if shift else 'UTC intervals',
            'status':'offline' if offline else 'forming' if forming else 'waiting_for_provider_interval',
            'version':VERSION,'research_basis':'Confirmed closed bars only; forming display is excluded',
            'rest_age_s':(now-seed['rest_received_us'])/1e6 if seed else None,
            'clock_ahead_s':max(0,(last_trade['event_us']-last_trade['received_us'])/1e6) if last_trade else None}
