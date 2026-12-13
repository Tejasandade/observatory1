import asyncio
import copy
import math
import sqlite3
import pytest
from types import SimpleNamespace

from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.features import MarketEngine
from gold_observatory.forecast import ForecastEngine, scores
from gold_observatory.forecast_intervals import (VERSION, collect_rows, forecast_interval,
    horizon, native_limit, period, read_rows)
from gold_observatory.models import Candle, Event, digest, iso_us
from gold_observatory.storage import Store
from gold_observatory.timeframes import VIEW_FRAMES, bounds


def rows(frame='3m', n=430, start=None):
    start=bounds(start or iso_us('2000-01-01T00:00:00Z'),frame)[0]
    result=[];price=4100.
    for i in range(n):
        a,b=bounds(start,frame);o=price;price+=math.sin(i*.7)*2+math.cos(i*.19)
        r=dict(timeframe=frame,start_us=a,end_us=b,open=o,high=max(o,price)+.8,
            low=min(o,price)-.7,close=price,volume=10.,volume_unit='contracts',
            complete=True,price_basis='venue_trades',received_us=b+1000)
        result.append({**r,'event_id':digest(r)});start=b
    return result


def issue(data,frame):
    return forecast_interval(data,'delta:PAXGUSD',frame,data[-1]['end_us']+1_000_000,.1)


def event(row):
    c=Candle(**{k:v for k,v in row.items() if k in Candle.model_fields})
    return Event(instrument='delta:PAXGUSD',event_us=c.end_us,received_us=row['received_us'],
        channel='candles:'+c.timeframe,historical=False,payload=c)


@pytest.mark.parametrize('market',['delta:PAXGUSD','delta:BTCUSD'])
def test_every_chart_interval_has_coherent_targets_and_separate_model_identity(market):
    assert len(VIEW_FRAMES)==101
    for frame in VIEW_FRAMES:
        data=rows(frame);f=forecast_interval(data,market,frame,data[-1]['end_us']+1_000_000,.1)
        assert f['status']=='experimental',frame
        assert f['model_version']==VERSION and f['first_unopened_step']==2
        assert not f['execution_eligible']
        assert [(p['start_us'],p['end_us']) for p in f['points']]==horizon(frame,data[-1]['end_us'])
        assert f['points'][1]['start_us']==period(frame,f['issued_us'])['next_start_us']
        for path in f['scenarios']:
            assert [(p['start_us'],p['end_us']) for p in path['points']]==horizon(frame,data[-1]['end_us'])


def test_month_week_and_non_divisor_calendar_boundaries_are_real_dates():
    feb=iso_us('2024-02-15T12:00:00Z');window=period('1M',feb)
    assert window['start_us']==iso_us('2024-02-01T00:00:00Z')
    assert window['next_end_us']==iso_us('2024-04-01T00:00:00Z')
    assert window['end_us']-window['start_us']==29*86400_000_000
    week=period('1w',iso_us('2026-10-21T12:00:00Z'))
    assert week['start_us']==iso_us('2026-10-19T00:00:00Z')
    for a,b in horizon('5M',bounds(feb,'5M')[0],12):
        assert bounds(b,'5M')[0]==b


def test_future_prices_receipts_and_invalid_frame_rows_cannot_change_past_forecast():
    data=rows();now=data[-1]['end_us']+1_000_000
    f=forecast_interval(data,'delta:PAXGUSD','3m',now,.1)
    later=rows(n=440)[430:]
    for r in later:
        for k in ('open','high','low','close'):r[k]*=2
    revised={**data[-10],'received_us':now+1,'close':data[-10]['high']}
    wrong={**data[-8],'timeframe':'1m','received_us':now}
    assert forecast_interval(data+later+[revised,wrong],'delta:PAXGUSD','3m',now,.1)==f
    assert f['input_last_received_us']<=now


def test_short_gapped_or_stale_history_is_explicit_and_never_filled():
    data=rows();f=issue(data[-60:],'3m')
    assert f['status']=='insufficient_history' and f['readiness']['available_bars']==60
    assert 'points' not in f
    assert issue(data[:-5]+data[-3:],'3m')['status']=='insufficient_history'
    assert forecast_interval(data,'delta:PAXGUSD','3m',data[-1]['end_us']+181_000_000,.1)['status']=='input_stale'
    assert forecast_interval(data,'delta:PAXGUSD','3m',data[-1]['end_us']+1_000_000,0)['status']=='blocked'
    assert forecast_interval(data,'tiingo:XAUUSD','3m',data[-1]['end_us']+1_000_000,.1)['status']=='unsupported'


