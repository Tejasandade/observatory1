import pytest
from fastapi.testclient import TestClient

from gold_observatory.coverage_window import coverage_window
from gold_observatory.storage import Store
from gold_observatory.features import MarketEngine
from gold_observatory.trade_flow import TradeFlow
from gold_observatory.app import create_app
from test_core import event, BASE


def test_window_preserves_missing_observations_and_market_isolation(tmp_path):
    path=tmp_path/'journal.sqlite3';store=Store(str(path));TradeFlow(store);engine=MarketEngine()
    for i in (0,2,3):store.ingest(event(i),None,engine)
    store.db.execute('INSERT INTO chart_trade_receipts VALUES(?,?,?,?,?,?,?,?,?)',('one','delta:PAXGUSD',1,BASE+2*60_000_000,BASE+2*60_000_000,4002,2,'buy',BASE+2*60_000_000))
    store.db.execute('INSERT INTO chart_flow_gaps VALUES(?,?,?)',('delta:PAXGUSD',BASE+60_000_000,'restart'));store.db.commit()
    result=coverage_window(path,tmp_path/'absent',tmp_path/'absent','delta:PAXGUSD','1m',BASE,BASE+4*60_000_000,4)
    assert [c['candles'] for c in result['cells']]==[1,0,1,1]
    assert [c['executions'] for c in result['cells']]==[0,0,1,0]
    assert result['cells'][1]['interruptions']==1 and all(c['depth_samples']==0 for c in result['cells'])
    assert 'not zero' in result['note']
    other=coverage_window(path,tmp_path/'absent',tmp_path/'absent','delta:BTCUSD','1m',BASE,BASE+4*60_000_000,4)
    assert all(c['executions']==0 and c['candles']==0 for c in other['cells'])
    store.close()


def test_api_rejects_unbounded_or_unfinished_windows(tmp_path):
    with TestClient(create_app(str(tmp_path/'test.db'),True)) as client:
        for query in ('timeframe=3m','start=1&end=999999999999999999','start=1&end=9999999999999','bins=97'):
            assert client.get('/api/coverage-window?'+query).status_code==400
    with pytest.raises(ValueError):coverage_window('unused','unused',None,'delta:PAXGUSD','1m',BASE,BASE+601*60_000_000)
