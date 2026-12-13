import math
import pytest

from gold_observatory.activity_candle_model import CONTEXT, FEATURE_NAMES, MINUTE, features, predict, target

PARENT = 1793133900000000


def candle(start, opening=100., close=100.1, volume=10.):
    return dict(start_us=start,end_us=start+MINUTE,open=opening,close=close,
                high=max(opening,close),low=min(opening,close),volume=volume)


def test_literal_native_target_does_not_train_on_carried_open_or_tick_neutral_band():
    rows=[candle(PARENT,99.,99.,0.),candle(PARENT+MINUTE,101.,101.2),
          candle(PARENT+2*MINUTE,101.2,100.8),candle(PARENT+3*MINUTE,100.8,100.5),
          candle(PARENT+4*MINUTE,100.5,100.)]
    result=target(rows,.01)
    assert result['open']==101. and result['close']==100.
    assert result['label']==0 and result['legacy_label']==2 and result['changed_open']
    assert result['traded_minutes']==4
    rows=[candle(PARENT+i*MINUTE,100.,100.) for i in range(5)]
    rows[-1]=candle(PARENT+4*MINUTE,100.,100.01)
    assert target(rows,.01)['label']==2
    assert target(rows,.01)['legacy_label']==1


def test_target_rejects_gaps_missing_volume_and_inconsistent_empty_bars():
    rows=[candle(PARENT+i*MINUTE) for i in range(5)]
    for changed in [rows[:4],[*rows[:2],{**rows[2],'start_us':PARENT},*rows[3:]],
                    [{**r,'volume':None} for r in rows],[{**r,'volume':0.} for r in rows]]:
        with pytest.raises(ValueError):target(changed,.01)
    empty=[candle(PARENT+i*MINUTE,100.,100.,0.) for i in range(5)]
    assert target(empty,.01)['label']==1


def test_activity_features_are_causal_finite_and_measure_empty_minutes_directly():
    context=[candle(PARENT-(CONTEXT-i)*MINUTE,100.,100.+i*.001) for i in range(CONTEXT)]
    prefix=[candle(PARENT+i*MINUTE,100.,100.,0.) for i in range(4)]
    f=features(context,prefix,PARENT)
    assert len(f['values'])==len(FEATURE_NAMES)
    assert all(math.isfinite(v) for v in f['values'])
    assert f['values'][FEATURE_NAMES.index('empty_fraction_5')]==.8
    assert f['values'][FEATURE_NAMES.index('prefix_no_execution')]==1.
    assert f['values'][FEATURE_NAMES.index('trailing_empty_fraction')]==4/240
    assert f['as_of_us']==PARENT+4*MINUTE
    assert features(context,prefix+[candle(PARENT+4*MINUTE)],PARENT) is None
    assert features(context[1:],prefix,PARENT) is None
    assert features(context,[{**prefix[0],'end_us':PARENT+2*MINUTE}],PARENT) is None


def test_hurdle_prediction_is_one_distribution_and_changes_with_flat_and_direction_heads():
    head=dict(flat_model={'kind':'prior','probabilities':[.7,.3,0.]},
              direction_model={'kind':'prior','probabilities':[.4,0.,.6]},flat_temperature=1.,direction_temperature=1.)
    result=predict(head,[0.]*len(FEATURE_NAMES))
    assert result==pytest.approx(dict(down=.28,flat=.3,up=.42))
    assert sum(result.values())==pytest.approx(1.)
    head['flat_model']['probabilities']=[.05,.95,0.]
    result=predict(head,[0.]*len(FEATURE_NAMES))
    assert result['flat']==pytest.approx(.95)
    assert result['up']<.05 and result['down']<.05
