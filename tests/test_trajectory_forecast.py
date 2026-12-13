import asyncio
import copy
import gzip
import hashlib
import json
import math

import pytest

from gold_observatory.trajectory_forecast import (CONTEXT,FEATURE_NAMES,KEYS,MINUTE,PERIOD,SCHEMA,
    TrajectoryModels,features,forecast,scenarios)
from gold_observatory.forecast import ForecastEngine,scores,summarize
from gold_observatory.models import iso_us
from gold_observatory.storage import Store

P=iso_us('2026-10-25T12:00:00Z')


def rows(phase=2):
    result=[];price=1000.
    for i in range(CONTEXT+phase):
        o=price;price+=math.sin(i*.7)*.2
        start=P+(i-CONTEXT)*MINUTE
        result.append(dict(start_us=start,end_us=start+MINUTE,received_us=start+MINUTE+10,
            open=o,high=max(o,price)+.1,low=min(o,price)-.1,close=price,volume=100.,
            complete=True,timeframe='1m',price_basis='venue_trades',event_id=str(i)))
    return result


def bundle():
    n=len(FEATURE_NAMES);library=[]
    for i in range(70):
        label=i%3;change=(-.5,0.,.5)[label];path=[];previous=0.
        for step in range(6):
            close=previous+change
            path.append([previous,max(previous,close)+.4,min(previous,close)-.4,close]);previous=close
        library.append(dict(parent_us=P-20*86400_000_000+i*6*PERIOD,label=label,
            features=[[0.]*n for _ in range(5)],marks=[0.]*5,path=path))
    return dict(schema=SCHEMA,id='fixture',instrument='delta:BTCUSD',tick_size=.5,feature_names=FEATURE_NAMES,
        history_end_us=P-86400_000_000,history_fingerprint='fixture',mean=[0.]*n,std=[1.]*n,
        low=[-1000.]*n,high=[1000.]*n,evidence={},execution_eligible=False,library=library,
        head=dict(model=dict(kind='logistic',classes=[0,1,2],mean=[0.]*n,scale=[1.]*n,
            coefficients=[[0.]*n for _ in range(3)],intercepts=[math.log(.2),math.log(.1),math.log(.7)]),
            temperature=1.,weight=1.,prior=[.4,.2,.4]),envelope_padding={str(i):.3 for i in range(5)})


def test_features_use_first_traded_open_and_reject_gaps_or_ambiguous_volume():
    r=rows();r[-2].update(open=999.,high=999.,low=999.,close=999.,volume=0.)
    f=features(r[:CONTEXT],r[CONTEXT:],P)
    assert f['opening']==r[-1]['open'] and f['has_trade']
    assert len(f['values'])==len(FEATURE_NAMES)==41
    assert features(r[:CONTEXT-1],r[CONTEXT:],P) is None
    r[-2]['high']=1000
    assert features(r[:CONTEXT],r[CONTEXT:],P) is None
    r=rows();r[-1]['volume']=None
    assert features(r[:CONTEXT],r[CONTEXT:],P) is None


def test_forecast_has_correct_targets_coherent_class_mass_and_ordered_envelope():
    b=bundle();r=rows();now=P+130*1_000_000
    run=forecast(b,r,now,.5)
    assert not run['execution_eligible'] and not run['directional_accuracy_established']
    assert run['as_of_us']==P+120*1_000_000 and run['first_unopened_step']==2
    p=run['points'][1]
    assert (p['start_us'],p['end_us'])==(P+PERIOD,P+2*PERIOD)
    assert p['candle_probabilities']==pytest.approx(dict(down=.2,flat=.1,up=.7))
    assert sum(s['share'] for s in run['scenarios'])==pytest.approx(1.)
    assert run['effective_sample_count']>=12
    for p in run['points']:
        assert p['lower']<=p['close']<=p['upper']
        assert p['low']<=min(p['open'],p['close'])<=max(p['open'],p['close'])<=p['high']
        assert sum(p['candle_probabilities'].values())==pytest.approx(1.)
        assert sum(p['probabilities'].values())==pytest.approx(1.)


