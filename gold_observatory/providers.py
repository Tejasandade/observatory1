"""Read-only adapters. Only public market-data GETs and public subscriptions.

REST candles are authoritative here: the new Delta WS candle example lacks an
explicit interval start, so it is deliberately not used to finalize bars.
"""
from __future__ import annotations

import asyncio
import json
import random
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
import websockets

from .instruments import INSTRUMENTS, packet_instrument
from .models import Book, Candle, Event, FRAMES, Quote, Trade, TradeSnapshot, iso_us, now_us

DELTA_REST = "https://api.india.delta.exchange/v2"
DELTA_WS = "wss://public-socket.india.delta.exchange"
TIINGO_REST = "https://api.tiingo.com/tiingo/fx/xauusd"


class BudgetClient:
    """One shared Tiingo budget; 40 requests/hour by default, no startup burst.

    Entitlements are unknown. Raise only after checking the account's allocation.
    A 429 blocks all Tiingo channels for an hour, instead of multiplying retries.
    """
    def __init__(self, client):
        self.client = client
        self.lock = asyncio.Lock()
        self.next_at = 0.0
        self.blocked_until = 0.0
        self.interval = 3600 / max(1, min(3600, float(os.getenv("TIINGO_REQUESTS_PER_HOUR", "40"))))

    async def get(self, *args, **kwargs):
        async with self.lock:
            await asyncio.sleep(max(0, self.next_at - time.monotonic()))
            self.next_at = time.monotonic() + self.interval
            response = await self.client.get(*args, **kwargs)
            if response.status_code == 429:
                self.next_at = time.monotonic() + 3600
                self.blocked_until = self.next_at
                raise FeedError("Tiingo hourly allocation exhausted; all Tiingo requests paused for one hour", 3600)
            return response


@dataclass
class Packet:
    source: str
    channel: str
    body: object
    received_us: int
    historical: bool = False
    instrument: str | None = None
    timing: dict | None = None

    def __post_init__(self):
        if self.timing is None:
            from .clock import packet_timing
            self.timing = packet_timing(self.received_us)


