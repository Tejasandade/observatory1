import json

import numpy as np

from gold_observatory.flow_forecast import validate
from gold_observatory.flow_study import FEATURE_NAMES,register,train
from gold_observatory.forecast_study import partition
from gold_observatory.minute_features import PARENT
from tests.test_advanced_minute import advanced_bundle
from tests.test_minute_forecast import minutes


def test_flow_controls_have_identical_dates_and_purged_labels():
    from threadpoolctl import threadpool_limits
    rng=np.random.default_rng(23);x=rng.normal(size=(1200,len(FEATURE_NAMES)))
    y=np.where(x[:,65]>.2,2,np.where(x[:,65]<-.2,0,1)).astype('int8')
    origins=1791400000000000+np.arange(len(x),dtype='int64')*PARENT
    data={'x':x,'targets':y,'origins':origins,'label_ends':origins+2*PARENT}
    fit,cal=partition(data,.65,.8);_,test=partition(data,.8,1.)
    assert data['label_ends'][fit].max()<data['origins'][cal].min()
    assert data['label_ends'][cal].max()<data['origins'][test].min()
    incumbent=advanced_bundle(minutes(600))
    with threadpool_limits(limits=1):result=train(data,incumbent,.01,progress=lambda *a,**k:None)
    validate(result)
    assert not result['test']['directional_advantage_established']
    assert result['promotion_status']=='prospective_shadow_only' and not result['execution_eligible']
    assert set(result['selection'])=={'price_logistic','price_trees','flow_logistic','flow_trees'}


def test_experiment_identity_includes_verified_tick_and_frozen_control(tmp_path):
    m={'study_id':'price','sha256':'hash'}
    a,directory=register(tmp_path,m,.01);b,_=register(tmp_path,m,.1)
    assert a!=b
    assert json.loads((directory/'plan.json').read_text())['verified_tick_size']==.01
