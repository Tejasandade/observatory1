import copy
import pytest
from fastapi.testclient import TestClient
from gold_observatory.replay import ReplayInput,simulate_replay,advance_trade,fill_candidate
from gold_observatory.performance import metrics,grouped
from gold_observatory.models import iso_us
from gold_observatory.app import create_app
from gold_observatory.entry_assistant import ThesisInput,explain
from test_autonomous import bar

BASE=iso_us('2026-10-05T00:00:00Z')


def config(**kw):
    return ReplayInput(instrument='delta:BTCUSD',timeframe='1m',before=BASE+100*60_000_000,tick_size=.01,**kw)


def bars():
    result=[bar(i).payload.model_dump() for i in range(20)]
    result += [bar(20,o=95,h=97,l=94,c=96.5).payload.model_dump(),bar(21,o=96.5,h=98,l=96,c=97.2).payload.model_dump(),bar(22,o=97.5,h=99,l=97,c=98).payload.model_dump()]
    return result


def test_prefix_invariance_and_next_open_entry():
    rows=bars();prefix=simulate_replay(rows[:22],config())
    full=simulate_replay(rows,config())
    assert prefix['timeline']==full['timeline'][:22]
    assert not prefix['trades']
    assert len(full['trades'])==1
    assert full['trades'][0]['signal_us']==rows[21]['end_us']
    assert full['trades'][0]['entry_us']==rows[22]['start_us']
    assert full['trades'][0]['entry']==97.5
    later=rows+[bar(23,o=98,h=110,l=90,c=105).payload.model_dump()]
    extended=simulate_replay(later,config())
    assert extended['timeline'][:23]==full['timeline']


def trade():
    return dict(id='x',side='long',timeframe='1m',family='test',plan={'stop':95,'target':105},entry=100,risk=5,
                entry_us=BASE,outcome='open',net_r=None,held=0,last_end_us=BASE,ambiguous=False)


def candle(**kw):
    return dict(start_us=BASE,end_us=BASE+60_000_000,open=100,high=106,low=94,close=101,**kw)


def test_ambiguous_unknown_and_gap_open_precedence():
    s=config(costs=1,spread=.2,slippage=.1)
    result=advance_trade(trade(),candle(),s)
    assert result['ambiguous'] and result['net_r'] is None
    b=candle();b['open']=94
    result=advance_trade(trade(),b,s)
    assert result['outcome']=='stop' and not result['ambiguous'] and result['exit']==pytest.approx(93.8)
    b=candle();b['start_us']+=60_000_000;b['end_us']+=60_000_000
    assert advance_trade(trade(),b,s)['outcome']=='unknown_gap'
    assert metrics([result,{'ambiguous':True,'net_r':999}])['resolved']==1


def test_costs_short_side_and_next_open_rejections():
    candidate={'id':'x','side':'short','family':'test','timeframe':'1m','plan':{'stop':105,'target':90,'entry_low':99,'entry_high':101}}
    t,reason=fill_candidate(candidate,candle(),config(costs=1,spread=.2,slippage=.1,minimum_rr=1))
    assert reason is None and t['entry']==pytest.approx(99.8)
    b=candle();b.update(high=101,low=89,close=90)
    advance_trade(t,b,config(costs=1,spread=.2,slippage=.1))
    assert t['outcome']=='target' and t['exit']==pytest.approx(90.1)
    assert t['net_r']==pytest.approx((99.8-90.1-1)/(105-99.8+1))
    assert fill_candidate(candidate,candle(),config(costs=50))[0] is None


def test_performance_excludes_ambiguity_and_sorts_chronologically():
    rows=[{'id':'a','net_r':2,'exit_us':3,'family':'a','timeframe':'4h','horizon':'swing'},
          {'id':'b','net_r':-1,'exit_us':1,'family':'a','timeframe':'4h','horizon':'swing'},
          {'id':'c','net_r':-2,'exit_us':2,'family':'b','timeframe':'1m','horizon':'scalp'},
          {'net_r':100,'ambiguous':True},{'net_r':None,'outcome':'unknown_gap'}]
    m=metrics(rows)
    assert m['resolved']==3 and m['sum_net_r']==-1 and m['max_drawdown_r']==3
    assert m['unknown']==1 and m['ambiguous']==1
    assert len(grouped(rows))==3


