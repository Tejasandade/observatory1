import pytest
from copy import deepcopy

from gold_observatory.forecast_calibration import fit,apply,probabilities


def records(n=400):
    return [dict(id=str(i),origin_end_us=i*60_000_000,label_scored_us=(i+6)*60_000_000,
                 reference=100.,scale=1.,point2=102.,point6=106.,actual_close2=100.5,actual_close6=101.,
                 colour={'up':.9,'flat':.01,'down':.09},direction={'up':.9,'flat':.01,'down':.09},
                 colour_actual='up' if i%2 else 'down',direction_actual='up' if i%2 else 'down') for i in range(n)]


def run():
    return dict(instrument='delta:BTCUSD',timeframe='5m',reference_close=100.,scale=1.,
                points=[dict(step=s,close=100+s,candle_probabilities={'up':.9,'flat':.01,'down':.09},
                             probabilities={'up':.9,'flat':.01,'down':.09}) for s in (2,6)])


def test_calibration_shrinks_false_confidence_without_claiming_trade_permission():
    c=fit(records(),'delta:BTCUSD','5m')
    assert c['heads']['colour']['weight']<.5
    assert c['heads']['colour']['development_calibrated_brier']<c['heads']['colour']['development_raw_brier']
    assert c['split_origins']['prior_end_us']+6*60_000_000<200*60_000_000
    p=apply(c,run(),c['trained_through_us']+1)
    assert probabilities(p['colour']) and probabilities(p['direction'])
    assert all(v['lower']<=v['close']<=v['upper'] for v in p['paths'].values())
    assert p['execution_eligible'] is False and p['promotion_allowed'] is False


def test_wrong_market_future_training_and_invalid_development_are_rejected():
    c=fit(records(),'delta:BTCUSD','5m')
    assert apply(c,run(),c['trained_through_us']-1)['status']=='unavailable'
    wrong=run();wrong['instrument']='delta:PAXGUSD'
    assert apply(c,wrong,c['trained_through_us']+1)['status']=='unavailable'
    bad=records();bad[0]['colour_actual']='unrecognized'
    with pytest.raises(ValueError):fit(bad,'delta:BTCUSD','5m')
    bad=records();bad[0]['scale']=float('nan')
    with pytest.raises(ValueError):fit(bad,'delta:BTCUSD','5m')
    bad=records();bad.append(deepcopy(bad[0]))
    with pytest.raises(ValueError):fit(bad,'delta:BTCUSD','5m')


def test_insufficient_records_do_not_create_a_supported_model():
    c=fit(records(100),'delta:BTCUSD','5m')
    assert c['status']=='insufficient_development'
    assert apply(c,run(),1e12)['status']=='unavailable'
