import math

import pytest

from gold_observatory.structure_candle_model import aggregate, closed_state, features, FEATURE_NAMES, MINUTE


def bar(i, high, low=90, close=95):
    return dict(start_us=i*5*MINUTE,end_us=(i+1)*5*MINUTE,open=95,high=high,low=low,close=close)


def test_pivots_enter_only_after_right_closes_and_break_once():
    bars=[bar(i,h) for i,h in enumerate([100,102,110,105,104,106,112,113])]
    assert closed_state(bars[:4])['high'] is None
    assert closed_state(bars[:5])['high']==(2,110)
    bars[6]['close']=111;bars[7]['close']=112
    state=closed_state(bars)
    assert state['direction']==1 and state['break_at']==6
    assert closed_state(bars[:6])['direction']==0


def test_sweep_ambiguity_is_not_assigned_an_invented_intrabar_order():
    bars=[bar(i,h,l) for i,(h,l) in enumerate([(100,90),(102,88),(110,80),(105,85),(104,86),(112,78)])]
    state=closed_state(bars)
    assert state['sweep_at']==5 and state['sweep']==0
    with pytest.raises(ValueError):closed_state([bars[0],bars[2]])


def test_closed_context_features_cannot_see_unopened_candles_or_confirm_from_prefix():
    parent=300*MINUTE
    context=[]
    for i in range(240):
        start=parent-(240-i)*MINUTE;price=100+math.sin(i/8)
        context.append(dict(start_us=start,end_us=start+MINUTE,open=price,high=price+.2,low=price-.2,close=price+.1,volume=1))
    prefix=[dict(start_us=parent,end_us=parent+MINUTE,open=101,high=102,low=100,close=101.5,volume=3)]
    before=features(context,[],parent);after=features(context,prefix,parent)
    assert len(after['values'])==len(FEATURE_NAMES) and all(math.isfinite(v) for v in after['values'])
    # Prefix mark changes distances; confirmation direction/age is frozen.
    for n in ('break_direction','break_age','change_direction','change_age','sweep_direction','sweep_age'):
        for frame in (5,15):
            at=FEATURE_NAMES.index(f'structure_{frame}m_{n}')
            assert before['values'][at]==after['values'][at]
    context[-1]={**context[-1],'end_us':parent+MINUTE}
    assert features(context,prefix,parent) is None


def test_aggregation_ignores_carried_price_open_and_incomplete_grid():
    rows=[dict(start_us=i*MINUTE,end_us=(i+1)*MINUTE,open=10,high=10,low=10,close=10,volume=0) for i in range(5)]
    rows[3].update(open=12,high=13,low=11,close=12,volume=2)
    result=aggregate(rows,5)
    assert result[0]['open']==12 and result[0]['low']==11
    assert aggregate(rows[:-1],5)==[]