def test_future_prices_and_future_receipts_do_not_change_issue():
    r=rows();b=bundle();now=P+130_000_000
    expected=forecast(b,r,now,.5)
    future=rows(4)[CONTEXT+2:]
    for item in future:
        for key in KEYS:item[key]*=10
    revised={**r[-1],'received_us':now+1,'close':999999}
    assert forecast(b,r+future+[revised],now,.5)==expected
    with pytest.raises(ValueError,match='fresh minute'):forecast(b,r[:-2],now,.5)
    with pytest.raises(ValueError,match='tick'):forecast(b,r,now,.1)
    b['history_end_us']=now+1
    with pytest.raises(ValueError,match='serving window'):forecast(b,r,now,.5)


def test_empty_current_prefix_keeps_unknown_future_traded_open_in_scenarios():
    r=rows();price=r[CONTEXT-1]['close']
    for item in r[CONTEXT:]:item.update(open=price,high=price,low=price,close=price,volume=0.)
    f=features(r[:CONTEXT],r[CONTEXT:],P);assert not f['has_trade']
    b=bundle()
    for item in b['library']:
        item['path'][0]=[.1,.9,-.3,.2]
    result=scenarios(b,f,P,P+130_000_000)
    assert all(s['points'][0]['open']>price for s in result['scenarios'])


def test_artifacts_hash_dimensions_and_numeric_tree_paths_fail_closed(tmp_path):
    b=bundle();raw=gzip.compress(json.dumps(b).encode());(tmp_path/'model.gz').write_bytes(raw)
    manifest={'models':{'delta:BTCUSD':dict(file='model.gz',id='fixture',sha256=hashlib.sha256(raw).hexdigest())}}
    (tmp_path/'current.json').write_text(json.dumps(manifest))
    engine=TrajectoryModels(tmp_path);engine.refresh();assert engine.bundles
    (tmp_path/'model.gz').write_bytes(b'corrupt')
    engine.stamp=None;engine.refresh();assert not engine.bundles
    assert engine.snapshot('delta:BTCUSD','5m',P)['status']=='unavailable'


def test_frozen_checkpoints_and_path_maturity_are_separate_from_short_ui_expiry():
    store=Store(':memory:');now=[P+130_000_000];worker=ForecastEngine(store,clock=lambda:now[0])
    worker.joint_model.bundles['delta:BTCUSD']=bundle()
    asyncio.run(worker.update_joint('delta:BTCUSD',rows(),.5))
    run=worker.joint_model.snapshot('delta:BTCUSD','5m',now[0]);assert run['id']
    changed=rows();changed[-1]['close']+=.01;changed[-1]['high']+=.01;changed[-1]['event_id']='revision'
    asyncio.run(worker.update_joint('delta:BTCUSD',changed,.5))
    assert worker.joint_model.cache['delta:BTCUSD']['input_hash']==run['input_hash']
    now[0]=P+230_000_000
    asyncio.run(worker.update('delta:BTCUSD','5m',[],.5))
    assert worker.journal.pending('delta:BTCUSD','5m')
    assert worker.joint_model.snapshot('delta:BTCUSD','5m',now[0])['status']=='input_stale'
    store.close()


def test_literal_colour_scoring_does_not_reintroduce_a_one_tick_neutral_band():
    run=forecast(bundle(),rows(),P+130_000_000,.5);p=run['points'][1]
    candle=dict(start_us=p['start_us'],end_us=p['end_us'],open=1000.,close=1000.1)
    result=scores({**run,'points':[p]},[candle]);r=result['scores'][0]
    assert r['candle_actual']=='up' and r['candle_correct']
    assert summarize([result])['candle_accuracy']==1.
    legacy=copy.deepcopy(run);legacy.pop('candle_deadband')
    legacy['points']=[{k:v for k,v in p.items() if k!='candle_deadband'}]
    assert scores(legacy,[candle])['scores'][0]['candle_actual']=='flat'