def normalize(packet: Packet) -> list[Event]:
    source, channel, body, received = packet.source, packet.channel, packet.body, packet.received_us
    instrument = packet_instrument(packet)
    symbol = INSTRUMENTS[instrument]["symbol"]

    def wrap(payload, timestamp, native_id=None):
        return Event(instrument=instrument, event_us=timestamp, received_us=received, channel=channel, historical=packet.historical, native_id=native_id, payload=payload)

    if channel.startswith(("candles:", "live_candles:")):
        frame = channel.split(":")[1]
        duration = FRAMES[frame] * 1_000_000
        rows = body["result"] if source == "delta" else body
        if not isinstance(rows, list):
            raise ValueError("Candle result is not a list")
        events = []
        for r in rows:
            if r.get("symbol", symbol) != symbol:
                raise ValueError("Unexpected candle symbol")
            if source == "tiingo" and r.get("ticker", symbol).upper() != symbol:
                raise ValueError("Unexpected Tiingo instrument")
            start = int(r["time"]) * 1_000_000 if source == "delta" else iso_us(r["date"])
            end = start + duration
            # Delay research finalization 5 seconds; open bars never enter events.
            if end > received - 5_000_000:
                continue
            payload = Candle(timeframe=frame, start_us=start, end_us=end,
                             open=r["open"], high=r["high"], low=r["low"], close=r["close"],
                             volume=r.get("volume") if source == "delta" else None,
                             volume_unit="contracts" if source == "delta" and r.get("volume") is not None else None,
                             complete=True, price_basis="venue_trades" if source == "delta" else "reference_ohlc")
            events.append(wrap(payload, end))
        return sorted(events, key=lambda e: e.event_us)
    if source == "delta" and channel == "book_rest":
        r = body["result"]
        if r["symbol"] != symbol:
            raise ValueError("Unexpected Delta symbol")
        book = Book(bids=[{"price": x["price"], "size": x["size"]} for x in r["buy"]],
                    asks=[{"price": x["price"], "size": x["size"]} for x in r["sell"]], coverage="rest_snapshot")
        return [wrap(book, int(r["last_updated_at"]))]
    if source == 'delta' and channel == 'book_full':
        if body['sy'] != symbol or body['type'] != 'book_full':
            raise ValueError('Unexpected full-book routing')
        book = Book(bids=[dict(price=p, size=s) for p,s in body['b']],
                    asks=[dict(price=p, size=s) for p,s in body['a']],
                    coverage='full_book_checked', sequence=body['seq'], checksum=body['cs'])
        return [wrap(book, int(body['ts']))]
    if source == "delta" and channel == "trades_rest":
        rows = body["result"]
        if isinstance(rows, dict):
            rows = rows["trades"]
        trades = []
        for row in rows:
            if row.get("symbol", symbol) != symbol:
                raise ValueError("Unexpected trade symbol")
            roles = (row.get("buyer_role"), row.get("seller_role"))
            side = "buy" if roles == ("taker", "maker") else "sell" if roles == ("maker", "taker") else row.get("side", "unknown")
            trades.append({"event_us": int(row["timestamp"]), "payload": Trade(price=row["price"], size=row["size"], side=side)})
        if not trades:
            return []
        trades.sort(key=lambda t: t["event_us"])
        return [wrap(TradeSnapshot(trades=trades), trades[-1]["event_us"])]
    if source == "delta" and channel in ("ob_l2", "trades"):
        if body["sy"] != symbol:
            raise ValueError("Unexpected Delta symbol")
        if channel == "ob_l2":
            book = Book(bids=[{"price": p, "size": s} for p, s in body["b"]],
                        asks=[{"price": p, "size": s} for p, s in body["a"]], coverage="top_15_snapshot")
            return [wrap(book, int(body["lts"]))]
        side = {"t": "buy", "m": "sell"}.get(body.get("r"), "unknown")
        return [wrap(Trade(price=body["p"], size=body["s"], side=side), int(body["t"]))]
    if source == "tiingo" and channel == "quote":
        if not isinstance(body, list) or len(body) != 1 or body[0]["ticker"].upper() != symbol:
            raise ValueError("Missing or unexpected Tiingo XAUUSD quote")
        r = body[0]
        return [wrap(Quote(bid=r["bidPrice"], ask=r["askPrice"]), iso_us(r["quoteTimestamp"]))]
    return []


class FeedError(Exception):
    def __init__(self, message, delay=5):
        super().__init__(message)
        self.delay = delay


async def get_json(client, url, params=None, headers=None):
    response = await client.get(url, params=params, headers=headers)
    if response.status_code == 429:
        try:
            delay = max(float(response.headers.get("Retry-After", "5")), float(response.headers.get("X-RATE-LIMIT-RESET", "0")) / 1000)
        except ValueError:
            delay = 60
        raise FeedError("Provider rate limit; waiting before retry", min(max(delay, 5), 600))
    if response.status_code in (401, 403):
        raise FeedError(f"HTTP {response.status_code}: check entitlement, credentials or provider access", 300)
    if response.status_code != 200:
        raise FeedError(f"Market-data endpoint returned HTTP {response.status_code}")
    body = response.json()
    if isinstance(body, dict) and body.get("success") is False:
        raise FeedError("Provider returned an unsuccessful market-data response")
    return body


