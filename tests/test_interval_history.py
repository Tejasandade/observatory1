import sqlite3
import asyncio
from types import SimpleNamespace
import pytest

from gold_observatory.interval_history import gaps,persist
from test_forecast_intervals import event,rows


def test_native_cache_is_idempotent_and_future_receipts_are_excluded(tmp_path):
    path=tmp_path/'cache.sqlite3';data=rows('1m',10);now=data[-1]['end_us']+1_000_000
    groups=[('delta:PAXGUSD','1m',list(map(event,data)))]
    assert persist(path,groups,now)['state']=='recording'
    assert persist(path,groups,now)['rows_changed']==0
    future={**data[-1],'received_us':now+1,'close':data[-1]['high']}
    persist(path,[('delta:PAXGUSD','1m',[event(future)])],now)
    with sqlite3.connect(path) as db:
        assert db.execute('select count(*) from candles').fetchone()[0]==10
        assert db.execute('select close from candles order by start_s desc limit 1').fetchone()[0]==data[-1]['close']


def test_restart_gap_detection_and_retention_are_bound_to_the_recent_cache(tmp_path):
    path=tmp_path/'cache.sqlite3';data=rows('1m',10);now=data[-1]['end_us']+1_000_000
    persist(path,[('delta:PAXGUSD','1m',list(map(event,data)))],now)
    assert not any(i=='delta:PAXGUSD' and f=='1m' for i,f,_,_ in gaps(path,now))
    later=now+24*3600_000_000
    assert any(i=='delta:PAXGUSD' and f=='1m' for i,f,_,_ in gaps(path,later))
    daily=rows('1d',2,start=data[0]['start_us'])
    cutoff=later+100*86400_000_000
    persist(path,[('delta:PAXGUSD','1d',list(map(event,daily)))],cutoff)
    fresh=rows('1m',1,start=cutoff-60_000_000)
    persist(path,[('delta:PAXGUSD','1m',list(map(event,data+fresh)))],cutoff)
    with sqlite3.connect(path) as db:
        assert db.execute("select count(*) from candles where frame='1m'").fetchone()[0]==1
        assert db.execute("select count(*) from candles where frame='1d'").fetchone()[0]==2


def test_background_cache_uses_the_runtime_directory_and_stops_cleanly(monkeypatch,tmp_path):
    from gold_observatory.interval_history import maintain
    from gold_observatory.forecast_intervals import IntervalForecasts
    import gold_observatory.candle_download as downloads
    data=rows('1m',10);now=data[-1]['end_us']+1_000_000;called=[]
    service=IntervalForecasts(SimpleNamespace(clock=lambda:now),paths=[])
    runtime=SimpleNamespace(db_path=str(tmp_path/'live.sqlite3'),offline=False,fatal=None,
        clock_block=lambda:False,products={},client=None,
        engine=SimpleNamespace(series={('delta:PAXGUSD','1m'):list(map(event,data))},
            series_versions={('delta:PAXGUSD','1m'):1}))
    async def sleep(seconds):
        if seconds==30:raise asyncio.CancelledError
    async def forbidden_download(*args,**kwargs):called.append(True);raise AssertionError('No metadata, no download')
    monkeypatch.setattr(asyncio,'sleep',sleep);monkeypatch.setattr(downloads,'download_candles',forbidden_download)
    with pytest.raises(asyncio.CancelledError):asyncio.run(maintain(service,runtime))
    assert not called and service.history_health['state']=='recording'
    assert service.paths[-1]==tmp_path/'forecast-recent-intervals/history-cache.sqlite3'
    with sqlite3.connect(service.paths[-1]) as db:assert db.execute('select count(*) from candles').fetchone()[0]==10
