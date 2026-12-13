import copy

import numpy as np

from gold_observatory.interval_screen import CONFIG, examples, fit, resample, frame_key
from gold_observatory.timeframes import VIEW_FRAMES
from gold_observatory.models import iso_us


def minute_rows(n=10_080):
    a=iso_us('2026-07-28T00:00:00Z');t=a+np.arange(n,dtype='int64')*60_000_000
    dtype=[(k,'i8' if k.endswith('_us') else 'f8') for k in ('start_us','end_us','open','high','low','close','volume','received_us')]
    data=np.empty(n,dtype=dtype);data['start_us']=t;data['end_us']=t+60_000_000
    data['open']=4100+np.sin(np.arange(n)*.13)*10
    data['close']=data['open']+np.sin(np.arange(n)*.7)
    data['high']=np.maximum(data['open'],data['close'])+.5
    data['low']=np.minimum(data['open'],data['close'])-.5
    data['volume']=100+np.arange(n)%23;data['received_us']=data['end_us']+1_000_000
    return data


def prepared(monkeypatch):
    for key,value in [('fit_end','2026-07-31T00:00:00Z'),('calibration_end','2026-08-02T00:00:00Z'),('test_end','2026-08-04T00:00:00Z')]:
        monkeypatch.setitem(CONFIG,key,value)
    rows=minute_rows();context={f:resample(rows,f) for f in CONFIG['canonical_context']}
    return rows,context,examples(rows,context,'1m')


def test_resample_omits_missing_minutes_and_respects_week_month_boundaries():
    assert len({frame_key(f).casefold() for f in VIEW_FRAMES})==101
    data=minute_rows();full=resample(data,'3m')
    assert len(full)==len(data)//3
    missing=np.delete(data,30);assert len(resample(missing,'3m'))==len(full)-1
    assert len(resample(data[:20],'1M'))==0
    assert len(resample(data[:0],'3m'))==0


def test_higher_timeframe_inputs_use_only_completed_bars_and_never_target_labels(monkeypatch):
    rows,context,data=prepared(monkeypatch)
    assert data['status']=='ready' and data['x'].shape[1]==26
    assert data['context_frames']==['5m','15m','1h']
    changed=rows.copy();last=data['origins'].max()
    changed['close'][changed['end_us']>last]+=1
    other=examples(changed,{f:resample(changed,f) for f in CONFIG['canonical_context']},'1m')
    assert np.array_equal(data['x'],other['x'])
    assert not np.array_equal(data['targets'],other['targets'])
    for a,b in [('fit','calibration'),('calibration','test')]:
        assert data['label_ends'][data['parts'][a]].max()<data['origins'][data['parts'][b]].min()


def test_fitting_and_calibration_cannot_read_test_labels(monkeypatch):
    _,_,data=prepared(monkeypatch);other=copy.deepcopy(data)
    other['targets'][other['parts']['test']]=(other['targets'][other['parts']['test']]+1)%3
    a,am=fit(data,26);b,bm=fit(other,26)
    assert np.array_equal(a,b) and am==bm
