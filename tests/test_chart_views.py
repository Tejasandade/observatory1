import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from gold_observatory.app import create_app
from gold_observatory.features import MarketEngine
from gold_observatory.models import Candle, digest, iso_us
from gold_observatory.open_interest import normalize_oi
from gold_observatory.providers import Packet
from gold_observatory.runtime import Runtime
from gold_observatory.research import export_dataset, verify_export
from gold_observatory.signals import PaperEngine
from gold_observatory.storage import Store
from gold_observatory.timeframes import VIEW_FRAMES, aggregate, bounds, chart_view
from test_core import BASE, event


def test_calendar_bounds_leap_month_week_quarter_year():
    assert bounds(iso_us('2024-02-29T23:59:59Z'),'1M') == (iso_us('2024-02-01T00:00:00Z'),iso_us('2024-03-01T00:00:00Z'))
    assert bounds(iso_us('2026-10-04T12:00:00Z'),'1w') == (iso_us('2026-09-28T00:00:00Z'),iso_us('2026-10-05T00:00:00Z'))
    assert bounds(BASE,'3M') == (BASE,iso_us('2027-01-01T00:00:00Z'))
    assert bounds(BASE,'12M') == (iso_us('2026-01-01T00:00:00Z'),iso_us('2027-01-01T00:00:00Z'))


def test_complete_aggregation_volume_sum_and_oi_stock_not_sum():
    rows=[{**event(i).payload.model_dump(),'received_us':event(i).received_us} for i in range(6)]
    combined,omitted=aggregate(rows,'3m')
    assert omitted==0 and len(combined)==2
    assert [combined[0][k] for k in ('open','high','low','close','volume')]==[4000,4003,3999,4002,30]
    oi=[{k:v for k,v in x.items() if k not in ('volume','volume_unit')} for x in rows]
    assert aggregate(oi,'3m')[0][0]['close']==4002
    assert aggregate(oi,'3m')[0][0]['volume'] is None
    # A missing interior bar and partial final period never become flat bars.
    assert aggregate([rows[0],rows[2],rows[3]],'3m') == ([],2)


def test_derived_view_features_lineage_warmup_and_native_admission():
    engine=MarketEngine()
    for i in range(63):engine.apply(event(i))
    bars,features,coverage=chart_view(engine,'delta:PAXGUSD','3m')
    assert len(bars)==21 and coverage['derived']
    assert features[-1]['quality']['ready']
    assert len(features[-1]['view_provenance']['source_event_ids'])==63
    f=dict(features[-1]);identifier=f.pop('id');assert digest(f)==identifier
    with pytest.raises(ValidationError):Candle.model_validate(bars[0].payload.model_dump())
    assert ('delta:PAXGUSD','3m') not in engine.series


def oi_packet(rows=None):
    return Packet('delta','oi:1m',{'result':rows or [{'time':BASE//1_000_000,'open':40,'high':43,'low':39,'close':42}]},BASE+70_000_000)


@pytest.mark.parametrize('values',[{'high':1},{'close':float('nan')},{'low':-1},{'time':BASE//1_000_000+1}])
def test_oi_rejects_invalid_provider_values(values):
    row={**oi_packet().body['result'][0],**values}
    with pytest.raises(ValueError):normalize_oi(oi_packet([row]))


def test_oi_closed_intervals_revisions_persistence_and_market_isolation(tmp_path):
    rt=Runtime(tmp_path/'journal.sqlite3',offline=True)
    p=oi_packet();rt.accept(p);assert len(rt.oi[('delta:PAXGUSD','1m')])==1
    assert rt.snapshot('delta:PAXGUSD','1m')['open_interest'][0]['close']==42
    assert not rt.snapshot('tiingo:XAUUSD','1m')['open_interest']
    rt.accept(p);assert rt.store.db.execute('SELECT COUNT(*) FROM open_interest').fetchone()[0]==1
    revised=oi_packet([{**p.body['result'][0],'close':41}]);rt.accept(revised);rt.accept(p)
    assert rt.store.db.execute('SELECT COUNT(*) FROM open_interest').fetchone()[0]==3
    assert rt.store.oi_series('1m')[0]['close']==42
    assert normalize_oi(Packet('delta','oi:1m',p.body,BASE+62_000_000))==[]
    assert not rt.engine.series # OI must never become price candles or signal input.
    rt.store.close()


def test_history_latest_transitions_pagination_filters_and_active_exclusion():
    store=Store(':memory:')
    for i in range(35):
        body={'id':str(i),'instrument':'delta:PAXGUSD','status':'pending'}
        store.save_signal(body);store.save_signal({**body,'status':'expired'})
    active={'id':'active','instrument':'delta:PAXGUSD','status':'active'};store.save_signal(active)
    store.save_signal({'id':'other','instrument':'tiingo:XAUUSD','status':'expired'})
    page=store.signal_history('delta:PAXGUSD');older=store.signal_history('delta:PAXGUSD',page['next_cursor'])
    assert len(page['items'])==30 and len(older['items'])==5 and older['next_cursor'] is None
    assert len({x['id'] for x in page['items']+older['items']})==35
    assert not store.signal_history('delta:PAXGUSD',status='stopped')['items']
    paper_store=Store(':memory:');paper=PaperEngine(paper_store);paper.items=[active,{'id':'old','instrument':'delta:PAXGUSD','status':'expired'}]
    assert paper.snapshot('delta:PAXGUSD')['items']==[active]
    store.close();paper_store.close()


def test_chart_and_history_routes_accept_views_but_reject_invalid_input(tmp_path):
    with TestClient(create_app(tmp_path/'api.sqlite3',offline=True)) as client:
        for f in VIEW_FRAMES:
            result=client.get('/api/state',params={'timeframe':f})
            assert result.status_code==200 and result.json()['timeframe']==f
        assert client.get('/api/state?timeframe=9z').status_code==400
        assert client.get('/api/paper-history?status=active').status_code==400
        assert client.get('/api/paper-history?before=-1').status_code==400
        assert client.get('/api/paper-history').json()=={'items':[],'next_cursor':None}


def test_oi_export_reproduces_normalized_rows_from_raw_packets(tmp_path):
    path=tmp_path/'oi.sqlite3';rt=Runtime(path,offline=True)
    rt.accept(oi_packet());rt.store.close()
    destination=tmp_path/'export';export_dataset(str(path),str(destination))
    assert verify_export(str(destination))['oi_revisions']==1
