import json
from copy import deepcopy

import pytest

from gold_observatory.sealed_history_audit import register,load,audit_frame
from gold_observatory.models import digest


def inventory(tmp_path,first=1703808000):
    p=tmp_path/'exposed.json';p.write_text(json.dumps([dict(instrument='delta:BTCUSD',start_s=first,end_s=1800000000)]));return p


def data(n=230):
    return [dict(start_us=i*60_000_000,end_us=(i+1)*60_000_000,open=1000+i-.1,close=1000+i,high=1001+i,low=999+i,
                 received_us=(i+1)*60_000_000,complete=True,price_basis='venue_trades') for i in range(n)]


def predict(context,market,frame,issued,tick):
    assert len(context)<=600 and max(r['end_us'] for r in context)<issued
    last=context[-1];points=[]
    for h in range(1,7):
        value=last['close']+h
        points.append(dict(step=h,start_us=last['end_us']+(h-1)*60_000_000,end_us=last['end_us']+h*60_000_000,
                           unopened_at_issue=h>=2,open=value-.1,high=value+1,low=value-1,close=value,lower=value-5,upper=value+5,
                           candle_deadband=0.,candle_probabilities={'up':.6,'flat':.1,'down':.3},probabilities={'up':.6,'flat':.1,'down':.3},
                           baseline_candle_probabilities={'up':.5,'flat':0.,'down':.5},baseline_probabilities={'up':.5,'flat':0.,'down':.5}))
    return dict(status='experimental',id=digest(context),input_hash=digest(context),points=points,
                selected_origins_us=[context[20]['end_us']],scenarios=[{'id':'up','share':1.,'points':points}],
                reference_close=last['close'],tick_size=tick)


def test_sealing_rejects_seen_period_and_duplicate_reservation(tmp_path):
    p=inventory(tmp_path);directory=tmp_path/'sealed-history-first';spec=register(directory,[p])
    assert load(directory)==spec
    with pytest.raises(ValueError):register(tmp_path/'sealed-history-second',[p])
    other=tmp_path/'different';other.mkdir();seen=inventory(other,first=1703000000)
    with pytest.raises(ValueError):register(other/'sealed-history-seen',[seen])
    target=directory/'protocol.json';target.write_text(target.read_text().replace('"verified_tick_size": 0.5','"verified_tick_size": 1.0'))
    with pytest.raises(ValueError):load(directory)


def test_future_prices_change_outcome_but_cannot_change_issued_forecast(tmp_path):
    spec=register(tmp_path/'sealed-history-test',[inventory(tmp_path)]);original=data();a=[];b=[]
    first=audit_frame(original,'1m',spec,emit=a.append,predictor=predict)
    changed=deepcopy(original);changed[212].update(close=900,low=899)
    second=audit_frame(changed,'1m',spec,emit=b.append,predictor=predict)
    assert first['resolved_origins']==second['resolved_origins']==1
    assert a[0]['input_hash']==b[0]['input_hash'] and a[0]['actual']!=b[0]['actual']
    assert first['status']==second['status']=='not_established'


def test_future_training_labels_and_missing_target_intervals_fail_closed(tmp_path):
    spec=register(tmp_path/'sealed-history-test',[inventory(tmp_path)])
    def leaking(*args):
        p=predict(*args);p['selected_origins_us']=[args[0][-1]['end_us']];return p
    with pytest.raises(ValueError,match='Future label'):audit_frame(data(),'1m',spec,predictor=leaking)
    broken=data();broken[212]['start_us']+=1
    result=audit_frame(broken,'1m',spec,predictor=predict)
    assert result['resolved_origins']==0 and result['unknown_or_warmup']==1


def test_real_live_forecaster_runs_through_the_frozen_scoring_adapter(tmp_path):
    spec=register(tmp_path/'sealed-history-real',[inventory(tmp_path)])
    spec['origin_start_index']=599
    recorded=[];result=audit_frame(data(606),'1m',spec,emit=recorded.append)
    assert result['resolved_origins']==1 and len(recorded)==1
    assert recorded[0]['actual']=='up' and recorded[0]['target_end_us']==602*60_000_000
    assert result['status']=='not_established'
