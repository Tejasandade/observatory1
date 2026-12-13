from __future__ import annotations

import asyncio
import logging
import os
import shutil
import time
from pathlib import Path
from uuid import uuid4

import httpx

from .features import MarketEngine, FEATURE_VERSION, DETECTOR_VERSION
from .models import Book, Candle, FRAMES, INSTRUMENTS, now_us
from .signals import PaperEngine
from .methodology import selected_leg
from .chart_patterns import current_chart, VERSION as CHART_PATTERN_VERSION
from .live_chart import LiveChart
from .decision_context import decision_context
from .live_observation import live_observation
from .entry_assistant import EntryAssistant
from .market_analyst import MarketAnalyst, VERSION as ANALYST_VERSION
from .autonomous import AutonomousEngine, VERSION as AUTONOMOUS_VERSION
from .clock import CLOCK, check_clock
from .timeframes import VIEW_FRAMES, chart_view, aggregate, base_frame, BROKER_CALENDAR_FRAMES
from .open_interest import normalize_oi
from .instruments import packet_instrument
from .providers import BudgetClient, Packet, candle_loop, live_candle_loop, normalize, run_delta, tiingo_quotes
from .storage import Store
from .trade_flow import TradeFlow, TRADE_FRAMES
from .storage_health import StorageHealth
from .forecast import ForecastEngine
from .responsiveness import LoopWatchdog

log = logging.getLogger(__name__)


