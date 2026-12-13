import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.access import allowed_write
from gold_observatory.drawings import DrawingInput
from gold_observatory.chart_alerts import AlertInput, ChartAlerts
from gold_observatory.models import Event, Quote
from gold_observatory.storage import Store
from gold_observatory.chart_history import history_page
from gold_observatory.timeframes import VIEW_FRAMES, base_frame, bounds
from test_core import BASE
from test_chart_history import seed


def body(kind,n):
    return dict(instrument='delta:BTCUSD',timeframe='1m',kind=kind,
        anchors=[dict(time_us=BASE+i*60_000_000,price=100+i) for i in range(n)])


@pytest.mark.parametrize('kind,n',[('text',1),('price_note',1),('vertical',1),
    ('anchored_profile',1),('path',4),('curve',3),('channel',3),('regression',2),
    ('fixed_profile',2),('arrow',2),('price_range',2),('date_range',2)])
def test_drawing_geometry_and_restore(tmp_path,kind,n):
    d=body(kind,n)
    with TestClient(create_app(str(tmp_path/'db.sqlite3'),offline=True)) as c:
        r=c.post('/api/drawings',json=d);assert r.status_code==201
        identifier=r.json()['id']
        hidden={**d,'hidden':True,'text':'Literal <script> text','font_size':18}
        assert c.put('/api/drawings/'+identifier,json=hidden).status_code==200
        saved=c.get('/api/state?instrument=delta:BTCUSD').json()['drawings'][0]
        assert saved['hidden'] and saved['text']==hidden['text']
        assert c.put('/api/drawings/'+identifier,json={**hidden,'hidden':False}).status_code==200
        assert c.post('/api/drawings/'+identifier+'/archive',json={}).status_code==200
    with pytest.raises(ValidationError):
        DrawingInput.model_validate({**d,'anchors':d['anchors']+[d['anchors'][0]] if kind!='path' else d['anchors']*17})


def quote(t,price,**updates):
    return Event(instrument='delta:BTCUSD',channel='quote',event_us=t,
        received_us=t,payload=Quote(bid=price,ask=price+1),**updates)


def test_alert_crossing_after_creation_market_side_gap_restart_and_archive(tmp_path):
    store=Store(str(tmp_path/'db.sqlite3'));alerts=ChartAlerts(store)
    spec=AlertInput(instrument='delta:BTCUSD',label='Bid cross',price=100,basis='bid',direction='up').model_dump()
    row=alerts.create(spec,BASE)
    alerts.observe(quote(BASE,99),BASE)
    alerts.observe(quote(BASE+1_000_000,100),BASE+1_000_000)
    assert alerts.rows()[0]['status']=='triggered'
    assert alerts.rows()[0]['observed_price']==100
    assert len(alerts.items)==0
    old=alerts.create(spec,BASE+2_000_000)
    alerts.observe(quote(BASE+2_000_000,99,historical=True),BASE+2_000_000)
    alerts.observe(quote(BASE+3_000_000,101),BASE+3_000_000)
    assert alerts.items[old['id']]['status']=='armed' # pre-creation baseline cannot trigger
    alerts.observe(quote(BASE+4_000_000,99),BASE+4_000_000)
    alerts.observe(quote(BASE+30_000_000,101),BASE+30_000_000)
    assert old['id'] in alerts.items # gap is not a measured crossing
    restarted=ChartAlerts(store)
    restarted.observe(quote(BASE+31_000_000,101),BASE+31_000_000)
    assert old['id'] in restarted.items
    assert restarted.archive(old['id'])['status']=='cancelled'
    assert allowed_write('trader','POST','/api/chart-alerts')
    assert allowed_write('trader','POST','/api/chart-alerts/a/ archive') is False
    assert not allowed_write('viewer','POST','/api/chart-alerts')
    store.close()


def test_alert_api_and_bounds(tmp_path):
    with TestClient(create_app(str(tmp_path/'db.sqlite3'),offline=True)) as c:
        spec=dict(instrument='mt5:GOLD.i#',label='Gold',price=4000,direction='either',basis='ask')
        r=c.post('/api/chart-alerts',json=spec);assert r.status_code==201
        assert c.get('/api/chart-alerts').json()['items'][0]['basis']=='ask'
        assert c.post('/api/chart-alerts',json={**spec,'price':-1}).status_code==422
        assert c.post('/api/chart-alerts/'+r.json()['id']+'/archive',json={}).status_code==200
        assert c.get('/api/chart-alerts').json()['items'][0]['status']=='cancelled'


def test_delta_displayed_book_crossing_and_invalid_book(tmp_path):
    from gold_observatory.models import Book
    store=Store(str(tmp_path/'book.sqlite3'));alerts=ChartAlerts(store)
    spec=AlertInput(instrument='delta:BTCUSD',label='Depth quote',price=100,basis='ask',direction='up').model_dump()
    row=alerts.create(spec,BASE)
    def book(t,bid,ask):
        return Event(instrument='delta:BTCUSD',channel='ob_l2',event_us=t,received_us=t,payload=Book(bids=[dict(price=bid,size=1)],asks=[dict(price=ask,size=2)],coverage='top_15_snapshot'))
    alerts.observe(book(BASE,98,99),BASE)
    assert alerts.watches([row],BASE)[row['id']]['baseline_ready']
    assert alerts.watches([row],BASE+16_000_000)[row['id']]['fresh'] is False
    invalid=book(BASE+1_000_000,99,100)
    invalid=invalid.model_copy(update={'payload':invalid.payload.model_copy(update={'bids':[invalid.payload.bids[0].model_copy(update={'price':101})]})})
    alerts.observe(invalid,BASE+1_000_000)
    assert row['id'] in alerts.items
    alerts.observe(book(BASE+2_000_000,99,100),BASE+2_000_000)
    assert alerts.rows()[0]['status']=='triggered'
    assert alerts.rows()[0]['observed_price']==100
    store.close()


def test_derived_empty_page_has_progress_cursor(tmp_path):
    path=tmp_path/'db.sqlite3';seed(path,[1,4,7,10])
    p=history_page([('test',path)],'delta:PAXGUSD','3m',BASE+12*60_000_000)
    assert p['candles']==[] and p['next_before']==BASE+60_000_000


def test_additional_intervals_are_causal_chart_views():
    assert len(VIEW_FRAMES)==101
    assert base_frame('delta:BTCUSD','7m')=='1m'
    assert base_frame('delta:BTCUSD','20m')=='5m'
    assert base_frame('mt5:GOLD.i#','5M')=='1M'
    start,end=bounds(BASE,'5M')
    assert start<=BASE<end
