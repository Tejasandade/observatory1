"""Bounded public-data HTTP pools that recover after suspension or stuck sockets.

Only GET is exposed. Candle requests and other feeds have separate capacity;
authentication/rate-limit HTTP responses do not trigger transport resets.
"""
import asyncio
import logging
import time

import httpx

log = logging.getLogger(__name__)


class MarketHTTP:
    def __init__(self, factory=None, deadline=20., cooldown=30.):
        self.factory = factory or self._client
        self.deadline, self.cooldown = deadline, cooldown
        self.clients = {k: self.factory(k) for k in ('candles', 'other')}
        self.slots = {'candles': asyncio.Semaphore(6), 'other': asyncio.Semaphore(4)}
        self.lock = asyncio.Lock()
        self.failures = {'candles': 0, 'other': 0}
        self.last_reset = {'candles': float('-inf'), 'other': float('-inf')}
        self.resets = {'candles': 0, 'other': 0}
        self.closed = False

    @staticmethod
    def _client(kind):
        capacity = 6 if kind == 'candles' else 4
        return httpx.AsyncClient(timeout=httpx.Timeout(15., pool=5.),
            headers={'User-Agent':'gold-observatory/0.14', 'Accept':'application/json'},
            limits=httpx.Limits(max_connections=capacity, max_keepalive_connections=capacity,
                               keepalive_expiry=15.))

    @staticmethod
    def pool(url, kwargs):
        params = kwargs.get('params') or {}
        symbol = str(params.get('symbol', '')) if hasattr(params, 'get') else ''
        return 'candles' if '/history/candles' in str(url) and not symbol.startswith('OI:') else 'other'

    async def _close(self, client):
        try:
            await asyncio.wait_for(client.aclose(), timeout=3.)
        except asyncio.CancelledError:
            raise
        except Exception:
            # A retired pool cannot stall the new pool or expose request data.
            log.warning('Retired market-data pool close delayed')

    async def reset(self, kind, expected=None, reason='transport failures'):
        async with self.lock:
            if self.closed or (expected is not None and self.clients[kind] is not expected):
                return False
            if time.monotonic()-self.last_reset[kind] < self.cooldown:
                return False
            old = self.clients[kind]
            self.clients[kind] = self.factory(kind)
            self.last_reset[kind] = time.monotonic()
            self.failures[kind] = 0
            self.resets[kind] += 1
        log.warning('Replaced %s market-data HTTP pool: %s', kind, reason)
        await self._close(old)
        return True

    async def resume(self):
        await asyncio.gather(*(self.reset(k, reason='long event-loop pause') for k in self.clients))

    async def get(self, url, **kwargs):
        if self.closed:
            raise RuntimeError('Market-data client is closed')
        kind = self.pool(url, kwargs)
        try:
            # Cancel the current waiter, not a child acquisition task that
            # could obtain a slot just as its parent is being cancelled.
            async with asyncio.timeout(self.deadline):
                await self.slots[kind].acquire()
        except TimeoutError as exc:
            raise httpx.PoolTimeout('Market-data capacity wait expired') from exc
        client = self.clients[kind]
        try:
            try:
                # Whole-request deadline, in addition to httpx per-operation
                # timeouts. Includes a response body that never completes.
                response = await asyncio.wait_for(client.get(url, **kwargs), timeout=self.deadline)
            except TimeoutError as exc:
                raise httpx.ReadTimeout('Market-data request deadline expired') from exc
            if self.clients[kind] is client:
                self.failures[kind] = 0
            return response
        except (httpx.PoolTimeout, httpx.ReadTimeout, httpx.ConnectTimeout,
                httpx.ReadError, httpx.ConnectError, httpx.RemoteProtocolError):
            if self.clients[kind] is client:
                self.failures[kind] += 1
                if self.failures[kind] >= 2:
                    await self.reset(kind, expected=client)
            # Existing feed loops own backoff and retries. Never replay here,
            # bypass a provider cooldown, or turn an error into empty candles.
            raise
        finally:
            self.slots[kind].release()

    def snapshot(self):
        return {'pool_resets': dict(self.resets), 'consecutive_failures': dict(self.failures)}

    async def aclose(self):
        self.closed = True
        await asyncio.gather(*(self._close(c) for c in self.clients.values()))
