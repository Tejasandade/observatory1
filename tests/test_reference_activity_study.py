import numpy as np
import pytest
from gold_observatory.reference_activity_study import reference_vector, REF_NAMES
from gold_observatory.activity_candle_model import MINUTE

P=1793133900000000


def fixture():
    dtype=[(k,'i8' if k.endswith('_us') else 'f8') for k in ('start_us','end_us','open','high','low','close','volume')]
    rows=np.zeros(200,dtype=dtype)
    rows['start_us']=P+(np.arange(200,dtype='int64')-100)*MINUTE
    rows['end_us']=rows['start_us']+MINUTE
    rows['open']=rows['close']=100+np.arange(200)*.01
    rows['low']=rows['close']-.1;rows['high']=rows['close']+.1;rows['volume']=10.
    refs={n:rows.copy() for n in ['index','mark','oi','funding']}
    refs['funding']['close']=-.0001
    return rows,refs


def test_reference_features_obey_the_embargo_and_ignore_future_reference_revisions():
    rows,refs=fixture();before=reference_vector(rows,refs,P,4)
    assert len(before)==len(REF_NAMES) and np.isfinite(before).all()
    cutoff=P+3*MINUTE
    for a in refs.values():a['close'][a['end_us']>cutoff]=1e9
    assert np.array_equal(reference_vector(rows,refs,P,4),before)
    refs['index']['close'][refs['index']['end_us']==cutoff]+=1
    assert not np.array_equal(reference_vector(rows,refs,P,4),before)


def test_reference_gaps_and_invalid_open_interest_are_rejected_instead_of_filled():
    rows,refs=fixture();refs['oi']=np.delete(refs['oi'],95)
    with pytest.raises(ValueError):reference_vector(rows,refs,P,4)
    rows,refs=fixture();refs['oi']['close'][95]=0
    with pytest.raises(ValueError):reference_vector(rows,refs,P,4)