def test_swing_thesis_and_checks_are_not_probabilities():
    t=ThesisInput(instrument='delta:PAXGUSD',label='Swing',side='long',timeframe='4h',horizon='swing',lower=95,upper=96,invalidation=90,target=110).model_dump()
    s={'stage':'watching','reason':'Waiting','assessed_us':BASE,'touch':None,'reaction':None,'confirmation':None,'plan':None}
    x=explain(t,s,BASE,False,False)
    assert x['confirmation_timeframe']=='4h'
    assert next(c for c in x['checks'] if c['label']=='Round-trip costs')['status']=='blocked'
    assert not any('probability' in k for k in x)


def test_replay_api_is_read_only_and_bounds_work():
    with TestClient(create_app(':memory:',offline=True)) as client:
        rt=client.app.state.runtime;before=rt.store.stats()['events']
        body=config().model_dump();body['instrument']='delta:PAXGUSD'
        # A deliberately empty local cache avoids depending on the workstation's archive.
        import os
        from unittest.mock import patch
        with patch.dict(os.environ,{'GOLD_CANDLE_CACHE':'missing-cache','GOLD_RESEARCH_DB':'missing-research'}):
            result=client.post('/api/replay',json=body)
        assert result.status_code==200 and result.json()['bars']==[]
        assert rt.store.stats()['events']==before and not rt.autonomous.items
        assert client.post('/api/replay',json={**body,'limit':601}).status_code==422
        assert client.get('/api/performance?instrument=delta:PAXGUSD').status_code==200


@pytest.mark.parametrize('frame,seconds',[('4h',14400),('1d',86400)])
def test_higher_frame_thesis_replay_uses_later_confirmation_and_next_open(frame,seconds):
    rows=[bar(i,o=102,h=103,l=101,c=102).payload.model_dump() for i in range(35)]
    for i,(o,h,l,c) in enumerate([(99.5,101,98.5,100.5),(100.5,102,100.2,101.5),(101.5,102.5,101,102)],32):
        rows[i].update(open=o,high=h,low=l,close=c)
    for i,row in enumerate(rows):row.update(timeframe=frame,start_us=BASE+i*seconds*1_000_000,end_us=BASE+(i+1)*seconds*1_000_000)
    thesis=ThesisInput(instrument='delta:BTCUSD',label='Higher frame test',side='long',horizon='swing',timeframe=frame,lower=99,upper=100,invalidation=95,target=120,cost_allowance=.1)
    settings=ReplayInput(instrument='delta:BTCUSD',timeframe=frame,before=rows[-1]['end_us'],tick_size=.01,costs=.1,thesis=thesis)
    result=simulate_replay(rows,settings)
    assert len(result['trades'])==1
    assert result['trades'][0]['signal_us']==rows[33]['end_us']
    assert result['trades'][0]['entry_us']==rows[34]['start_us']
    assert result['trades'][0]['timeframe']==frame and result['trades'][0]['horizon']=='swing'
    prefix=simulate_replay(rows[:34],settings)
    assert prefix['timeline']==result['timeline'][:34] and not prefix['trades']


def test_forward_performance_counts_only_latest_paper_state_and_current_market():
    from gold_observatory.storage import Store
    from gold_observatory.performance import forward_report
    store=Store(':memory:')
    row={'id':'paper','instrument':'delta:PAXGUSD','family':'test','timeframe':'4h','horizon':'swing',
         'stage':'paper_active','updated_us':BASE,'paper':{'risk':10,'additional_cost':1,'net_r':None}}
    store.save_autonomous(row)
    row.update(stage='target_reached',updated_us=BASE+1);row['paper'].update(net_r=1.5,exit_us=BASE+1);store.save_autonomous(row)
    result=forward_report(store,'delta:PAXGUSD')
    assert result['summary']['resolved']==result['summary']['total']==1
    assert result['groups'][0]['mean_net_r']==1.5
    assert forward_report(store,'delta:BTCUSD')['summary']['total']==0
    store.close()
