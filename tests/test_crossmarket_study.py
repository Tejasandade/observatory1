import numpy as np
import pytest

from gold_observatory.crossmarket_features import cross_vector,chronos_context,NAMES,MINUTE
from gold_observatory.spot_history import parse
from gold_observatory.chronos_worker import from_quantiles


def rows(n=1000):
    names=['start_us','end_us','open','high','low','close','volume','quote_volume','trades','taker_buy_base','taker_buy_quote']
    a=np.zeros(n,dtype=[(k,'int64' if k in ('start_us','end_us','trades') else 'float64') for k in names])
    a['start_us']=np.arange(n,dtype='int64')*MINUTE;a['end_us']=a['start_us']+MINUTE
    a['open']=100+np.sin(np.arange(n)/17);a['close']=a['open']+.01
    a['high']=a['close']+.05;a['low']=a['open']-.05;a['volume']=10;a['quote_volume']=1000
    a['trades']=10;a['taker_buy_base']=6;a['taker_buy_quote']=600
    return a


def test_spot_parser_microseconds_and_units():
    a=parse(b'1769904000000000,100,102,99,101,10,1769904059999999,1005,20,6,603,0\n')
    assert a['end_us'][0]-a['start_us'][0]==MINUTE
    assert a['taker_buy_base'][0]==6 and a['quote_volume'][0]==1005


def test_spot_parser_rejects_impossible_taker_volume():
    with pytest.raises(ValueError,match='exceeds'):
        parse(b'1769904000000000,100,102,99,101,10,1769904059999999,1005,20,11,603,0\n')


def test_spot_features_use_one_minute_lag_and_ignore_future():
    d=rows();s=rows();origin=600*MINUTE
    before=cross_vector(d,s,origin)
    # Spot ending at minute four is not yet usable under the fixed lag rule.
    s['close'][603:]=999;s['taker_buy_base'][603:]=0
    d['close'][604:]=888
    assert np.array_equal(before,cross_vector(d,s,origin))
    assert len(before)==len(NAMES)==24
    s['close'][602]+=.5
    assert not np.array_equal(before,cross_vector(d,s,origin))


def test_cross_features_reject_gap():
    d=rows();s=rows();s['start_us'][550]+=MINUTE
    with pytest.raises(ValueError,match='grid'):cross_vector(d,s,600*MINUTE)


def test_chronos_current_target_unknown_next_target_not_supplied():
    d=rows();s=rows();origin=600*MINUTE
    target,cov=chronos_context(d,s,origin)
    assert target.shape==(64,) and np.isnan(target[-1]) and np.isfinite(target[:-1]).all()
    assert cov.shape==(6,64)
    d['close'][604:]=10000;s['close'][603:]=20000
    t2,c2=chronos_context(d,s,origin)
    assert np.array_equal(target,t2,equal_nan=True) and np.array_equal(cov,c2)
    d['close'][603]+=.2
    assert not np.array_equal(cov,chronos_context(d,s,origin)[1])


def test_current_prefix_keeps_native_time_slot():
    d=rows();s=rows();target,cov=chronos_context(d,s,600*MINUTE)
    assert target[-2]==pytest.approx(d['close'][599]-d['open'][595],abs=1e-6)
    assert cov[0,-1]==pytest.approx(d['close'][603]-d['open'][600],abs=1e-6)
    assert cov[3,-1]==pytest.approx(.2)


def test_direct_body_quantiles_convert_to_colour_probabilities():
    p=from_quantiles([-2,-1,0,1,2],[.1,.3,.5,.7,.9])
    assert p.sum()==pytest.approx(1) and p[0]==pytest.approx(p[2])
    assert p[1]>0


def test_quantile_rearrangement_fixed_and_nonfinite_rejected():
    assert np.allclose(from_quantiles([1,-1,0],[.1,.5,.9]),from_quantiles([-1,0,1],[.1,.5,.9]))
    with pytest.raises(ValueError):from_quantiles([0,np.nan,1],[.1,.5,.9])


def test_impressive_small_coverage_cannot_pass(monkeypatch):
    from gold_observatory import crossmarket_study as c
    monkeypatch.setattr(c,'evidence',lambda *args:{'reasons':[],'selected_coverage':.01,
        'paired_family_adjusted_7day_intervals':{},'historical_criteria_passed':True,
        'live_reliability_established':False})
    result=c.assess(None,None,None,None,None)
    assert not result['historical_criteria_passed']
    assert result['reasons']==['selected_coverage_below_five_percent']


def test_unavailable_older_period_stops_before_download(monkeypatch,capsys):
    from gold_observatory import blind_next_study as b
    import sys,json
    monkeypatch.setattr(sys,'argv',['blind','--download'])
    def forbidden(*args):raise AssertionError('Unavailable data must not start a new study or download')
    monkeypatch.setattr(b,'precommit',forbidden);monkeypatch.setattr(b,'prepare',forbidden)
    b.main();result=json.loads(capsys.readouterr().out)
    assert result['status']=='confirmation_period_unavailable' and result['download_started'] is False


def test_foundation_temperature_never_uses_test_truth(tmp_path):
    import json
    from gold_observatory import crossmarket_study as c
    cal_start=c.iso_us(c.CONFIG['foundation']['calibration_start'])
    test_start=c.iso_us(c.CONFIG['foundation']['test_start'])
    origins=np.concatenate([cal_start+np.arange(160,dtype='int64')*60*MINUTE,
        test_start+np.arange(1008,dtype='int64')*60*MINUTE])
    truth=np.full(len(origins),2,dtype='int8')
    freq=np.repeat([[.45,.1,.45]],len(origins),axis=0)
    control=np.repeat([[.4,.1,.5]],len(origins),axis=0)
    raw=np.repeat([[.2,.05,.75]],len(origins),axis=0)
    (tmp_path/'plan.json').write_text(json.dumps({'config':c.CONFIG}))
    def save():np.savez_compressed(tmp_path/'foundation-inputs.npz',origins=origins,truth=truth,
        frequency=freq,price_control=control,crossmarket=control)
    save();np.savez_compressed(tmp_path/'foundation-output.npz',origins=origins,price=raw,cross=raw)
    before=c.foundation_score(tmp_path)
    truth[160:]=0;save();after=c.foundation_score(tmp_path)
    for name in ('price','cross'):
        assert before[name]['temperature']==after[name]['temperature']
        assert before[name]['primary']['accuracy']!=after[name]['primary']['accuracy']
    assert before['published'] is False
