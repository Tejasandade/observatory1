from datetime import datetime,timezone
from types import SimpleNamespace
from gold_observatory.chart_history import history_page,calendar_candles,read_count
from gold_observatory.models import Candle,Event
from gold_observatory.storage import Store
from gold_observatory.features import MarketEngine
from gold_observatory.timeframes import chart_view


def stamp(year,month,day=1):
    return int(datetime(year,month,day,tzinfo=timezone.utc).timestamp())*1_000_000


def daily(t,price=4000):
    c=Candle(timeframe='1d',start_us=t,end_us=t+86_400_000_000,open=price,high=price+3,low=price-2,close=price+1,volume=10,volume_unit='contracts',complete=True,price_basis='venue_trades')
    return Event(instrument='delta:PAXGUSD',channel='candles:1d',event_us=c.end_us,received_us=c.end_us+10_000_000,historical=True,payload=c)


def test_listing_year_is_visible_but_never_confirmed_research():
    rows=[daily(stamp(2026,2,19)+i*86_400_000_000) for i in range(100) if i!=10]
    projection=SimpleNamespace(series={('delta:PAXGUSD','1d'):rows},features={})
    assert chart_view(projection,'delta:PAXGUSD','12M')[0]==[]
    c=calendar_candles(rows,'12M',stamp(2026,10))[0]
    assert c['start_us']==stamp(2026,1) and c['end_us']==stamp(2027,1)
    assert c['chart_preview'] and not c['complete'] and not c['coverage_complete']
    assert c['coverage_start_us']==stamp(2026,2,19) and c['constituent_count']==99
    assert c['volume']==990 and c['chart_only']


def test_calendar_page_reads_years_of_daily_rows_and_labels_missing_periods(tmp_path):
    path=tmp_path/'calendar.db';store=Store(str(path));engine=MarketEngine()
    first=stamp(2023,12,29)
    for i in range(1000):store.ingest(daily(first+i*86_400_000_000,4000+i),None,engine)
    count=store.stats()['events'];store.close()
    page=history_page([('archive',path)],'delta:PAXGUSD','12M',limit=300)
    assert page['native_rows_read']==1000 and len(page['candles'])==4
    assert page['candles'][0]['complete'] and not page['candles'][0]['coverage_complete']
    assert page['candles'][1]['coverage_complete'] and page['features']==[]
    assert page['candles'][-1]['chart_preview']
    assert page['view']['chart_only'] and page['next_before']==stamp(2023,1)
    reopened=Store(str(path));assert reopened.stats()['events']==count;reopened.close()
    assert read_count('delta:PAXGUSD','1m',300)==321
    assert read_count('delta:PAXGUSD','12M',300)==2000
