import sqlite3
import pytest
from gold_observatory.replay_flow import recorded_flow
from gold_observatory.storage import Store
from gold_observatory.trade_flow import TradeFlow
from gold_observatory.models import Event,Trade


def test_receipt_window_preserves_sides_unknowns_and_excludes_future(tmp_path):
    path=str(tmp_path/'capture.sqlite3');store=Store(path);flow=TradeFlow(store)
    start=1_790_000_040_000_000;end=start+120_000_000
    for i,(time,side,size) in enumerate([(start-1,'buy',99),(start+1,'sell',3),(start+2,'buy',4),(start+3,'unknown',2),(end,'sell',999)]):
        flow.record(Event(instrument='delta:PAXGUSD',channel='trades',event_us=time,received_us=time+1,payload=Trade(price=4000,size=size,side=side)))
    flow.gap('delta:PAXGUSD','Outage',start+70_000_000)
    flow.gap('delta:PAXGUSD','Future outage',end+1)
    store.db.commit();before=store.db.total_changes
    result=recorded_flow(path,'delta:PAXGUSD','1m',start,end,2,.1)
    assert sum(b['volume'] for b in result['bars'])==9
    assert sum(b['buy'] for b in result['bars'])==4
    assert sum(b['sell'] for b in result['bars'])==3
    assert sum(b['unknown'] for b in result['bars'])==2
    assert all(b['end_us']<=end for b in result['bars'])
    assert all(g['received_us']<end for g in result['gaps'])
    assert store.db.total_changes==before
    assert store.db.execute('SELECT COUNT(*) FROM chart_trade_receipts').fetchone()[0]==5
    store.close()


def test_missing_replay_archive_is_not_created(tmp_path):
    path=tmp_path/'absent.sqlite3'
    with pytest.raises(sqlite3.OperationalError):recorded_flow(str(path),'delta:BTCUSD','1m',1,2,1,.1)
    assert not path.exists()


def test_replay_flow_api_validates_window_and_does_not_write(tmp_path):
    from fastapi.testclient import TestClient
    from gold_observatory.app import create_app
    from gold_observatory.models import now_us
    with TestClient(create_app(str(tmp_path/'app.sqlite3'),offline=True)) as client:
        rt=client.app.state.runtime
        start=(now_us()//60_000_000-3)*60_000_000;end=start+120_000_000
        rt.products['delta:PAXGUSD']={'tick_size':'0.1'}
        rt.trade_flow.record(Event(instrument='delta:PAXGUSD',channel='trades',event_us=start+1,
            received_us=start+2,payload=Trade(price=4000,size=12,side='sell')))
        rt.store.db.commit();before=rt.store.db.total_changes
        query={'instrument':'delta:PAXGUSD','timeframe':'1m','start':start,'end':end,'limit':2}
        response=client.get('/api/replay-flow',params=query)
        assert response.status_code==200 and response.json()['bars'][0]['sell']==12
        assert rt.store.db.total_changes==before
        for invalid in [{'limit':601},{'start':end},{'end':now_us()+60_000_000},{'timeframe':'3h'},{'instrument':'tiingo:XAUUSD'},{'end':start+601*60_000_000}]:
            assert client.get('/api/replay-flow',params={**query,**invalid}).status_code==400
