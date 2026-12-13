"""Collect a bounded sample of public BTC feeds for receipt-time alignment research."""
import argparse
import asyncio
import json
from pathlib import Path
import time

import websockets

VENUES = {
    'delta': ('wss://public-socket.india.delta.exchange',
              {'type': 'subscribe', 'payload': {'channels': [{'name': 'ob_l1', 'symbols': ['BTCUSD']}]}}),
    'coinbase': ('wss://ws-feed.exchange.coinbase.com',
                 {'type': 'subscribe', 'product_ids': ['BTC-USD'], 'channels': ['ticker', 'heartbeat']}),
}


async def capture(venue, duration, output):
    url, subscription = VENUES[venue]
    counts = {}
    error = None
    with (output / f'{venue}.jsonl').open('x', encoding='utf-8') as file:
        try:
            async with asyncio.timeout(duration):
                async with websockets.connect(url, open_timeout=10, close_timeout=2) as stream:
                    await stream.send(json.dumps(subscription))
                    async for raw in stream:
                        received_mono_ns = time.monotonic_ns()
                        received_us = time.time_ns() // 1000
                        payload = json.loads(raw)
                        kind = payload.get('type', 'unknown')
                        counts[kind] = counts.get(kind, 0) + 1
                        file.write(json.dumps({'received_us': received_us, 'received_mono_ns': received_mono_ns, 'payload': payload}) + '\n')
        except TimeoutError:
            if not counts:
                error = 'No messages before timeout'
        except (OSError, ValueError, websockets.exceptions.WebSocketException) as exc:
            error = f'{type(exc).__name__}: {exc}'
    return {'messages': counts, 'error': error}


async def main(args):
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    results = await asyncio.gather(*(capture(name, args.seconds, output) for name in VENUES))
    report = dict(zip(VENUES, results))
    (output / 'capture.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, choices=range(10, 601), default=30, metavar='10–600')
    parser.add_argument('--output', required=True)
    asyncio.run(main(parser.parse_args()))
