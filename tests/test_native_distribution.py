import math
import numpy as np
import pytest

from gold_observatory.native_distribution import CONTEXT,FEATURE_NAMES,features,target,sample_paths,class_temperature,path_metrics


def bars(n=102):
    result=[]
    for i in range(n):
        price=100+math.sin(i/7)
        result.append(dict(start_us=i*300_000_000,end_us=(i+1)*300_000_000,open=price,high=price+.5,low=price-.5,close=price+.1,volume=10))
    return result


def test_native_target_is_second_unopened_colour_not_mark_direction():
    rows=bars();f=features(rows[:96],300_000_000);assert len(f['values'])==len(FEATURE_NAMES)
    future=rows[96:];future[1].update(open=120,close=119,high=121,low=118)
    values,label=target(future,f['origin_us'],300_000_000,f['mark'],f['scale'])
    assert label==0 and values[2]>0,'Red own body can close ABOVE the issue mark'
    future[1]['close']=120;assert target(future,f['origin_us'],300_000_000,f['mark'],f['scale'])[1]==1
    future[1]['start_us']+=1
    with pytest.raises(ValueError):target(future,f['origin_us'],300_000_000,f['mark'],f['scale'])


def test_features_reject_gaps_and_unknown_volume_without_reading_future():
    rows=bars();f=features(rows[:96],300_000_000);rows[100]['close']=999
    assert features(rows[:96],300_000_000)==f
    rows[50]['volume']=None;assert features(rows[:96],300_000_000) is None
    rows[50]['volume']=10;rows[50]['end_us']+=1;assert features(rows[:96],300_000_000) is None


def test_sampling_retains_intact_paths_and_never_creates_absent_class_support():
    paths=np.arange(28).reshape(4,7);draw=sample_paths(paths,np.array([0,.5,0,.5]),64)
    assert all(any(np.array_equal(r,p) for p in paths[[1,3]]) for r in draw)
    p=class_temperature(np.array([.2,0.,.8]),2.)
    assert p[1]==0 and p.sum()==pytest.approx(1.)
    score=path_metrics(np.zeros((64,7)),np.zeros(7));assert score['joint_coverage']==1 and score['energy']==0


def test_distribution_weights_and_colour_share_the_same_native_paths():
    pytest.importorskip('sklearn')
    from gold_observatory.native_distribution import DistributionForest
    rng=np.random.default_rng(37);x=rng.normal(size=(160,4)).astype('float32');paths=rng.normal(size=(160,7)).astype('float32')
    labels=np.where(paths[:,2]>paths[:,0],2,np.where(paths[:,2]<paths[:,0],0,1))
    forest=DistributionForest(n_estimators=4,max_depth=3,min_samples_leaf=16,n_jobs=1,random_state=37).fit(x,paths,labels)
    leaf=forest.model.apply(x[:1])[0];w,p=forest.weights(leaf,1.5)
    assert w.sum()==pytest.approx(1.) and p.sum()==pytest.approx(1.)
    assert p[2]==pytest.approx(w[paths[:,2]>paths[:,0]].sum())
    assert p[1]==0
