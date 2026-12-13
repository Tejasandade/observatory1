import copy
import gzip
import hashlib
import json
import math

import pytest

from gold_observatory.minute_features import FEATURE_NAMES, MINUTE, PARENT, prefix_features
from gold_observatory.minute_forecast import MinuteForecast, validate
from gold_observatory.storage import Store


def minutes(n=100,start=1_790_000_100_000_000):
    start=start//PARENT*PARENT
    rows=[];close=4100.
    for i in range(n):
        opening=close;close+=math.sin(i*.7)*.3+math.cos(i*.19)*.15
        rows.append({'start_us':start+i*MINUTE,'end_us':start+(i+1)*MINUTE,
            'open':opening,'high':max(opening,close)+.1,'low':min(opening,close)-.1,
            'close':close,'volume':100.,'received_us':start+(i+1)*MINUTE+1,'complete':True})
    return rows


def model_for(rows):
    end=rows[0]['start_us']-PARENT
    head={'model':{'kind':'prior','probabilities':[.6,.05,.35]},'temperature':1.,
        'baseline_temperature':1.,'baseline_table':[[.4,.1,.5]]*12,'frequency_baseline':[.4,.1,.5],
        'phases':{str(i):{'accuracy':.5,'baseline_accuracy':.5,'origins':400,'brier':.6,'baseline_brier':.6,
            'research_gate_passed':False,'selective':{'calls':0,'coverage':0,'accuracy':None}} for i in (1,2,3,4)}}
    return {'schema':'candlex-minute-v1','version':'minute-prefix-v1','instrument':'delta:PAXGUSD','timeframe':'5m',
        'feature_names':FEATURE_NAMES,'tick_size':.01,'study_id':'fixture','heads':{'forming':copy.deepcopy(head),'next':copy.deepcopy(head)},
        'feature_low':[-100.]*len(FEATURE_NAMES),'feature_high':[100.]*len(FEATURE_NAMES),
        'partitions':{'trained_through_us':end-4*PARENT,'calibrated_through_us':end-3*PARENT,'test_start_us':end-2*PARENT,'test_end_us':end},
        'execution_eligible':False,'promotion_status':'shadow_only','availability':'Synthetic test'}


def test_prefix_features_only_use_completed_minutes_and_keep_missingness():
    rows=minutes();f=prefix_features(rows[:60],rows[60:62],.01)
    assert len(f['values'])==len(FEATURE_NAMES) and f['completed_minutes']==2
    assert f['prefix_end_us']==rows[61]['end_us']
    changed=copy.deepcopy(rows)
    for r in changed[62:]:r['close']+=900
    assert prefix_features(changed[:60],changed[60:62],.01)==f
    assert prefix_features(rows[:60],rows[60:65],.01) is None
    assert prefix_features(rows[:59],rows[60:62],.01) is None
    assert prefix_features(rows[:60],rows[61:63],.01) is None
    rows[61]['volume']=None
    assert prefix_features(rows[:60],rows[60:62],.01)['values'][21]==1


def test_checkpoints_freeze_revisions_exclude_late_receipts_and_score_targets_separately():
    rows=minutes();now=rows[61]['end_us']+5_000_000;store=Store(':memory:')
    engine=MinuteForecast(store,rows[60]['start_us']);engine.bundle=model_for(rows)
    engine.update(rows[:62],now,.01);run=copy.deepcopy(engine.current)
    assert run['completed_minutes']==2 and not run['execution_eligible']
    assert run['targets']['forming']['start_us']==rows[60]['start_us']
    assert run['targets']['next']['start_us']==rows[65]['start_us']
    changed=copy.deepcopy(rows[:62]);changed[-1]['close']+=.01
    engine.latest_minute=None;engine.update(changed,now+1,.01)
    assert engine.current==run
    engine.update(rows[:66],rows[65]['end_us']+35_000_000,.01)
    outcomes=store.db.execute('SELECT target,status FROM minute_forecast_outcomes WHERE run_id=?',(run['id'],)).fetchall()
    assert [tuple(r) for r in outcomes]==[('forming','resolved')]
    engine.update(rows[:71],rows[70]['end_us']+35_000_000,.01)
    assert store.db.execute('SELECT COUNT(*) FROM minute_forecast_outcomes WHERE run_id=?',(run['id'],)).fetchone()[0]==2
    quality=engine.snapshot('delta:PAXGUSD','5m',rows[70]['end_us'])['forward_quality']
    assert {v['target'] for v in quality['items']}=={'forming','next'}
    assert engine.snapshot('delta:BTCUSD','5m',now)['status']=='unsupported'
    # A closed timestamp alone is insufficient if the observation arrived later.
    other=MinuteForecast(store,now);other.bundle=model_for(rows)
    changed=copy.deepcopy(rows[:62]);changed[-1]['received_us']=now+MINUTE
    other.update(changed,now,.01)
    assert other.current is None
    assert engine.snapshot('delta:PAXGUSD','5m',engine.current['valid_until_us']+1)['status']=='waiting'
    store.close()


def test_model_integrity_drift_and_restart_checks(tmp_path):
    rows=minutes();bundle=model_for(rows);validate(bundle)
    root=tmp_path/'research';directory=root/'minute-fixture';directory.mkdir(parents=True)
    body=gzip.compress(json.dumps(bundle).encode());(directory/'model.json.gz').write_bytes(body)
    manifest={'schema':'candlex-minute-v1','study_id':'fixture','directory':directory.name,'file':'model.json.gz',
        'sha256':hashlib.sha256(body).hexdigest(),'execution_eligible':False}
    pointer=root/'minute-current.json';pointer.write_text(json.dumps(manifest))
    store=Store(':memory:');now=rows[61]['end_us']+5_000_000
    engine=MinuteForecast(store,now,root);engine.refresh();assert engine.bundle
    engine.update(rows[:62],now,.01)
    restarted=MinuteForecast(store,now+1,root);restarted.refresh()
    restarted.update(rows[:71],rows[70]['end_us']+35_000_000,.01)
    assert restarted.quality['restart_excluded']==2 and not restarted.quality['items']
    (directory/'model.json.gz').write_bytes(body+b'corrupt');engine.stamp=None;engine.refresh()
    assert engine.error and engine.bundle is None
    manifest['directory']='../outside';pointer.write_text(json.dumps(manifest));engine.refresh()
    assert engine.error
    bundle['heads']['forming']['model']['probabilities']=[1.,1.,1.]
    with pytest.raises(ValueError,match='probabilities'):validate(bundle)
    store.close()


def test_minute_study_groups_all_phases_and_purges_label_windows():
    import numpy as np
    from gold_observatory.minute_study import dataset,evaluate
    from gold_observatory.forecast_study import partition
    from threadpoolctl import threadpool_limits
    rows=minutes(1800)
    dtype=[(k,'i8' if k.endswith('_us') else 'f8') for k in ('start_us','end_us','open','high','low','close','volume')]
    data=dataset(np.asarray([tuple(r[k] for k,_ in dtype) for r in rows],dtype=dtype),.01)
    train,cal=partition(data,.65,.8);_,test=partition(data,.8,1)
    assert data['label_ends'][train].max()<data['origins'][cal].min()
    assert data['label_ends'][cal].max()<data['origins'][test].min()
    assert not set(data['origins'][train]) & set(data['origins'][cal])
    assert set(data['phases'])=={1,2,3,4}
    with threadpool_limits(limits=1):bundle=evaluate(data,.01)
    validate(bundle)
    assert all(not p['research_gate_passed'] for h in bundle['heads'].values() for p in h['phases'].values())
    assert bundle['execution_eligible'] is False
