import asyncio
import csv
import sqlite3

import httpx
import pytest

from gold_observatory.candle_download import download_candles, utc_seconds
from test_core import BASE


def test_pagination_resume_csv_and_empty_intervals(tmp_path, monkeypatch):
    async def check():
        calls = []
        async def no_wait(_):
            pass
        monkeypatch.setattr('gold_observatory.candle_download.asyncio.sleep', no_wait)
        start = BASE//1_000_000
        def handler(request):
            calls.append(request)
            a,b = int(request.url.params['start']),int(request.url.params['end'])
            assert b-a < 2000*60
            return httpx.Response(200,json={'success':True,'result':[dict(time=t,open=4000,high=4002,low=3999,close=4001,volume=0 if t==start else 10) for t in range(a,b+1,60) if t!=start+60]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            report = await download_candles(tmp_path,'delta:PAXGUSD',['1m'],start,start+2003*60,client=client)
            assert len(calls)==2
            assert report['frames']['1m']['rows']==2002
            assert report['frames']['1m']['missing_slots']==1
            rows = list(csv.DictReader((tmp_path/'PAXGUSD-1m.csv').open()))
            assert len(rows)==2002 and rows[0]['volume']=='0.0'
            assert rows[0]['volume_unit']=='contracts' and rows[0]['source']=='Delta India'
            assert not any('buy' in key or 'sell' in key for key in rows[0])
            again = await download_candles(tmp_path,'delta:PAXGUSD',['1m'],start,start+2003*60,client=client)
            assert len(calls)==2 and again['frames']['1m']['pages_reused']==2
            extended = await download_candles(tmp_path,'delta:PAXGUSD',['1m'],start,start+2005*60,client=client)
            assert len(calls)==3 and extended['frames']['1m']['rows']==2004
    asyncio.run(check())


def test_failed_page_never_advances_checkpoint(tmp_path, monkeypatch):
    async def check():
        async def no_wait(_):pass
        monkeypatch.setattr('gold_observatory.candle_download.asyncio.sleep', no_wait)
        start = BASE//1_000_000
        with pytest.raises(ValueError):
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _:httpx.Response(200,json={'success':True,'result':[{'time':start,'open':4000,'high':3990,'low':4100,'close':4000}]}))) as client:
                await download_candles(tmp_path,'delta:PAXGUSD',['1m'],start,start+120,client=client)
        with sqlite3.connect(tmp_path/'history-cache.sqlite3') as connection:
            assert connection.execute('SELECT COUNT(*) FROM pages').fetchone()[0]==0
            assert connection.execute('SELECT COUNT(*) FROM candles').fetchone()[0]==0
    asyncio.run(check())


def test_empty_page_is_successful_without_fabricating_bars(tmp_path):
    async def check():
        start=BASE//1_000_000
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _:httpx.Response(200,json={'success':True,'result':[]}))) as client:
            result=await download_candles(tmp_path,'delta:BTCUSD',['1d'],start,start+86400,client=client)
            assert result['frames']['1d']['empty_pages']==1 and result['frames']['1d']['rows']==0
            assert len(list(csv.reader((tmp_path/'BTCUSD-1d.csv').open())))==1
    asyncio.run(check())


def test_utc_input():
    assert utc_seconds('2026-10-01')==BASE//1_000_000
    assert utc_seconds('2026-10-01T05:30:00+05:30')==BASE//1_000_000
