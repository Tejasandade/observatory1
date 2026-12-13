"""Local demo-only MT5 adapter. No order methods, no credentials in packets.

Source clock mapping is explicit and estimated, never silently advertised as
verified UTC. Quotes use local observation time; original clocks remain in raw
packets. Closed bars require a later broker bar AND a 30s admission delay.
"""
import asyncio
import json
import os
from pathlib import Path
import sys

from .models import Candle, Event, Quote, FRAMES
from .timeframes import broker_bounds, BROKER_CALENDAR_FRAMES

MARKET = 'mt5:GOLD.i#'
VERSION = 'xm-demo-collector-v3'
CLOSE_DELAY_US = 30_000_000


def normalize_snapshot(packet):
    body = packet.body
    if body.get('symbol') != 'GOLD.i#' or body.get('server') != 'XMGlobal-MT5 9' or not body.get('demo_verified'):
        raise ValueError('Unverified broker identity')
    offset = int(body['clock_offset_s'])
    if offset != 10800:
        raise ValueError('Unexpected clock mapping; reverify this adapter')
    tick = body['tick']
    history_job = bool(body.get('history_job'))
    if not history_job and abs(int(tick['time_msc'])*1000 - offset*1_000_000 - packet.received_us) > 15_000_000:
        raise ValueError('Broker clock residual exceeds 15s; observations quarantined')
    # The isolated worker records the unadjusted Windows observation clock.
    # Translate with this packet's recorded UTC correction; preserve raw body.
    host_correction = packet.received_us-int(body.get('received_us',packet.received_us))
    observed = int(body['quote_observed_us'])+host_correction
    if 'received_mono_ns' in body and 'quote_observed_mono_ns' in body:
        elapsed = int(body['received_mono_ns'])-int(body['quote_observed_mono_ns'])
        if elapsed < 0:
            raise ValueError('Invalid monotonic quote observation time')
        observed = packet.received_us-elapsed//1000
    if observed > packet.received_us or observed <= 0:
        raise ValueError('Invalid quote observation time')
    events = [] if history_job else [Event(instrument=MARKET, event_us=observed, received_us=packet.received_us,
                    channel='mt5_receipt_quote', payload=Quote(bid=tick['bid'], ask=tick['ask']))]
    forming = {}
    for frame, rows in body['bars'].items():
        if frame not in (*FRAMES,*BROKER_CALENDAR_FRAMES) or not rows:
            continue
        latest = max(int(r['time']) for r in rows)
        for row in sorted(rows, key=lambda r:r['time']):
            start = (int(row['time'])-offset)*1_000_000
            end = (broker_bounds(start+offset*1_000_000,frame)[1]-offset*1_000_000
                   if frame in BROKER_CALENDAR_FRAMES else start+FRAMES[frame]*1_000_000)
            kwargs = dict(timeframe=frame, start_us=start, end_us=end, open=row['open'],
                          high=row['high'], low=row['low'], close=row['close'],
                          volume=row['tick_volume'], volume_unit='ticks', price_basis='broker_bid',
                          interval_basis='broker_session_estimate', clock_offset_s=offset)
            if int(row['time']) == latest and not history_job:
                forming[frame] = {**Candle(**kwargs, complete=False).model_dump(),
                    'received_us':packet.received_us, 'rest_received_us':packet.received_us,
                    'last_trade_us':None, 'raw_start_s':int(row['time']),
                    'basis':'XM broker Bid OHLC; estimated broker-session clock mapping',
                    'volume_basis':'XM Broker Tick Volume from MT5; quote updates, not executed volume'}
            elif end <= packet.received_us-CLOSE_DELAY_US:
                events.append(Event(instrument=MARKET, event_us=end, received_us=packet.received_us,
                    channel=f'candles:{frame}', historical=packet.historical,
                    payload=Candle(**kwargs, complete=True)))
    return events, forming


async def run_mt5(runtime):
    config = Path(os.getenv('GOLD_MT5_CONFIG', '.secrets/mt5-demo.json')).resolve()
    if not config.is_file():
        runtime.feed_error('mt5', 'mt5_snapshot', 'Local demo collector not configured', MARKET)
        return
    worker = Path(__file__).resolve().parents[1] / 'scripts' / 'mt5_demo_collector.py'
    from .providers import Packet
    async def send_commands(process):
        while True:
            request=await runtime.broker_history_requests.get()
            process.stdin.write((json.dumps(request,separators=(',',':'))+'\n').encode())
            await process.stdin.drain()
            runtime.broker_history_requests.task_done()
    while True:
        process = commands = None
        try:
            process = await asyncio.create_subprocess_exec(sys.executable, '-u', str(worker), str(config),
                stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=2_000_000)
            commands=asyncio.create_task(send_commands(process))
            while True:
                line = await asyncio.wait_for(process.stdout.readline(), timeout=30)
                if not line:
                    raise RuntimeError('Collector stopped')
                body = json.loads(line)
                if body.get('error'):
                    runtime.feed_error('mt5', 'mt5_snapshot', body['error'], MARKET)
                    continue
                from .models import now_us
                import time
                host_receipt = int(body['received_us'])
                corrected_receipt = (now_us()-(time.perf_counter_ns()-int(body['received_mono_ns']))//1000
                                     if 'received_mono_ns' in body else host_receipt+now_us()-time.time_ns()//1000)
                packet = Packet('mt5', 'mt5_history' if body.get('history_job') else 'mt5_snapshot', body, corrected_receipt,
                                historical=bool(body['bootstrap']), instrument=MARKET)
                packet.timing['host_received_us'] = host_receipt
                await runtime.queue.put(packet)
        except asyncio.CancelledError:
            raise
        except Exception:
            runtime.feed_error('mt5', 'mt5_snapshot', 'Local collector disconnected; retrying in 5s', MARKET)
        finally:
            if commands:
                commands.cancel()
                await asyncio.gather(commands,return_exceptions=True)
            if process and process.returncode is None:
                process.kill()
                await process.wait()
        await asyncio.sleep(5)
