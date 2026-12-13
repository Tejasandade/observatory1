import json

import numpy as np
import pytest

from gold_observatory.kronos_adapter import raw_inputs, summarize, verified_source
from gold_observatory.kronos_study import closed_bars, score, MINUTE, PARENT, CONFIG
from gold_observatory.historical_direction import iso_us


def minutes(n=650):
    dtype=[(k,'int64' if k.endswith('_us') else 'float64') for k in
        ('start_us','end_us','open','high','low','close','volume')]
    rows=np.zeros(n,dtype=dtype)
    rows['start_us']=np.arange(n,dtype='int64')*MINUTE;rows['end_us']=rows['start_us']+MINUTE
    rows['open']=100+np.arange(n)*.01;rows['close']=rows['open']+.005
    rows['high']=rows['close']+.01;rows['low']=rows['open']-.01;rows['volume']=2
    return rows


def test_closed_context_does_not_include_forming_or_future_candles():
    rows=minutes();origin=400*MINUTE
    before=closed_bars(rows,origin)
    rows['high'][400:]=9999;rows['volume'][400:]=999999
    assert np.array_equal(before,closed_bars(rows,origin))
    assert before['end_us'][-1]==origin
    assert before['start_us'][0]==origin-320*MINUTE
    assert (before['volume']==10).all()


def test_closed_context_rejects_gap():
    rows=minutes();rows['start_us'][100]+=MINUTE
    with pytest.raises(ValueError,match='Missing'):closed_bars(rows,400*MINUTE)


def test_input_uses_only_known_calendar_and_missing_turnover_is_zero():
    bars=closed_bars(minutes(),400*MINUTE)
    x,known,future=raw_inputs(bars,PARENT,2)
    assert x.shape==(64,6) and (x[:,5]==0).all()
    assert known.shape==(64,5) and future.shape==(2,5)
    assert future[0,0]==40 and future[1,0]==45


def test_colour_is_second_native_candle_not_remaining_current():
    paths=np.full((4,2,6),100.)
    paths[:,:,1]=105;paths[:,:,2]=95
    paths[:,0,3]=104 # all green CURRENT candles must not affect next truth
    paths[:2,1,3]=99;paths[2,1,3]=101
    result=summarize(paths,horizon=2)
    assert result['counts']==[2,1,1]
    assert sum(result['probabilities'])==pytest.approx(1)
    assert result['valid_ohlc_fraction']==1


def test_colour_minute_rollout_uses_next_open_not_reference_price():
    paths=np.full((2,6,6),100.)
    paths[:,:,1]=110;paths[:,:,2]=90
    paths[:,1,0]=105;paths[:,5,3]=102
    assert summarize(paths)['counts']==[2,0,0]


def test_invalid_decoded_ohlc_not_silently_repaired_or_filtered():
    paths=np.full((2,2,6),100.);paths[:,1,3]=102
    result=summarize(paths,horizon=2)
    assert result['valid_ohlc_fraction']==.5
    assert result['counts']==[0,0,2]


def test_nonfinite_forecast_fails_closed():
    paths=np.full((2,2,6),np.nan)
    with pytest.raises(ValueError):summarize(paths,horizon=2)


def test_source_hash_change_rejected(tmp_path):
    (tmp_path/'source-manifest.json').write_text(json.dumps({'hashes':{'model.bin':'0'*64}}))
    (tmp_path/'model.bin').write_bytes(b'changed')
    with pytest.raises(ValueError,match='hash mismatch'):verified_source(tmp_path)


def test_calibration_does_not_read_test_outcomes():
    cal=iso_us(CONFIG['calibration_start']);test=iso_us(CONFIG['test_start'])
    def record(origin,truth):
        return {'origin_us':origin,'truth':truth,'probabilities':[.2,.1,.7],
            'frequency':[.45,.1,.45],'ensemble':[.4,.1,.5],
            'actual_close':101.,'reference':100.,'next_close_quantiles':[99.,100.,102.],
            'valid_ohlc_fraction':1.}
    records=[record(cal+i*60*MINUTE,2) for i in range(160)]
    records += [record(test+i*60*MINUTE,2) for i in range(500)]
    a=score(records)
    for r in records[160:]:r['truth']=0
    b=score(records)
    assert a['calibration']==b['calibration']
    assert a['primary']['accuracy']!=b['primary']['accuracy']
    assert not a['published'] and not a['live_reliability_established']
