import asyncio
import json
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.chart_history import history_page
from gold_observatory.instruments import INSTRUMENTS, Instrument, build_registry
from gold_observatory.providers import Packet, discover_delta, normalize
from gold_observatory.research import export_dataset, verify_export
from gold_observatory.runtime import Runtime
from gold_observatory.storage import Store
from test_core import BASE, event


def candles(market, price):
    return Packet('delta', 'candles:1m', {'result':[
        {'time':BASE//1_000_000+i*60,'open':price+i,'high':price+i+1,
         'low':price+i-1,'close':price+i,'volume':10} for i in range(24)]},
        BASE+25*60_000_000, historical=True, instrument=market)


def oi(market, value):
    return Packet('delta','oi:1m',{'result':[
        {'time':BASE//1_000_000,'open':value,'high':value+2,'low':value-1,'close':value+1}]},
        BASE+70_000_000,instrument=market)


def book(market, price):
    return Packet('delta','ob_l2',{'sy':market.split(':')[1],'lts':BASE,
        'b':[[price,10]],'a':[[price+1,20]]},BASE+1_000_000,instrument=market)


def test_registry_requires_supported_provider_and_unique_identity():
    spec=Instrument('delta','ETHUSD','ETH','Delta','crypto','Venue only')
    assert build_registry([spec])[spec.identity]['capabilities']['open_interest']
    with pytest.raises(ValueError):build_registry([spec,spec])
    with pytest.raises(ValueError):build_registry([Instrument('unknown','FOOUSD','x','x','x','x')])
    assert not INSTRUMENTS['delta:BTCUSD']['paper_enabled']


def test_explicit_rest_routing_and_cross_symbol_rejection():
    p=candles('delta:BTCUSD',80000)
    assert {e.instrument for e in normalize(p)}=={'delta:BTCUSD'}
    wrong=book('delta:BTCUSD',80000);wrong.instrument='delta:PAXGUSD'
    with pytest.raises(ValueError):normalize(wrong)
    wrong.instrument='tiingo:XAUUSD'
    with pytest.raises(ValueError):normalize(wrong)
    # Existing raw archives retain the original gold identity, never guessed BTC.
    p.instrument=None
    assert normalize(p)[0].instrument=='delta:PAXGUSD'


def test_full_workspace_isolation_history_and_reproducible_oi(tmp_path):
    path=tmp_path/'markets.sqlite3';rt=Runtime(path,offline=True)
    for market,price,interest in [('delta:PAXGUSD',4000,40),('delta:BTCUSD',80000,900)]:
        rt.accept(candles(market,price));rt.accept(book(market,price));rt.accept(oi(market,interest))
        rt.store.save_drawing({'instrument':market,'timeframe':'1m','kind':'horizontal','label':market,
           'anchors':[{'time_us':BASE,'price':price}],'color':'gold'},market)
        rt.accept(Packet('delta','trades_rest',{'result':[
           {'symbol':market.split(':')[1],'timestamp':BASE,'price':price,'size':3,'side':'buy'}]},
           BASE+1_000_000,instrument=market))
    gold=rt.snapshot('delta:PAXGUSD','1m');btc=rt.snapshot('delta:BTCUSD','1m')
    for s,price,interest in [(gold,4000,41),(btc,80000,901)]:
        assert s['book']['source']==s['instrument'] and s['quote']['bid']==price
        assert s['trades'][0]['payload']['price']==price
        assert s['open_interest'][0]['close']==interest
        assert all(d['instrument']==s['instrument'] for d in s['drawings'])
        assert s['latest']['instrument']==s['instrument']
        assert s['selected_health']['instrument']==s['instrument']
        page=history_page([('test',path)],s['instrument'],'1m')
        assert page['open_interest'][0]['instrument']==s['instrument']
        assert page['candles'][0]['open']==price
    assert not btc['paper']['enabled'] and not btc['paper']['items']
    ref=rt.snapshot('tiingo:XAUUSD','1m')
    assert ref['book'] is None and not ref['trades'] and not ref['open_interest']
    rt.feed_error('delta','candles:1m','BTC outage','delta:BTCUSD')
    health=rt.health_snapshot(BASE+25*60_000_000)
    assert next(h for h in health if h['instrument']=='delta:BTCUSD' and h['channel']=='candles:1m')['error']=='BTC outage'
    assert gold['selected_health']['error'] is None
    out=tmp_path/'export';manifest=export_dataset(str(path),str(out))
    assert 'delta:BTCUSD' in manifest['instruments']
    assert verify_export(str(out))['oi_revisions']==2
    replay=Runtime(path,offline=True)
    assert replay.snapshot('delta:BTCUSD','1m')['quote']['bid']==80000
    assert replay.oi[('delta:BTCUSD','1m')][0]['close']==901
    replay.store.close();rt.store.close()


def test_legacy_oi_schema_migration_preserves_gold(tmp_path):
    path=tmp_path/'old.sqlite3'
    from gold_observatory.open_interest import normalize_oi
    body=normalize_oi(oi('delta:PAXGUSD',40))[0]
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE open_interest(seq INTEGER PRIMARY KEY,raw_id INTEGER,timeframe TEXT,start_us INTEGER,body TEXT)')
        db.execute('INSERT INTO open_interest VALUES(1,NULL,?,?,?)',('1m',BASE,json.dumps(body)))
    store=Store(str(path))
    assert store.oi_series('1m')[0]['id']==body['id']
    assert not store.oi_series('1m','delta:BTCUSD')
    assert store.db.execute('SELECT instrument FROM open_interest').fetchone()[0]=='delta:PAXGUSD'
    store.close()


def test_discovery_verifies_each_market_and_tick_specs(tmp_path):
    rt=Runtime(tmp_path/'verify.sqlite3',offline=True)
    async def run():
        def respond(request):
            symbol=request.url.path.rsplit('/',1)[-1]
            return httpx.Response(200,json={'success':True,'result':{
                'symbol':symbol,'id':27,'contract_type':'perpetual_futures',
                'state':'live','trading_status':'operational','tick_size':'0.5' if symbol=='BTCUSD' else '0.01',
                'contract_value':'0.001','contract_unit_currency':symbol[:-3]}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            await asyncio.gather(*(discover_delta(rt,client,m) for m in ('delta:PAXGUSD','delta:BTCUSD')))
    asyncio.run(run())
    assert rt.snapshot('delta:BTCUSD','1m')['product']['tick_size']=='0.5'
    assert rt.snapshot('delta:PAXGUSD','1m')['product']['tick_size']=='0.01'
    rt.store.close()


def test_registry_and_btc_state_routes(tmp_path):
    with TestClient(create_app(tmp_path/'api.sqlite3',offline=True)) as client:
        markets=client.get('/api/instruments').json()['instruments']
        assert {m['id'] for m in markets}==set(INSTRUMENTS)
        response=client.get('/api/state?instrument=delta:BTCUSD&timeframe=2h')
        assert response.status_code==200 and response.json()['instrument']=='delta:BTCUSD'
        assert not response.json()['paper']['enabled']
        assert client.get('/api/state?instrument=delta:UNKNOWN').status_code==400


def test_diagnostics_do_not_transfer_gold_tick_grid_to_btc(tmp_path):
    from gold_observatory.evaluation import evaluate
    path=tmp_path/'research.sqlite3';rt=Runtime(path,offline=True)
    rt.accept(candles('delta:BTCUSD',80000));rt.store.close()
    report=evaluate(str(path),str(tmp_path/'diagnostics'))
    assert report['coverage'][0]['instrument']=='delta:BTCUSD'
    assert report['skipped'][0]['instrument']=='delta:BTCUSD'
    assert not report['results']
