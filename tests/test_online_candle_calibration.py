import pytest
from gold_observatory.online_candle_calibration import CandleCalibration, DAY


def test_updates_require_closed_received_outcomes_and_cannot_rewrite_the_past():
    model=CandleCalibration(minimum=1)
    with pytest.raises(ValueError):model.observe([.45,.1,.45],2,100,99)
    model.observe([.45,.1,.45],2,100,110)
    with pytest.raises(ValueError):model.predict([.45,.1,.45],109)
    with pytest.raises(ValueError):model.observe([.45,.1,.45],0,90,100)
    assert model.predict([.45,.1,.45],110)[2]>.45


def test_frequency_adaptation_is_bounded_expires_and_retains_normalized_odds():
    model=CandleCalibration(minimum=2,maximum=4,strength=1.)
    p=[.6,.1,.3]
    model.observe(p,2,1,1)
    assert model.predict(p,1)==p
    for i in range(2,10):model.observe(p,2,i,i)
    q=model.predict(p,10)
    assert len(model.rows)==4 and sum(q)==pytest.approx(1.)
    assert q[2]>p[2] and all(0<v<1 for v in q)
    assert model.predict(p,8*DAY)==p


def test_calibration_rejects_invalid_distributions():
    model=CandleCalibration()
    for p in [[.4,.4,.4],[float('nan'),0,1],[-.1,.1,1]]:
        with pytest.raises(ValueError):model.predict(p,100)