def test_resampling_rejects_gaps_and_future_receipts_and_keeps_source_provenance():
    data=rows('1m',900);now=data[-1]['end_us']+1_000_000
    full,meta=collect_rows([],list(map(event,data)),'delta:PAXGUSD','3m',now)
    assert len(full)==300 and meta['native_rows']==900
    assert full[-1]['volume']==30 and full[-1]['received_us']==data[-1]['received_us']
    missing=data[:-6]+data[-5:]
    result,meta=collect_rows([],list(map(event,missing)),'delta:PAXGUSD','3m',now)
    assert len(result)==299 and meta['omitted_incomplete_periods']==1
    assert len({r['event_id'] for r in result})==len(result)
    assert native_limit('12M')==60_000


def test_indexed_cache_reads_filter_receipts_and_never_write_cache(tmp_path):
    path=tmp_path/'history.sqlite3';db=sqlite3.connect(path)
    db.execute('create table candles(instrument,frame,start_s,open,high,low,close,volume,received_us)')
    data=rows('1m',4);now=data[-1]['end_us']+1_000_000
    for i,r in enumerate(data):
        db.execute('insert into candles values(?,?,?,?,?,?,?,?,?)',('delta:PAXGUSD','1m',r['start_us']//1_000_000,
            r['open'],r['high'],r['low'],r['close'],10.,now+1 if i==3 else r['received_us']))
    db.commit();db.close();before=path.read_bytes()
    result=read_rows([path],'delta:PAXGUSD','1m',now,2)
    assert len(result)==2 and data[-1]['start_us'] not in result
    assert path.read_bytes()==before


def test_calendar_outcomes_resolve_against_the_real_month_end():
    data=rows('1M',430);f=issue(data,'1M');future=rows('1M',436)[430:]
    scored=scores(f,future)
    assert scored['status']=='resolved' and len(scored['scores'])==3


def test_worker_is_bounded_freezes_origins_and_provides_catalog(tmp_path):
    data=rows('1m',1800);clock=[data[-1]['end_us']+1_000_000]
    store=Store(str(tmp_path/'worker.sqlite3'));owner=ForecastEngine(store,clock=lambda:clock[0])
    owner.intervals.paths=[]
    engine=MarketEngine()
    for r in data:engine.apply(event(r))
    rt=SimpleNamespace(engine=engine,products={'delta:PAXGUSD':{'tick_size':.1}})
    for f in ('2m','3m','4m'):owner.intervals.touch('delta:PAXGUSD',f)
    asyncio.run(owner.intervals.run_once(rt))
    assert len(owner.intervals.cache)==2
    f=owner.snapshot('delta:PAXGUSD','3m');assert f['status']=='experimental'
    saved=copy.deepcopy(f);saved.pop('server_us')
    owner.intervals.retry.clear();owner.intervals.seen.clear()
    asyncio.run(owner.intervals.run_once(rt))
    after=owner.snapshot('delta:PAXGUSD','3m');after.pop('server_us')
    assert after==saved
    revised={**data[-15],'close':data[-15]['close']+.1,'received_us':clock[0]}
    engine.apply(event(revised));owner.intervals.retry.clear();owner.intervals.seen.clear()
    asyncio.run(owner.intervals.run_once(rt))
    assert owner.intervals.contexts.get(('delta:PAXGUSD','3m')) is None
    assert owner.intervals.owner.journal.get(saved['id'])['input_hash']==saved['input_hash']
    summary=owner.intervals.comparison('delta:PAXGUSD',['3m','1M'])
    assert len(summary['catalog'])==101 and not summary['execution_eligible']
    assert 'probability' not in summary
    store.close()


def test_api_queues_comparison_without_computing_in_request_and_preserves_blocks(tmp_path):
    with TestClient(create_app(tmp_path/'api.sqlite3',offline=True)) as client:
        rt=client.app.state.runtime
        rt.offline=False
        response=client.get('/api/quant?timeframe=3m&compare=3m,1M')
        assert response.status_code==200
        body=response.json();assert body['forecast']['status']=='queued'
        assert len(body['timeframe_outlook']['catalog'])==101
        assert not body['execution']['live_orders_enabled']
        assert not rt.forecasts.intervals.cache
        assert client.get('/api/quant?compare=1m,garbage').status_code==400
        assert client.get('/api/quant?compare='+','.join(list(VIEW_FRAMES)[:13])).status_code==400
        rt.offline=True
        assert client.get('/api/quant?timeframe=1M').json()['forecast']['status']=='blocked'
        assert client.get('/api/forecasts/history?timeframe=1M').status_code==200
