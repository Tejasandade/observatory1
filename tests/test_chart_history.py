import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from gold_observatory.app import create_app
from gold_observatory.chart_history import history_page
from gold_observatory.drawings import DrawingInput
from gold_observatory.features import MarketEngine
from gold_observatory.models import digest
from gold_observatory.storage import Store
from test_core import BASE,event


def seed(path,indices,correction=None):
    s=Store(str(path));engine=MarketEngine()
    for i in indices:
        e=event(i,historical=True)
        if correction and i==correction[0]:e=event(i,close=correction[1],received=e.received_us+100_000_000,historical=True)
        s.ingest(e,None,engine)
    fingerprint=engine.fingerprint();s.close();return fingerprint


def test_history_paging_revisions_prior_features_and_no_mutation(tmp_path):
    live=tmp_path/'live.sqlite3';research=tmp_path/'research.sqlite3'
    seed(live,range(100,160));seed(research,range(160),correction=(120,4300))
    databases=[('live archive',live),('research archive',research)]
    page=history_page(databases,'delta:PAXGUSD','1m',BASE+150*60_000_000,limit=30)
    assert len(page['candles'])==30
    assert page['candles'][0]['start_us']==BASE+120*60_000_000 and page['candles'][-1]['start_us']==BASE+149*60_000_000
    assert page['candles'][0]['close']==4300
    assert page['features'][0]['quality']['ready']
    assert page['sources']==['live archive','research archive']
    older=history_page(databases,'delta:PAXGUSD','1m',page['next_before'],limit=30)
    assert older['candles'][-1]['end_us']==page['candles'][0]['start_us']
    store=Store(str(live));assert store.stats()['events']==60;store.close()
    for f in page['features']:
        body=dict(f);identifier=body.pop('id');assert digest(body)==identifier


def test_derived_history_never_fills_missing_bars_and_native_reads_bounded(tmp_path):
    path=tmp_path/'archive.sqlite3';seed(path,[i for i in range(70) if i!=4])
    page=history_page([('live archive',path)],'delta:PAXGUSD','3m',BASE+70*60_000_000)
    assert not any(c['start_us']==BASE+3*60_000_000 for c in page['candles'])
    assert page['native_rows_read']<=740
    assert all(c['timeframe']=='3m' for c in page['candles'])
    assert page['view']['omitted_intervals']>=1
    assert history_page([('live archive',path)],'tiingo:XAUUSD','1m')['candles']==[]


def test_history_around_date_missing_archive_and_input_bounds(tmp_path,monkeypatch):
    path=tmp_path/'archive.sqlite3';seed(path,range(45))
    page=history_page([('live archive',path)],'delta:PAXGUSD','1m',around=BASE+30*60_000_000,limit=10)
    assert page['candles'][-1]['start_us']==BASE+30*60_000_000
    assert history_page([('missing',tmp_path/'missing.sqlite3')],'delta:PAXGUSD','1m')['candles']==[]
    monkeypatch.setenv('GOLD_RESEARCH_DB',str(tmp_path/'none.sqlite3'))
    with TestClient(create_app(path,offline=True)) as c:
        assert c.get('/api/chart-history?limit=601').status_code==400
        assert c.get('/api/chart-history?before=-1').status_code==400
        assert c.get('/api/chart-history?before=1&around=1').status_code==400
        assert c.get('/api/chart-history?timeframe=bad').status_code==400
        assert len(c.get('/api/chart-history?limit=10').json()['candles'])==10


def test_manual_position_geometry_and_reward_multiple():
    body={'instrument':'delta:PAXGUSD','timeframe':'5m','kind':'position','anchors':[{'time_us':BASE,'price':4000},{'time_us':BASE+60_000_000,'price':3990}],'reward_multiple':3}
    assert DrawingInput.model_validate(body).reward_multiple==3
    for changes in [{'reward_multiple':11},{'anchors':[{'time_us':BASE,'price':4000}]*2},{'anchors':[{'time_us':BASE,'price':100},{'time_us':BASE,'price':1000}]}]:
        with pytest.raises(ValidationError):DrawingInput.model_validate({**body,**changes})


def test_download_cache_is_chart_only_and_native_archive_wins(tmp_path):
    import sqlite3
    from gold_observatory.candle_download import download_candles
    cache=tmp_path/'cache.sqlite3'
    with sqlite3.connect(cache) as db:
        db.execute('CREATE TABLE candles(instrument,frame,start_s,open,high,low,close,volume,received_us)')
        db.executemany('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?,?)',[
            ('delta:PAXGUSD','1m',BASE//1_000_000+i*60,4000,4400,3900,4100,100,BASE+999*60_000_000) for i in range(50)])
    archive=tmp_path/'live.sqlite3';seed(archive,[30])
    result=history_page([('live archive',archive)],'delta:PAXGUSD','1m',BASE+50*60_000_000,limit=50,download_cache=cache)
    assert len(result['candles'])==50
    assert result['sources']==['downloaded candle cache','live archive']
    assert result['candles'][30]['close']==event(30).payload.close
    store=Store(str(archive));assert store.stats()['events']==1;store.close()
    older=history_page([('live archive',archive)],'delta:PAXGUSD','1m',BASE+20*60_000_000,limit=10,download_cache=cache)
    assert older['candles'][-1]['end_us']==BASE+20*60_000_000
