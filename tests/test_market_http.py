import asyncio
from types import SimpleNamespace

import httpx
import pytest

from gold_observatory.market_http import MarketHTTP
from gold_observatory.providers import candle_loop


class Client:
    def __init__(self, action=None):
        self.action=action; self.closed=False; self.calls=0

    async def get(self, url, **kwargs):
        self.calls+=1
        if self.action:return await self.action()
        return httpx.Response(200,json={'success':True})

    async def aclose(self):self.closed=True


def test_two_pool_failures_replace_only_affected_pool_and_next_read_recovers():
    async def run():
        made=[]
        async def broken():raise httpx.PoolTimeout('test')
        def factory(kind):
            c=Client(broken if kind=='candles' and not any(k=='candles' for k,_ in made) else None)
            made.append((kind,c));return c
        api=MarketHTTP(factory)
        for _ in range(2):
            with pytest.raises(httpx.PoolTimeout):await api.get('https://example.org/history/candles')
        assert (await api.get('https://example.org/history/candles')).status_code==200
        assert made[0][1].closed and not made[1][1].closed
        assert api.snapshot()['pool_resets']=={'candles':1,'other':0}
        await api.aclose()
    asyncio.run(run())


def test_whole_response_deadline_cancels_stuck_request_and_frees_capacity():
    async def run():
        cancelled=[]
        async def stuck():
            try:await asyncio.Event().wait()
            finally:cancelled.append(True)
        api=MarketHTTP(lambda kind:Client(stuck),deadline=.02,cooldown=0)
        for _ in range(2):
            with pytest.raises(httpx.ReadTimeout):await api.get('https://example.org/history/candles')
        assert len(cancelled)==2 and api.snapshot()['pool_resets']['candles']==1
        assert api.slots['candles']._value==6
        await api.aclose()
    asyncio.run(run())


def test_rate_limits_do_not_reset_pools_or_retry_requests():
    async def run():
        async def limited():return httpx.Response(429,headers={'Retry-After':'60'})
        api=MarketHTTP(lambda kind:Client(limited))
        for _ in range(3):assert (await api.get('https://example.org/history/candles')).status_code==429
        assert api.snapshot()['pool_resets']['candles']==0
        assert api.clients['candles'].calls==3
        await api.aclose()
    asyncio.run(run())


def test_resume_rotates_both_pools_once_and_old_generation_cannot_rotate_new_pool():
    async def run():
        api=MarketHTTP(lambda kind:Client());old=api.clients.copy()
        await api.resume();await api.resume()
        assert api.snapshot()['pool_resets']=={'candles':1,'other':1}
        assert all(c.closed for c in old.values())
        assert not await api.reset('candles',expected=old['candles'])
        await api.aclose()
        with pytest.raises(RuntimeError):await api.get('https://example.org')
    asyncio.run(run())


def test_candle_pool_cancellation_does_not_starve_other_feeds():
    async def run():
        async def stuck():await asyncio.Event().wait()
        api=MarketHTTP(lambda kind:Client(stuck if kind=='candles' else None))
        requests=[asyncio.create_task(api.get('https://example.org/history/candles')) for _ in range(6)]
        await asyncio.sleep(.01)
        assert (await api.get('https://example.org/history/candles',params={'symbol':'OI:BTCUSD'})).status_code==200
        assert (await api.get('https://example.org/trades/BTCUSD')).status_code==200
        for task in requests:task.cancel()
        await asyncio.gather(*requests,return_exceptions=True)
        assert api.slots['candles']._value==6 and api.failures['candles']==0
        await api.aclose()
    asyncio.run(run())


def test_resume_gap_requests_full_retained_window_not_four_latest_candles(monkeypatch):
    async def run():
        import gold_observatory.providers as module
        clock=[1_800_000_000_000_000];calls=[]
        monkeypatch.setattr(module,'now_us',lambda:clock[0])
        rt=SimpleNamespace(health={},queue=asyncio.Queue())
        class Recording:
            async def get(self,url,params=None,**kw):
                calls.append(params)
                if len(calls)==2:raise asyncio.CancelledError()
                return httpx.Response(200,json={'success':True,'result':[]})
        async def sleep(seconds):
            rt.health[('delta:PAXGUSD','candles:1m')]={'event_us':clock[0]}
            clock[0]+=8*3600_000_000
        monkeypatch.setattr(module.asyncio,'sleep',sleep)
        with pytest.raises(asyncio.CancelledError):await candle_loop(rt,Recording(),'delta','1m')
        assert len(calls)==2
        assert all(p['end']-p['start']==600*60 for p in calls)
    asyncio.run(run())