async def candle_loop(runtime, client, source, frame, token=None, instrument=None):
    instrument = instrument or {"delta":"delta:PAXGUSD", "tiingo":"tiingo:XAUUSD"}[source]
    symbol = INSTRUMENTS[instrument]["symbol"]
    initialized = False
    failures = 0
    channel = f"candles:{frame}"
    duration = FRAMES[frame]
    while True:
        try:
            end = now_us() // 1_000_000
            # Bounded startup, overlap catches recent provider revisions. After an
            # outage request a full window again instead of silently skipping it.
            health = runtime.health.get((instrument, channel), {})
            last_event = health.get('event_us')
            missed_window = last_event is not None and end*1_000_000-last_event > duration*4*1_000_000
            backfill = not initialized or failures > 0 or bool(health.get("error")) or missed_window
            count = (600 if source == 'delta' else 360) if backfill else 4
            start = end - duration * count
            if source == "tiingo" and backfill:
                start = end - max(duration * count, 4 * 86400)
            if source == "delta":
                body = await get_json(client, f"{DELTA_REST}/history/candles", {"symbol": symbol, "resolution": frame, "start": start, "end": end})
            else:
                freq = {"1m": "1min", "5m": "5min", "15m": "15min", "1h": "1hour", "4h": "4hour", "1d": "1day"}[frame]
                body = await get_json(client, f"{TIINGO_REST}/prices", {"startDate": datetime.fromtimestamp(start, timezone.utc).isoformat(), "resampleFreq": freq}, {"Authorization": f"Token {token}"})
            await runtime.queue.put(Packet(source, channel, body, now_us(), historical=backfill, instrument=instrument))
            initialized, failures = True, 0
            if source == 'delta':
                # Wake just after the next close grace period, even without a UI.
                clock = now_us()/1_000_000
                await asyncio.sleep(min(60, max(2, (int(clock)//duration+1)*duration+5-clock)))
            else:
                # XM is primary live gold. Tiingo is a slow independent
                # reference: don't enqueue seven aggressive loops against a
                # shared 40/hour budget and starve its quote observations.
                await asyncio.sleep({'1m':300,'5m':600,'15m':1800,'1h':3600,'4h':7200,'1d':21600}[frame])
        except asyncio.CancelledError:
            raise
        except Exception as error:
            failures += 1
            runtime.feed_error(source, channel, safe_error(error), instrument)
            await asyncio.sleep(max(getattr(error, "delay", 0), min(120, 2 ** min(failures, 7))) + random.random())


async def live_candle_loop(runtime, client):
    """Bounded fast reconciliation only for views with a recent SSE subscriber.

    Native capture continues independently. No undocumented WS timestamp is used
    as an OHLC interval start, and no unsequenced trade volume is accumulated.
    """
    next_at = {}
    async def read(instrument, frame):
        try:
            end = now_us()//1_000_000
            body = await get_json(client, f'{DELTA_REST}/history/candles',
                {'symbol':INSTRUMENTS[instrument]['symbol'], 'resolution':frame,
                 'start':end-FRAMES[frame]*3, 'end':end})
            await runtime.queue.put(Packet('delta', f'live_candles:{frame}', body, now_us(), instrument=instrument))
            next_at[(instrument,frame)] = time.monotonic()+2
        except asyncio.CancelledError:
            raise
        except Exception as error:
            runtime.feed_error('delta', f'live_candles:{frame}', safe_error(error), instrument)
            next_at[(instrument,frame)] = time.monotonic()+max(10,getattr(error,'delay',10))
    while True:
        keys = runtime.live_chart.wanted()
        if not runtime.fatal:
            await asyncio.gather(*(read(i,f) for i,f in keys if time.monotonic()>=next_at.get((i,f),0)))
        next_at = {k:t for k,t in next_at.items() if k in keys}
        await asyncio.sleep(.25)


def safe_error(error) -> str:
    # Never surface request URLs, authentication headers or exception reprs.
    if isinstance(error, FeedError):
        return str(error)
    from .delta_depth import DepthSyncError
    if isinstance(error, DepthSyncError):
        return str(error)  # Fixed local messages; never provider data.
    return f"{type(error).__name__}: feed unavailable; retrying"


async def delta_stream(runtime, instrument="delta:PAXGUSD", telemetry=None):
    from .flow_telemetry import observe
    symbol = INSTRUMENTS[instrument]["symbol"]
    failures = 0
    while True:
        try:
            async with websockets.connect(DELTA_WS, open_timeout=15, ping_interval=20, ping_timeout=15, max_size=2**20, max_queue=128) as socket:
                await socket.send(json.dumps({"type": "subscribe", "payload": {"channels": [{"name": "trades", "symbols": [symbol]}]}}))
                await socket.send(json.dumps({"type": "enable_heartbeat"}))
                while True:
                    message = await asyncio.wait_for(socket.recv(), timeout=45)
                    body = json.loads(message)
                    channel = body.get("type", "unknown")
                    if channel in ("error",) or body.get("error"):
                        raise FeedError("Public WebSocket rejected a subscription", 60)
                    if channel == "subscriptions" and any(c.get("error") for c in body.get("channels", [])):
                        raise FeedError("Public WebSocket rejected a channel", 60)
                    if channel == 'trades':
                        received = now_us()
                        observe(telemetry, 'trade', body, received)
                        await runtime.queue.put(Packet("delta", channel, body, received, instrument=instrument))
                        failures = 0
        except asyncio.CancelledError:
            raise
        except Exception as error:
            failures += 1
            observe(telemetry, 'gap', 'trades', 'public_trade_stream_interruption', now_us())
            for channel in ('trades',):
                runtime.feed_error("delta", channel, safe_error(error), instrument)
            runtime.record_issue("delta", "stream", "Stream interruption: trade coverage cannot be guaranteed across reconnects", instrument=instrument)
            await asyncio.sleep(max(getattr(error, "delay", 0), min(120, 2 ** min(failures, 7))) + random.random())


async def delta_depth_stream(runtime, instrument, telemetry=None):
    """Separate socket: a broken depth sequence never reconnects the trade tape."""
    from .delta_depth import DeltaDepth
    from .flow_telemetry import observe
    symbol = INSTRUMENTS[instrument]['symbol']
    failures = 0
    while True:
        book, last_sample = DeltaDepth(symbol), 0
        try:
            async with websockets.connect(DELTA_WS, open_timeout=15, ping_interval=20,
                                          ping_timeout=15, max_size=2**21, max_queue=256) as socket:
                await socket.send(json.dumps({'type':'subscribe','payload':{'channels':[{'name':'ob_updates','symbols':[symbol]}]}}))
                await socket.send(json.dumps({'type':'enable_heartbeat'}))
                while True:
                    body = json.loads(await asyncio.wait_for(socket.recv(), timeout=45))
                    if body.get('type') == 'error' or body.get('error') or body.get('action') == 'error':
                        raise FeedError('Full-depth subscription unavailable', 10)
                    if body.get('type') == 'subscriptions' and any(c.get('error') for c in body.get('channels', [])):
                        raise FeedError('Full-depth subscription rejected', 60)
                    if body.get('type') != 'ob_updates': continue
                    book.apply(body)
                    receipt = now_us()
                    if receipt-book.timestamp > 10_000_000 or book.timestamp-receipt > 5_000_000:
                        raise FeedError('Full-depth clock stale; requesting a new snapshot')
                    observe(telemetry, 'book', body, book, receipt)
                    failures = 0
                    # Check every update; publish at most once per second.
                    # Storage compresses one checked state every five seconds.
                    if receipt-last_sample >= 1_000_000:
                        await runtime.queue.put(Packet('delta','book_full',book.snapshot(),receipt,instrument=instrument))
                        last_sample = receipt
        except asyncio.CancelledError: raise
        except Exception as error:
            failures += 1
            observe(telemetry, 'gap', 'book', 'public_depth_stream_interruption', now_us())
            runtime.feed_error('delta','book_full',safe_error(error),instrument)
            await asyncio.sleep(max(getattr(error,'delay',0),min(30,2**min(failures,5)))+random.random())


async def delta_snapshot_poll(runtime, client, channel, instrument="delta:PAXGUSD"):
    """Independent, explicitly sampled REST views if WebSockets fail or are quiet."""
    symbol = INSTRUMENTS[instrument]["symbol"]
    while True:
        try:
            path = "l2orderbook" if channel == "book_rest" else "trades"
            body = await get_json(client, f"{DELTA_REST}/{path}/{symbol}", {"depth": 15} if channel == "book_rest" else None)
            await runtime.queue.put(Packet("delta", channel, body, now_us(), instrument=instrument))
            await asyncio.sleep(10 if channel == "book_rest" else 15)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            runtime.feed_error("delta", channel, safe_error(error), instrument)
            await asyncio.sleep(max(15, getattr(error, "delay", 15)))


async def tiingo_quotes(runtime, client, token):
    while True:
        try:
            body = await get_json(client, f"{TIINGO_REST}/top", headers={"Authorization": f"Token {token}"})
            await runtime.queue.put(Packet("tiingo", "quote", body, now_us(), instrument="tiingo:XAUUSD"))
            await asyncio.sleep(300)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            runtime.feed_error("tiingo", "quote", safe_error(error), "tiingo:XAUUSD")
            await asyncio.sleep(max(30, getattr(error, "delay", 30)))


async def oi_loop(runtime,client,frame,instrument="delta:PAXGUSD"):
    symbol = INSTRUMENTS[instrument]["symbol"]
    failures,initialized = 0,False
    while True:
        try:
            end = now_us()//1_000_000
            count = 360 if not initialized or failures else 4
            body = await get_json(client,f"{DELTA_REST}/history/candles",{"symbol":f"OI:{symbol}","resolution":frame,"start":end-FRAMES[frame]*count,"end":end})
            await runtime.queue.put(Packet("delta",f"oi:{frame}",body,now_us(),historical=not initialized or failures>0,instrument=instrument))
            initialized,failures = True,0
            await asyncio.sleep(30 if frame=="1m" else 120)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            failures += 1
            runtime.feed_error("delta",f"oi:{frame}",safe_error(error),instrument)
            await asyncio.sleep(max(30,getattr(error,"delay",0),min(120,2**min(failures,7))))


async def discover_delta(runtime, client, instrument="delta:PAXGUSD"):
    import math
    symbol = INSTRUMENTS[instrument]["symbol"]
    while True:
        try:
            body = await get_json(client, f"{DELTA_REST}/products/{symbol}")
            runtime.store.raw("delta", "product", now_us(), body, instrument)
            product = body["result"]
            if product["symbol"] != symbol or product["contract_type"] != "perpetual_futures" or product["state"] != "live" or product["trading_status"] != "operational":
                raise FeedError(f"{symbol} is not an operational perpetual contract", 60)
            for field in ("tick_size", "contract_value"):
                value = float(product[field])
                if not math.isfinite(value) or value <= 0:
                    raise FeedError("Invalid product tick/contract specification", 60)
            runtime.products[instrument] = {k: product.get(k) for k in ("id", "symbol", "contract_value", "contract_unit_currency", "contract_type", "tick_size", "launch_time")}
            runtime.health.pop((instrument, "product"), None)
            return
        except asyncio.CancelledError:
            raise
        except Exception as error:
            runtime.feed_error("delta", "product", safe_error(error), instrument)
            await asyncio.sleep(max(30, getattr(error, "delay", 30)))


async def run_delta(runtime, client, instrument="delta:PAXGUSD"):
    await discover_delta(runtime, client, instrument)
    telemetry = None
    if instrument == 'delta:PAXGUSD' and runtime.db_path != ':memory:' and os.getenv('GOLD_FLOW_TELEMETRY', '1') == '1':
        from pathlib import Path
        from .flow_telemetry import create_recorder
        telemetry = create_recorder(Path(runtime.db_path).resolve().parent/'flow-telemetry', instrument)
    tasks = [asyncio.create_task(candle_loop(runtime, client, "delta", frame, instrument=instrument)) for frame in FRAMES]
    tasks += [asyncio.create_task(delta_stream(runtime, instrument, telemetry))]
    tasks += [asyncio.create_task(delta_depth_stream(runtime, instrument, telemetry))]
    if telemetry is not None:
        tasks.append(asyncio.create_task(telemetry.run()))
    tasks += [asyncio.create_task(delta_snapshot_poll(runtime, client, c, instrument)) for c in ("book_rest", "trades_rest")]
    tasks += [asyncio.create_task(oi_loop(runtime,client,frame,instrument)) for frame in FRAMES]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
