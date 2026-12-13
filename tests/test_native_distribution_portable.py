import hashlib
import json

import numpy as np
import pytest

from gold_observatory.native_distribution import DistributionForest,FEATURE_NAMES
from gold_observatory.native_distribution_score import save_model
from gold_observatory.native_distribution_portable import load


def test_numeric_export_matches_leaf_routing_and_conditional_probabilities(tmp_path):
    pytest.importorskip('sklearn')
    rng=np.random.default_rng(37);x=rng.normal(size=(200,len(FEATURE_NAMES))).astype('float32');paths=rng.normal(size=(200,7)).astype('float32')
    labels=np.where(paths[:,2]>paths[:,0],2,0).astype('int8')
    original=DistributionForest(n_estimators=4,max_depth=4,min_samples_leaf=8,n_jobs=1,random_state=37).fit(x,paths,labels);original.x=x
    sha=save_model(original,tmp_path,'5m');dsha=hashlib.sha256((tmp_path/'5m-donors.npz').read_bytes()).hexdigest()
    portable=load(tmp_path,'5m',sha,dsha)
    inputs=np.concatenate([x[:8],rng.normal(size=(8,len(FEATURE_NAMES))).astype('float32')])
    a=original.model.apply(inputs);b=portable.model.apply(inputs);np.testing.assert_array_equal(a,b)
    for left,right in zip(a,b):
        w,p=original.weights(left,1.5);pw,pp=portable.weights(right,1.5)
        np.testing.assert_allclose(w,pw,atol=1e-12);np.testing.assert_allclose(p,pp,atol=1e-12)
    with pytest.raises(ValueError):load(tmp_path,'5m',sha,'0'*64)
    spec=json.loads((tmp_path/'5m-forest.json').read_bytes());spec['trees'][0]['left'][0]=0
    raw=json.dumps(spec).encode();(tmp_path/'5m-forest.json').write_bytes(raw)
    with pytest.raises(ValueError):load(tmp_path,'5m',hashlib.sha256(raw).hexdigest(),dsha)
