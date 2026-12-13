import httpx
import pytest
from types import SimpleNamespace
import asyncio
import time

from gold_observatory.chart_downloads import download_page
from gold_observatory.storage import Store
from gold_observatory.chart_history import history_page
from test_core import BASE


def test_public_page_persists_only_in_research_and_respects_budget(tmp_path,monkeypatch):
    asyncio.run(check_page(tmp_path,monkeypatch))


async def check_page(tmp_path,monkeypatch):
    live=Store(str(tmp_path/'live.sqlite3'));research=tmp_path/'research.sqlite3'
    monkeypatch.setenv('GOLD_RESEARCH_DB',str(research));requests=[]
    def handler(request):
        requests.append(request)
        return httpx.Response(200,json={'success':True,'result':[
            dict(time=BASE//1_000_000+i*60,open=4000,high=4002,low=3999,close=4001,volume=100)
            for i in range(10)]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        runtime=SimpleNamespace(store=live,client=client,offline=False,fatal=None,_delta_history_lock=asyncio.Lock(),_delta_history_next=0)
        result=await download_page(runtime,'delta:PAXGUSD','1m',BASE+20*60_000_000,300)
        assert result['status']=='complete' and result['rows']==10
        assert live.stats()['events']==0
        page=history_page([('research',research)],'delta:PAXGUSD','1m',BASE+20*60_000_000)
        assert len(page['candles'])==10
        assert (await download_page(runtime,'delta:PAXGUSD','1m',BASE,300))['status']=='busy'
        assert len(requests)==1 and requests[0].url.params['resolution']=='1m'
        assert int(requests[0].url.params['end'])-int(requests[0].url.params['start'])==300*60
    live.close()


def test_history_respects_provider_retry_after(tmp_path):
    async def check():
        live=Store(str(tmp_path/'live.sqlite3'))
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _:httpx.Response(429,headers={'Retry-After':'120'}))) as client:
            runtime=SimpleNamespace(store=live,client=client,offline=False,fatal=None,_delta_history_lock=asyncio.Lock(),_delta_history_next=0)
            before=time.monotonic()
            result=await download_page(runtime,'delta:PAXGUSD','1m',BASE,300)
            assert result['status']=='error'
            assert runtime._delta_history_next>=before+120
            assert (await download_page(runtime,'delta:PAXGUSD','1m',BASE,300))['status']=='busy'
        live.close()
    asyncio.run(check())
