import json

import numpy as np
import pytest

from gold_observatory.economic_flow_study import resume_records,arrays,CONFIG,iso_us,PERIOD


def test_partial_derived_record_is_preserved_and_resumes_without_skipping(tmp_path):
    path=tmp_path/'observations.jsonl';path.write_bytes(b'{"parent":1}\n{"par')
    assert resume_records(path)==[{'parent':1}]
    assert path.read_bytes()==b'{"parent":1}\n'
    assert next(tmp_path.glob('interrupted-tail-*.bin')).read_bytes()==b'{"par'
    path.write_text('{"parent":1}')
    assert resume_records(path)==[{'parent':1}] and path.read_bytes().endswith(b'\n')
    path.write_bytes(b'bad\n{"parent":2}\n')
    with pytest.raises(ValueError):resume_records(path)


def test_whole_future_path_is_purged_at_each_partition_boundary():
    cut=iso_us(CONFIG['fit_end']);records=[]
    for parent in (cut-7*PERIOD,cut-6*PERIOD,cut,cut+PERIOD):
        records.append(dict(parent=parent,x=[1.,2.],path=[0.]*7,label=1,mark=100,scale=1,previous=0))
    result=arrays(records)
    assert result['fit']['origins'].tolist()==[cut-7*PERIOD]
    assert result['probability']['origins'].tolist()==[cut,cut+PERIOD]
