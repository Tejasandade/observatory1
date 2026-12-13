import json

from fastapi.testclient import TestClient

from gold_observatory.app import create_app, chart_response
from gold_observatory.depth_history import depth_history
from gold_observatory.storage import Store
from gold_observatory.models import now_us
from starlette.requests import Request
import gzip


def test_saved_depth_is_bounded_isolated_and_never_fills_missing_time(tmp_path):
    path=tmp_path/'depth.db'
    store=Store(str(path))
    start=now_us()-100_000_000
    book={'kind':'book','bids':[{'price':4000,'size':10}],
          'asks':[{'price':4001,'size':20}],'coverage':'top_15_snapshot','size_unit':'contracts'}
    for i in range(100):
        stamp=start+i*1_000_000
        # Deliberate gap in collection; another instrument must not replace it.
        market='delta:BTCUSD' if 40<=i<60 else 'delta:PAXGUSD'
        store.db.execute('INSERT INTO events(id,instrument,kind,event_us,received_us,body) VALUES(?,?,?,?,?,?)',
            (str(i),market,'book',stamp,stamp,json.dumps({'event_us':stamp,'received_us':stamp,'payload':book})))
    store.db.execute('INSERT INTO events(id,instrument,kind,event_us,received_us,body) VALUES(?,?,?,?,?,?)',
        ('legacy','delta:PAXGUSD','book',start//1000,start,json.dumps({'payload':book})))
    store.db.commit()
    result=depth_history(path,'delta:PAXGUSD',start,start+100_000_000,10)
    assert len(result['samples'])==8
    assert not any(start+40_000_000<=b['event_us']<start+60_000_000 for b in result['samples'])
    assert result['first_available_us']==start
    assert result['last_available_us']==start+99_000_000
    assert result['max_hold_us']==5_000_000
    assert result['sampling_us']==10_000_000
    assert all(b['bids']==book['bids'] and b['asks']==book['asks'] for b in result['samples'])
    assert not depth_history(path,'delta:PAXGUSD',start-100_000_000,start-1)['samples']
    store.close()


def test_depth_route_requires_delta_and_bounded_window(tmp_path):
    with TestClient(create_app(str(tmp_path/'api.db'),offline=True)) as client:
        end=now_us()
        assert client.get(f'/api/depth-history?start={end-60_000_000}&end={end}').status_code==200
        assert client.get(f'/api/depth-history?instrument=mt5:GOLD.i%23&start={end-1}&end={end}').status_code==400
        assert client.get(f'/api/depth-history?start={end-1}&end={end}&limit=1201').status_code==400
        assert client.get(f'/api/depth-history?start={end}&end={end-1}').status_code==400


def test_chart_compression_preserves_values_and_respects_disabled_encoding():
    body={'candles':[{'volume':123,'close':4000.01,'coverage':'unverified'}]*600}
    request=Request({'type':'http','headers':[(b'accept-encoding',b'br, gzip')]})
    response=chart_response(body,request)
    assert response.headers['content-encoding']=='gzip'
    assert response.headers['vary']=='Accept-Encoding'
    assert json.loads(gzip.decompress(response.body))==body
    assert len(response.body)<len(json.dumps(body))/5
    plain=chart_response(body,Request({'type':'http','headers':[(b'accept-encoding',b'gzip;q=0')]}))
    assert 'content-encoding' not in plain.headers
    assert json.loads(plain.body)==body
