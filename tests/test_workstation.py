import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.drawings import DrawingInput
from gold_observatory.evaluation import simulate, summarize, evaluate
from gold_observatory.features import analyze, MarketEngine
from gold_observatory.methodology import State, selected_leg
from gold_observatory.models import Event, Quote
from gold_observatory.providers import BudgetClient, FeedError
from gold_observatory.signals import PaperEngine, hypothesis
from gold_observatory.storage import Store
from test_core import BASE, event


def setup():
    # Smooth rising series creates a frozen breakout hypothesis.
    rows = [event(i) for i in range(21)]
    last = event(20, close=4021)
    rows[-1] = last
    return last, analyze(rows)


def quote(t, bid, ask, instrument="delta:PAXGUSD"):
    return Event(instrument=instrument, event_us=t, received_us=t, channel="quote", payload=Quote(bid=bid, ask=ask))


def test_hypothesis_risk_geometry_and_no_probability():
    e, f = setup()
    p = hypothesis(f, e.payload)
    assert p and p["stop"] < p["reference_entry"] < p["target"]
    assert p["planned_reward_risk"] >= 2
    assert p["probability"] is None and p["validation"] == "experimental_unvalidated"
    assert hypothesis(analyze([e]), e.payload) is None


def test_paper_backfill_stale_correction_future_rejected():
    e, f = setup()
    store = Store(":memory:")
    for changed, time in [(e.model_copy(update={"historical":True}),e.received_us),
                          (e.model_copy(update={"ingest_revision":1}),e.received_us),
                          (e,e.received_us+200_000_000), (e,e.event_us-1)]:
        paper = PaperEngine(store)
        paper.on_candle(changed, f, time)
        assert not paper.items
    store.close()


def test_paper_fresh_entry_spread_exit_and_instrument_isolation():
    e, f = setup(); store = Store(":memory:"); paper = PaperEngine(store)
    now = e.received_us
    paper.on_candle(e, f, now)
    paper.on_candle(e, f, now+1)
    assert len(paper.items) == 1
    x=paper.items[0]
    paper.on_quote(quote(now-1,4020.99,4021),now)
    paper.on_quote(quote(now+1,4020.99,4021,"tiingo:XAUUSD"),now+1)
    paper.on_quote(quote(now+2,4020,4021),now+2)
    assert x["status"]=="pending"
    paper.on_quote(quote(now+3,4020.99,4021),now+3)
    assert x["status"]=="active" and x["entry"]==4021
    paper.on_quote(quote(now+4,x["stop"]-1,x["stop"]-0.99),now+4)
    assert x["status"]=="stopped" and x["gross_r"] < -1  # gap not filled at ideal stop
    assert len(store.signals())==1
    store.close()


def test_paper_outage_and_restart_never_invent_outcomes():
    e,f=setup(); store=Store(":memory:"); paper=PaperEngine(store); now=e.received_us
    paper.on_candle(e,f,now)
    paper.on_quote(quote(now+1,4020.99,4021),now+1)
    paper.tick(now+50_000_000)
    assert paper.items[0]["status"]=="suspended" and paper.items[0]["exit"] is None
    other=Store(":memory:"); pending=PaperEngine(other);pending.on_candle(e,f,now)
    restored=PaperEngine(other)
    assert restored.items[0]["status"]=="suspended"
    store.close();other.close()


def test_paper_cancel_chase_and_expire():
    e,f=setup();store=Store(":memory:");paper=PaperEngine(store);now=e.received_us
    paper.on_candle(e,f,now)
    paper.on_quote(quote(now+1,4050,4050.01),now+1)
    assert paper.items[0]["status"]=="cancelled"
    fresh=Store(":memory:");p=PaperEngine(fresh);p.on_candle(e,f,now);p.tick(now+121_000_000)
    assert p.items[0]["status"]=="expired"
    store.close();fresh.close()