class Runtime:
    def __init__(self, path=None, offline=None):
        construction_started=time.monotonic()
        self.db_path = str(path or os.getenv("GOLD_DB", "data/observatory.sqlite3"))
        self._storage_checked_at = 0
        self.storage_health = StorageHealth(self.db_path)
        self.store = Store(self.db_path)
        self.engine = self.store.replay(MarketEngine(), bounded_live=True)
        for event in self.store.latest_depth(): self.engine.apply(event)
        self.live_chart = LiveChart()
        self.trade_flow = TradeFlow(self.store)
        self.products = {}
        self.paper = PaperEngine(self.store, tick_resolver=lambda i: self.products.get(i, {}).get("tick_size"))
        self.entry = EntryAssistant(self.store)
        self.analyst = MarketAnalyst(self.store)
        self.autonomous = AutonomousEngine(self.store)
        self.forecasts = ForecastEngine(self.store)
        from .chart_alerts import ChartAlerts
        self.chart_alerts = ChartAlerts(self.store)
        from .setup_alerts import SetupAlerts
        self.setup_alerts = SetupAlerts(self.store)
        from .telegram_alerts import TelegramAlerts
        self.telegram = TelegramAlerts(self.store,os.getenv('GOLD_TELEGRAM_CONFIG','.secrets/telegram.json'))
        self._delta_history_lock = asyncio.Lock()
        self._delta_history_next = 0
        self.clock_required = False
        self.oi = {(i,f):self.store.oi_series(f,i) for i,m in INSTRUMENTS.items() if m["capabilities"]["open_interest"] for f in FRAMES}
        self._view_cache = {}
        self._chart_pattern_cache = {}
        self._mtl_cache = {}
        self._mtl_lock = asyncio.Lock()
        self.queue: asyncio.Queue[Packet] = asyncio.Queue(maxsize=2048)
        self.broker_history_requests = asyncio.Queue(maxsize=8)
        self._broker_history_pending = {}
        self.health = {}
        self.fatal = None
        self.offline = os.getenv("GOLD_OFFLINE") == "1" if offline is None else offline
        self.token = os.getenv("TIINGO_API_KEY", "")
        self.tiingo_budget = None
        self.tasks = []
        self.revision = 0
        self._stats_cache = (0, {k: None for k in ('raw_messages', 'events', 'features', 'quality_issues')})
        self.performance = {'loop_lag_ms': 0, 'loop_lag_max_ms': 0, 'last_packet_ms': 0,
                            'slow_packets': 0, 'started_us': now_us(),
                            'startup':{**self.store.replay_info,'constructor_ms':round((time.monotonic()-construction_started)*1000,1)}}
        self.watchdog = LoopWatchdog(self.performance)
        for instrument, metadata in INSTRUMENTS.items():
            source = metadata["source"]
            frames = (*FRAMES,*BROKER_CALENDAR_FRAMES) if source=='mt5' else FRAMES
            for channel in [f"candles:{f}" for f in frames] + (["book_full", "book_rest", "trades", "trades_rest"]+[f"oi:{f}" for f in FRAMES] if source == "delta" else ["quote"]):
                self.health[(instrument, channel)] = {"received_us": None, "event_us": None, "error": None, "rejected": 0}

    def record_issue(self, source, channel, message, raw_id=None, instrument=None):
        if self.storage_block():return
        self.store.issue(source, channel, message, raw_id, instrument)

    def storage_block(self):
        """Reserve journal headroom; never conceal dropped capture as live data."""
        if self.db_path == ':memory:':return False
        if self.fatal and self.fatal.startswith('Storage paused:'):return True
        now=time.monotonic()
        if now-self._storage_checked_at<2:return False
        self._storage_checked_at=now
        try:
            free=shutil.disk_usage(Path(self.db_path).resolve().parent).free
        except OSError:
            self.fatal='Storage paused: disk availability check failed. Capture and new plans suspended; inspect storage and restart.'
            return True
        if free<512*1024*1024:
            self.fatal='Storage paused: less than 512 MB free on the database drive. Capture and new plans suspended. Free space, then restart the system.'
            return True
        return False

    def feed_error(self, source, channel, message, instrument=None):
        instrument = instrument or {"delta":"delta:PAXGUSD", "tiingo":"tiingo:XAUUSD"}.get(source)
        health = self.health.setdefault((instrument, channel), {"received_us": None, "event_us": None, "rejected": 0})
        if health.get("error") != message:
            self.record_issue(source, channel, message, instrument=instrument)
            if source == 'delta' and channel in ('trades', 'stream'):
                self.trade_flow.gap(instrument, 'Trade stream interruption')
        health["error"] = message

    def accept(self, packet):
        if self.storage_block():return
        raw_id = None if packet.channel == 'book_full' else self.store.raw(packet.source, packet.channel, packet.received_us, packet.body, packet.instrument, packet.timing)
        # Raw receipt remains durable before normalization. All event, feature,
        # footprint and paper changes for this packet then commit together.
        # Nested Store/TradeFlow context managers join this transaction.
        with self.store.db:
            self.store.db.execute('BEGIN IMMEDIATE')
            return self._accept_recorded(packet, raw_id)

    def _accept_recorded(self, packet, raw_id):
        try:
            instrument = packet_instrument(packet)
        except ValueError:
            self.record_issue(packet.source, packet.channel, "Invalid instrument routing", raw_id, packet.instrument)
            return
        health = self.health.setdefault((instrument, packet.channel), {"received_us": None, "event_us": None, "rejected": 0})
        try:
            oi_rows = normalize_oi(packet) if packet.channel.startswith("oi:") else None
            if packet.source == 'mt5':
                from .mt5_feed import normalize_snapshot
                events, forming = normalize_snapshot(packet)
                self.live_chart.seeds.update({(instrument,f):{**b,'raw_id':raw_id} for f,b in forming.items()})
                product = {**packet.body['specification'],
                    'tick_size':packet.body['specification']['trade_tick_size'],
                    'clock_status':packet.body['clock_status'], 'clock_offset_s':packet.body['clock_offset_s'],
                    'clock_residual_s':(packet.body['tick']['time_msc']*1000-packet.body['clock_offset_s']*1_000_000-packet.received_us)/1e6,
                    'quote_time_basis':'Local observation time; raw broker clock retained in journal',
                    'depth_status':packet.body['depth_status'], 'collector_version':packet.body['version'],
                    'closed_admission_delay_s':30, 'execution_feed':False,'raw_id':raw_id,'available_us':packet.received_us}
                if not packet.body.get('history_job'):
                    self.products[instrument]=product
            else:
                events = [] if oi_rows is not None else normalize(packet)
            if packet.source == 'delta' and packet.channel.startswith(('candles:', 'live_candles:')):
                self.live_chart.observe_rest(packet, raw_id)
        except (ValueError, TypeError, KeyError, IndexError) as error:
            if packet.channel == 'book_full':
                raw_id = self.store.raw(packet.source, packet.channel, packet.received_us, packet.body, packet.instrument, packet.timing)
            health["rejected"] += 1
            # Validation strings may include provider data. Select a known
            # safe reason rather than dumping the response or exception.
            reason = 'Clock ahead of receipt; check UTC health' if 'future' in str(error).lower() else 'Broker clock mapping failed' if 'clock residual' in str(error).lower() else f'Invalid {packet.channel} payload ({type(error).__name__})'
            health["error"] = reason
            self.record_issue(packet.source, packet.channel, health["error"], raw_id, instrument)
            return
        health["received_us"] = packet.received_us
        health["error"] = None
        if oi_rows:
            frame = packet.channel.split(":")[1]
            for row in oi_rows:
                if self.store.save_oi(row,raw_id):
                    items = self.oi[(instrument,frame)]
                    items[:] = sorted([x for x in items if x["start_us"]!=row["start_us"]]+[row],key=lambda x:x["start_us"])[-600:]
            health["event_us"] = max(health.get("event_us") or 0,max(x["end_us"] for x in oi_rows))
        if events:
            health["event_us"] = max(health.get("event_us") or 0, max(e.event_us for e in events))
        for event in events:
            previous_book = self.engine.latest.get((instrument,'book'))
            if isinstance(event.payload, Book) and event.payload.coverage != 'full_book_checked' and previous_book and previous_book.payload.coverage == 'full_book_checked' and packet.received_us-previous_book.received_us < 10_000_000:
                # REST remains a fallback, never replaces a fresh deeper book.
                continue
            if packet.source == 'mt5' and not packet.body.get('history_job'):
                channel = f'candles:{event.payload.timeframe}' if isinstance(event.payload,Candle) else 'quote'
                self.health[(instrument,channel)] = {'received_us':event.received_us,'event_us':event.event_us,'error':None,'rejected':0}
            self.live_chart.observe_trade(event)
            previous_end = 0
            if isinstance(event.payload, Candle):
                prior = self.engine.series.get((event.instrument, event.payload.timeframe), [])
                previous_end = prior[-1].event_us if prior else 0
            accepted = self.store.ingest_depth(event,packet,self.engine) if packet.channel == 'book_full' else self.store.ingest(event, raw_id, self.engine)
            if accepted:
                self.trade_flow.record(event)
                self.revision += 1
                if not self.offline and not self.fatal:
                    self.chart_alerts.observe(event)
                self.analyst.observe_quote(event)
                if isinstance(event.payload, Candle) and event.event_us > previous_end and not self.offline and not self.fatal:
                    self.analyst.record(event,self.engine)
                    if not self.clock_block():
                        self.paper.on_candle(event, self.engine.features[(event.instrument, event.payload.timeframe)][-1])
                        self.entry.on_candle(event, self.engine.features[(event.instrument, event.payload.timeframe)][-1])
                        self.autonomous.on_candle(event, self.engine.features[(event.instrument, event.payload.timeframe)][-1],
                            self.engine,self.products.get(event.instrument),CLOCK.status(),self.broker_blocks().get(event.instrument))
                if not self.offline and not self.fatal and not self.clock_block():
                    if getattr(self, 'trend_paper', None) and isinstance(event.payload, Book):
                        try:
                            self.trend_paper.on_book(self, event)
                            self.trend_paper.central.on_book(self, event)
                            self.trend_paper.error = None
                        except Exception:
                            self.trend_paper.error = 'Paper journal update failed'
                            log.exception('Trend paper update failed')
                    self.paper.on_quote(event)
                    self.autonomous.on_quote(event,self.engine,self.products.get(event.instrument),CLOCK.status(),self.broker_blocks().get(event.instrument))

    def clock_block(self):
        return self.clock_required and CLOCK.status()['status']!='checked'

    async def clock_checks(self):
        while True:
            await asyncio.sleep(15 if self.clock_block() else 300)
            calibration = await check_clock()
            if calibration:
                self.store.save_clock(calibration)
            else:
                self.record_issue('system','utc_clock',CLOCK.error)

    async def paper_clock(self):
        while True:
            if self.storage_block():return
            try:
                self.autonomous.tick(self.broker_blocks(),unavailable=self.offline or bool(self.fatal))
            except Exception:
                self.fatal = 'Independent decision journal failed; new plans suspended. Inspect server logs.'
                log.exception('Independent clock failed')
                return
            if not self.offline and not self.fatal and not self.clock_block():
                try:
                    self.paper.tick()
                    self.entry.tick(self.engine, blocked=self.broker_blocks())
                    self.setup_alerts.observe(self.entry,self.autonomous,self.engine)
                except Exception:
                    self.fatal = "Paper journal failed; new decisions suspended. Inspect server logs."
                    log.exception("Paper clock failed")
                    return
            await asyncio.sleep(2)

    def broker_blocks(self):
        if self.clock_block():
            return {i:'UTC clock check unavailable/expired; live entry checks suspended.' for i in INSTRUMENTS}
        data=self.health.get(('mt5:GOLD.i#','mt5_snapshot'),{})
        if data.get('error') or not data.get('received_us') or now_us()-data['received_us']>5_000_000:
            return {'mt5:GOLD.i#':'XM collector unavailable, stale or clock check failed; entry checks suspended.'}
        return {}

    async def consume(self):
        while True:
            packet = await self.queue.get()
            try:
                started = time.monotonic()
                self.accept(packet)
                elapsed = (time.monotonic() - started) * 1000
                self.performance['last_packet_ms'] = round(elapsed, 1)
                if elapsed > 1000:
                    self.performance['slow_packets'] += 1
                    log.warning('Slow capture packet %s %s %.0fms', packet.source, packet.channel, elapsed)
                if packet.source=='mt5' and packet.body.get('history_job'):
                    pending=self._broker_history_pending.pop(packet.body['history_job'],None)
                    if pending and not pending.done():
                        error=packet.body.get('history_error') or self.health.get((packet.instrument,packet.channel),{}).get('error')
                        pending.set_result({'status':'error' if error else 'loaded','message':error or 'Requested broker history received; only completed bars admitted.'})
            except Exception:
                # A broken journal must never masquerade as functioning capture.
                self.fatal = "Capture stopped: storage or processing failure. Restart after inspecting server logs."
                log.exception("Capture consumer failed")
                return
            finally:
                self.queue.task_done()

    async def request_broker_history(self, frame, cutoff, count):
        if self.offline or self.fatal or self.broker_blocks():
            return {'status':'unavailable','message':'Live broker collector unavailable; reading persisted history only.'}
        if frame not in (*FRAMES,*BROKER_CALENDAR_FRAMES) or self.broker_history_requests.full():
            return {'status':'busy','message':'Broker history queue unavailable; reading persisted history.'}
        identifier=str(uuid4())
        future=asyncio.get_running_loop().create_future()
        self._broker_history_pending[identifier]=future
        self.broker_history_requests.put_nowait({'request_id':identifier,'frame':frame,'count':min(740,count),
            'before_source_s':int(cutoff//1_000_000)+10800})
        try:
            return await asyncio.wait_for(future,20)
        except asyncio.TimeoutError:
            return {'status':'timeout','message':'Broker history request timed out. Existing history remains available; a later response may populate the archive.'}
        finally:
            self._broker_history_pending.pop(identifier,None)

    async def responsiveness(self):
        """Expose actual event-loop delay separately from provider/tunnel freshness."""
        while True:
            started = time.monotonic()
            self.watchdog.beat()
            await asyncio.sleep(1)
            lag = round(max(0, time.monotonic() - started - 1) * 1000, 1)
            self.performance['loop_lag_ms'] = lag
            self.performance['loop_lag_max_ms'] = max(lag, self.performance['loop_lag_max_ms'])
            if lag > 2000:
                log.warning('Live event loop delayed %.0fms; queue=%s', lag, self.queue.qsize())
            if lag > 30_000 and hasattr(self.client, 'resume'):
                await self.client.resume()
            if hasattr(self.client, 'snapshot'):
                self.performance['market_http'] = self.client.snapshot()

    async def archive_statistics(self):
        # Indexed maintained counters avoid periodic whole-archive I/O, even
        # from a background reader, on machines with little spare memory.
        while True:
            try:
                value = self.store.stats() if self.db_path == ':memory:' else await asyncio.to_thread(Store.read_stats, self.db_path)
                self._stats_cache = (now_us(), value)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception('Archive statistics unavailable; live capture continues')
            await asyncio.sleep(300)

    async def save_projection(self):
        if self.offline or self.fatal or self.db_path==':memory:':return
        from .projection_checkpoint import freeze, encode
        marker=self.store.checkpoint_marker()
        if not marker:return
        snapshot=freeze(self.engine)
        encoded=await asyncio.to_thread(encode,snapshot)
        if self.store.save_checkpoint(marker,encoded):
            self.performance['checkpoint']={'through_seq':marker[0],'created_us':now_us(),'compressed_bytes':len(encoded[0])}

    async def projection_checkpoints(self):
        await asyncio.sleep(20)
        while True:
            try:await self.save_projection()
            except asyncio.CancelledError:raise
            except Exception:log.exception('Projection checkpoint unavailable; journal remains authoritative')
            await asyncio.sleep(120)

    async def raw_archive_maintenance(self):
        """Bounded cold-body compression, yielding to the capture queue."""
        if self.offline or self.db_path==':memory:' or os.getenv('GOLD_RAW_ARCHIVE','1')!='1':return
        from .raw_archive import prepare_file, commit
        await asyncio.sleep(45)
        while True:
            try:
                if not self.fatal and self.queue.qsize()<8 and shutil.disk_usage(Path(self.db_path).resolve().parent).free>2*1024**3:
                    chunk=await asyncio.to_thread(prepare_file,self.db_path,now_us()-7*86400_000_000,512,
                                                 os.getenv('GOLD_RAW_BACKUPS','backups/raw-body-recovery'))
                    commit(self.store.db,chunk)
                    self.performance['raw_archive']=dict(self.store.db.execute('SELECT cursor,blocks,rows,saved_bytes FROM raw_archive_progress WHERE id=1').fetchone())
            except asyncio.CancelledError:raise
            except Exception:log.exception('Raw cold-archive maintenance deferred; original bodies remain readable')
            await asyncio.sleep(15)

    async def start(self):
        if not self.offline:
            self.clock_required = True
            calibration = await check_clock()
            if calibration:
                self.store.save_clock(calibration)
            else:
                self.record_issue('system','utc_clock',CLOCK.error)
        from .market_http import MarketHTTP
        self.client = MarketHTTP()
        if not self.offline:self.watchdog.start()
        self.tasks = [asyncio.create_task(self.consume()), asyncio.create_task(self.paper_clock())]
        self.tasks.extend([asyncio.create_task(self.responsiveness()), asyncio.create_task(self.archive_statistics())])
        self.tasks.append(asyncio.create_task(self.projection_checkpoints()))
        self.tasks.append(asyncio.create_task(self.raw_archive_maintenance()))
        if not self.offline:
            from .economic_calendar import maintain as maintain_calendar
            self.tasks.append(asyncio.create_task(maintain_calendar()))
            from .market_news import maintain as maintain_news
            self.tasks.append(asyncio.create_task(maintain_news()))
            self.tasks.append(asyncio.create_task(self.forecasts.run(self)))
            from .interval_history import maintain as maintain_forecast_history
            self.tasks.append(asyncio.create_task(maintain_forecast_history(self.forecasts.intervals,self)))
            self.tasks.append(asyncio.create_task(self.telegram.run()))
            self.tasks.append(asyncio.create_task(self.clock_checks()))
            self.tasks.append(asyncio.create_task(live_candle_loop(self, self.client)))
            self.tasks.extend(asyncio.create_task(run_delta(self, self.client, i)) for i,m in INSTRUMENTS.items() if m["source"]=="delta")
            from .mt5_feed import run_mt5
            self.tasks.append(asyncio.create_task(run_mt5(self)))
            if self.token:
                budget = BudgetClient(self.client)
                self.tiingo_budget = budget
                self.tasks.append(asyncio.create_task(tiingo_quotes(self, budget, self.token)))
                self.tasks.extend(asyncio.create_task(candle_loop(self, budget, "tiingo", f, self.token)) for f in FRAMES)

    async def stop(self):
        self.watchdog.stop()
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        try:await self.save_projection()
        except Exception:log.exception('Final projection checkpoint failed; journal recovery remains available')
        await self.client.aclose()
        if getattr(self, "trend_paper", None):
            self.trend_paper.db.close()
        self.store.close()

    def health_snapshot(self, now):
        rows = []
        for (instrument, channel), data in self.health.items():
            source = INSTRUMENTS[instrument]["source"]
            data = dict(data)
            if source == "tiingo" and self.tiingo_budget and self.tiingo_budget.blocked_until > time.monotonic():
                data["error"] = "Tiingo account-wide hourly quota cooldown; all channels paused"
            receipt_age = (now - data["received_us"]) / 1e6 if data["received_us"] else None
            event_age = (now - data["event_us"]) / 1e6 if data["event_us"] else None
            threshold = (VIEW_FRAMES[channel.split(':')[1]][0] or 31*86400)+120 if channel.startswith(("candles:","oi:")) else 10 if channel=='book_full' else 45
            transport_threshold = 180 if channel.startswith(("candles:","oi:")) else 10 if channel=='book_full' else 45
            status = "ok"
            if self.offline:
                status = "offline"
            elif source == "tiingo" and not self.token:
                status = "not_configured"
            elif data.get("error"):
                status = "error"
            elif receipt_age is None:
                status = "waiting"
            elif event_age is None or event_age > threshold or receipt_age > transport_threshold:
                status = "stale"
            if source=='mt5' and channel.startswith('candles:') and status=='stale' and not self.fatal:
                seed=self.live_chart.seeds.get((instrument,channel.split(':')[1]))
                collector=self.health.get((instrument,'mt5_snapshot'),{})
                if (seed and seed['start_us']<=now<seed['end_us'] and
                    0<=now-seed['received_us']<=10e6 and collector.get('received_us') and
                    0<=now-collector['received_us']<=5e6 and not collector.get('error')):
                    status='older_closed_history'
                    data['note']='Fresh forming interval; last completed interval is older. Session closure or missing history may explain the gap; entry confirmation remains gated.'
            rows.append({"instrument": instrument, "source": source, "channel": channel, **data, "status": status, "receipt_age_s": receipt_age, "event_age_s": event_age})
        return rows

    def snapshot_live(self, instrument, frame):
        if frame in TRADE_FRAMES:
            return self.captured_live(instrument, frame)
        now = now_us()
        result = self.live_chart.snapshot(self.engine, instrument, frame, now, self.offline or bool(self.fatal))
        event = self.engine.latest.get((instrument, 'book')) or self.engine.latest.get((instrument, 'quote'))
        result['quote'] = ({'bid': event.payload.bids[0].price, 'ask': event.payload.asks[0].price,
            'event_us': event.event_us, 'received_us': event.received_us} if isinstance(event.payload, Book) else
            {**event.payload.model_dump(), 'event_us': event.event_us, 'received_us': event.received_us}) if event else None
        result['fatal'] = self.fatal
        base = base_frame(instrument,frame)
        if frame!=base and (frame.endswith('M') or frame=='1w'):
            # Chart-only developing calendar summary. Confirmations below still
            # use the original strict, complete-interval projection.
            result['chart_base_forming']=self.live_chart.snapshot(self.engine,instrument,base,now,self.offline or bool(self.fatal)).get('forming')
        source = self.engine.series.get((instrument, base), [])
        cache_key = self.engine.series_versions.get((instrument, base), 0)
        cached = self._view_cache.get((instrument, frame))
        if cached is None or cached[0] != cache_key:
            cached = (cache_key, chart_view(self.engine, instrument, frame))
            self._view_cache[(instrument, frame)] = cached
        result['inspector'] = live_observation(self.engine, instrument, frame, result, cached[1][0])
        blocked = 'Offline archive; live analysis suspended.' if self.offline else self.fatal or self.broker_blocks().get(instrument)
        horizon_live={f:self.live_chart.snapshot(self.engine,instrument,f,now,bool(blocked)) for f in FRAMES}
        result['analysis'] = self.analyst.snapshot(self.engine,instrument,frame,cached[1][0],result,now,blocked,horizon_live)
        result['entry_assistant'] = self.entry.snapshot(instrument, bool(blocked), self.engine,
            lambda f:self.live_chart.snapshot(self.engine,instrument,f,now,bool(blocked)),include_history=False)
        result['clock'] = CLOCK.status()
        result['autonomous'] = self.autonomous.snapshot(self.engine,instrument,now,blocked,
            lambda f:self.live_chart.snapshot(self.engine,instrument,f,now,bool(blocked)),self.products.get(instrument,{}))
        return result

    def flow_snapshot(self, instrument, frame, before=0, limit=120):
        return self.trade_flow.snapshot(instrument, frame,
            self.products.get(instrument,{}).get('tick_size') or (.5 if instrument=='delta:BTCUSD' else .1),
            before, limit)

    def captured_live(self, instrument, frame, flow=None):
        result = self.snapshot_live(instrument, '1m')
        flow = flow or self.flow_snapshot(instrument, frame, limit=600)
        forming = next((b for b in reversed(flow['bars']) if not b['complete']), None)
        now = result['server_us']
        last = flow['last_receipt_us']
        result.update(timeframe=frame, forming=forming, flow=flow,
            captured_bars=[b for b in flow['bars'] if b['complete']],
            rest_age_s=(now-last)/1e6 if last else None,
            period={'start_us':forming['start_us'],'end_us':forming['end_us']} if forming else None,
            analysis_frame='1m')
        c=forming
        span=c['high']-c['low'] if c else 0
        result['inspector']={'progress':None if frame.endswith('t') or not c else (now-c['start_us'])/(c['end_us']-c['start_us']),
            'remaining_s':None if frame.endswith('t') or not c else max(0,(c['end_us']-now)/1e6),
            'observation':{'patterns':[], 'range':span if c else None,
                'body_ratio':abs(c['close']-c['open'])/span if span else None,
                'close_location':(c['close']-c['low'])/span if span else None,
                'upper_wick':c['high']-max(c['open'],c['close']) if c else None,
                'lower_wick':min(c['open'],c['close'])-c['low'] if c else None,
                'open_return_bps':(c['close']/c['open']-1)*10000 if c else None,
                'volume_baseline_note':flow['note']}}
        return result

    def snapshot(self, instrument, frame):
        if frame in TRADE_FRAMES:
            result = self.snapshot(instrument, '1m')
            flow = self.flow_snapshot(instrument, frame, limit=600)
            result.update(timeframe=frame, candles=[b for b in flow['bars'] if b['complete']],
                features=[], latest=None, methodology=None, chart_patterns=None, open_interest=[],
                view={'derived':False, 'base':'captured trades', 'note':flow['note']},
                flow=flow, analysis_frame='1m', live=self.captured_live(instrument,frame,flow))
            return result
        now = now_us()
        key = (instrument, frame)
        base = base_frame(instrument,frame)
        source_bars = self.engine.series.get((instrument,base),[])
        cache_key = self.engine.series_versions.get((instrument, base), 0)
        cached = self._view_cache.get(key)
        if cached is None or cached[0]!=cache_key:
            cached = (cache_key,chart_view(self.engine,instrument,frame))
            self._view_cache[key] = cached
        bars,fs,coverage = cached[1]
        pattern_key = cache_key
        patterns = self._chart_pattern_cache.get(key)
        if patterns is None or patterns[0] != pattern_key:
            patterns = (pattern_key, current_chart(bars, instrument, frame))
            self._chart_pattern_cache[key] = patterns
        oi_rows,oi_omitted = aggregate(self.oi.get((instrument,base),[]),frame)
        last = bars[-1].payload if bars else None
        levels = [l for l in self.store.levels() if l["instrument"] == instrument and l["status"] == "active"]
        for level in levels:
            level["distance_to_zone"] = None if last is None else last.close - level["upper"] if last.close > level["upper"] else last.close - level["lower"] if last.close < level["lower"] else 0
            level["context_basis"] = "latest closed candle; manually supplied, unvalidated"
        horizon = {}
        for name, frames in {"scalp": ["1m", "5m"], "intraday": ["15m", "1h"], "swing": ["4h", "1d"]}.items():
            horizon[name] = [{"timeframe": f, "feature": (self.engine.features.get((instrument, f)) or [None])[-1]} for f in frames]
        book_event = self.engine.latest.get((instrument, "book"))
        book = None
        if book_event:
            p: Book = book_event.payload
            bid_depth, ask_depth = sum(x.size for x in p.bids[:5]), sum(x.size for x in p.asks[:5])
            book = {**p.model_dump(), "event_us": book_event.event_us, "received_us": book_event.received_us,
                    "age_s": (now - book_event.event_us) / 1e6, "receipt_age_s": (now - book_event.received_us) / 1e6,
                    "spread": p.asks[0].price - p.bids[0].price,
                    "top5_imbalance": (bid_depth - ask_depth) / (bid_depth + ask_depth),
                    "bid_depth5": bid_depth, "ask_depth5": ask_depth, "source": instrument}
            if p.coverage == 'full_book_checked':
                midpoint=(p.bids[0].price+p.asks[0].price)/2
                book.update(bids=[x.model_dump() for x in p.bids if x.price>=midpoint*.98],
                            asks=[x.model_dump() for x in p.asks if x.price<=midpoint*1.02],
                            total_bid_levels=len(p.bids),total_ask_levels=len(p.asks),
                            display_window_bps=200,display_price_min=midpoint*.98,display_price_max=midpoint*1.02)
        quote_event = self.engine.latest.get((instrument, "quote"))
        quote = {**quote_event.payload.model_dump(), "event_us": quote_event.event_us, "received_us": quote_event.received_us} if quote_event else None
        if book_event:
            quote = {"bid": book_event.payload.bids[0].price, "ask": book_event.payload.asks[0].price,
                     "event_us": book_event.event_us, "received_us": book_event.received_us}
        drawings = [d for d in self.store.drawings() if d["instrument"] == instrument and d["status"] == "active"]
        leg = next((d for d in drawings if d["kind"] == "leg"), None)
        cached = self._mtl_cache.get((leg['id'],leg['created_us'])) if leg else None
        methodology = cached[1] if cached else selected_leg(self.engine, instrument, leg) if leg else None
        trades = [e.model_dump() for e in self.engine.trades.get(instrument, [])[-25:]][::-1]
        trade_coverage = "Unsequenced live receipts only. Reconnect gaps and duplicate deliveries may exist; no cumulative delta is calculated."
        if not INSTRUMENTS[instrument]["capabilities"]["trades"]:
            trade_coverage = "Trade activity is unavailable for this feed. No substitute market is displayed."
        trade_snapshot = self.engine.latest.get((instrument, "trade_snapshot"))
        if trade_snapshot and (not trades or trade_snapshot.event_us > trades[0]["event_us"]):
            trades = [{**t.model_dump(), "received_us": trade_snapshot.received_us} for t in trade_snapshot.payload.trades[-25:]][::-1]
            trade_coverage = "Recent REST sample, not a complete tape. Displayed rows are not merged into live trade totals. Aggressor follows provider-reported roles."
        # COUNT(*) on the high-frequency journal is cached to avoid scanning it
        # on every browser refresh as capture grows.
        feeds = self.health_snapshot(now)
        selected_health = next((h for h in feeds if h["instrument"]==instrument and h["channel"]==f"candles:{base}"),None)
        shift = 10_800_000_000 if INSTRUMENTS[instrument]['source']=='mt5' else 0
        day_start=(now+shift)//86_400_000_000*86_400_000_000-shift
        daily=next((e for e in reversed(self.engine.series.get((instrument,'1d'),[])) if e.event_us==day_start),None)
        return {
            "server_us": now, "revision": self.revision, "instrument": instrument, "metadata": INSTRUMENTS[instrument], "instruments": list(INSTRUMENTS.values()),
            "timeframe": frame, "offline": self.offline, "fatal": self.fatal,
            "timeframes":list(VIEW_FRAMES),"view":coverage,"selected_health":selected_health,
            "daily_reference":{**daily.payload.model_dump(),"available_us":daily.received_us} if daily else None,
            "open_interest":oi_rows[-600:],"oi_omitted_intervals":oi_omitted,
            "oi_health":next((h for h in feeds if h["instrument"]==instrument and h["channel"]==f"oi:{base}"),None),
            "candles": [e.payload.model_dump() for e in bars[-600:]], "features": fs[-600:],
            "latest": fs[-1] if fs else None, "quote": quote, "horizons": horizon,
            "live": self.snapshot_live(instrument, frame),
            "decision_context": decision_context(instrument, frame, bars, fs[-1] if fs else None, oi_rows, quote, now),
            "book": book, "trades": trades, "trade_coverage": trade_coverage,
            "levels": levels, "health": self.health_snapshot(now), "capture": self._stats_cache[1],
            "storage": self.storage_health.snapshot(),
            "performance": self.performance, "capture_counted_us": self._stats_cache[0],
            "drawings": drawings, "methodology": methodology, "chart_patterns": patterns[1], "paper": self.paper.snapshot(instrument),
            "entry_assistant": self.entry.snapshot(instrument, self.offline or bool(self.fatal) or instrument in self.broker_blocks(), self.engine,
                lambda f:self.live_chart.snapshot(self.engine,instrument,f,now,self.offline or bool(self.fatal))),
            "issues": self.store.recent_issues(), "queue_depth": self.queue.qsize(), "product": self.products.get(instrument),
            "clock":CLOCK.status(),
            "versions": {"features": FEATURE_VERSION, "detectors": DETECTOR_VERSION, "chart_patterns": CHART_PATTERN_VERSION, "analyst":ANALYST_VERSION,"autonomous":AUTONOMOUS_VERSION,"schema": 6},
        }