def test_drawing_crud_version_history_isolation_validation(tmp_path):
    with TestClient(create_app(str(tmp_path/'db.sqlite3'),offline=True)) as client:
        d={"instrument":"delta:PAXGUSD","timeframe":"1m","kind":"rectangle","label":"My zone",
           "anchors":[{"time_us":BASE,"price":4000},{"time_us":BASE+60_000_000,"price":4002}]}
        assert client.post('/api/drawings',json={**d,"anchors":d['anchors'][:1]}).status_code==422
        r=client.post('/api/drawings',json=d);assert r.status_code==201
        identifier=r.json()['id']
        assert client.get('/api/state?instrument=tiingo:XAUUSD').json()['drawings']==[]
        assert client.put('/api/drawings/'+identifier,json={**d,"label":"Updated"}).status_code==200
        assert client.get('/api/state').json()['drawings'][0]['label']=='Updated'
        assert client.post('/api/drawings/'+identifier+'/archive',json={}).status_code==200
        assert client.get('/api/state').json()['drawings']==[]
        assert client.app.state.runtime.store.db.execute('SELECT COUNT(*) FROM drawings').fetchone()[0]==3
        assert client.put('/api/drawings/'+identifier,json=d).status_code==404


def test_mtl_inside_bars_and_bull_bear_mirror():
    machine=State()
    def bar(i,lo,hi,close):
        e=event(i,close=close)
        return e.payload.model_copy(update={"low":lo,"high":hi})
    assert machine.process(bar(0,100,102,101),True) is None
    assert machine.process(bar(1,100.5,101.5,101),True) is None
    assert machine.process(bar(2,101,104,103),True) is None
    found=machine.process(bar(3,103,106,105),True)
    assert found['lower']==102 and found['upper']==103 and found['c1_extreme']==100
    bear=State()
    for b in [bar(0,100,102,101),bar(2,101,104,103),bar(3,103,106,105)]:
        reflected=b.model_copy(update={'high':300-b.low,'low':300-b.high,'close':300-b.close})
        result=bear.process(reflected,False)
    assert result['lower']==197 and result['upper']==198


def test_mtl_overlap_may_confirm_after_b_but_is_never_available_earlier():
    engine=MarketEngine()
    for i in range(40):engine.apply(event(i,close=4000+3*i))
    d={'timeframe':'1m','anchors':[{'time_us':BASE},{'time_us':BASE+10*60_000_000}], 'created_us':BASE+100*60_000_000}
    result=selected_leg(engine,'delta:PAXGUSD',d)
    assert result['zones']
    assert all(z['available_us']>=max(d['created_us'],z['confirmed_us']) and z['start_us']<=BASE+10*60_000_000 for z in result['zones'])
    assert any(z['confirmed_us']>BASE+11*60_000_000 for z in result['zones'])


def test_simulator_delay_ambiguity_costs_and_partition_purge():
    rows=[event(i,close=4000) for i in range(12)]
    rows[4]=rows[4].model_copy(update={'payload':rows[4].payload.model_copy(update={'low':3995,'high':4010})})
    plan={'side':1,'stop':3998,'target':4004,'entry_lower':3999,'entry_upper':4001,'hold_bars':5}
    t=simulate(rows,2,plan,3,len(rows))
    assert t['entry_us']==rows[4].payload.start_us and t['outcome']=='stop' and t['ambiguous_stop_first']
    assert t['net_r']<t['gross_r']==-1
    assert simulate(rows,2,plan,3,7) is None
    rows[3]=event(3,close=4050) # intervening candle price is not the entry
    assert simulate(rows,2,plan,0,len(rows))['entry']==4000
    assert summarize([])['win_rate'] is None


def test_budget_429_blocks_whole_account(monkeypatch):
    monkeypatch.setenv('TIINGO_REQUESTS_PER_HOUR','40')
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(429))) as client:
            budget=BudgetClient(client)
            assert budget.interval==90
            import time
            with pytest.raises(FeedError):await budget.get('https://example.invalid')
            assert budget.next_at-time.monotonic()>3590
    asyncio.run(run())


def test_evaluation_is_reproducible_and_cannot_promote(tmp_path):
    db=tmp_path/'db.sqlite3';store=Store(str(db));engine=MarketEngine()
    for i in range(100):store.ingest(event(i),None,engine)
    store.close()
    report=evaluate(str(db),str(tmp_path/'report'))
    assert len(report['results'])==27 and 'NOT VALIDATED' in report['status']
    assert (tmp_path/'report'/'latest.json').exists()
    assert all(r['sample_gate']=='insufficient' for r in report['results'])
