import gzip
import hashlib
import json

from gold_observatory.flow_native_audit import audit
from gold_observatory.features import MarketEngine
from gold_observatory.storage import Store
from test_core import BASE,event


def test_issued_flow_audit_keeps_native_and_registered_targets_separate(tmp_path):
    path=tmp_path/'audit.sqlite3';store=Store(str(path));engine=MarketEngine()
    e=event(0);bar=e.payload.model_copy(update=dict(timeframe='5m',end_us=BASE+300_000_000,open=100,high=101,low=98,close=99))
    store.ingest(e.model_copy(update=dict(payload=bar,event_us=bar.end_us,received_us=bar.end_us+5_000_000)),None,engine)
    root=tmp_path/'research';directory=root/'model';directory.mkdir(parents=True)
    plan=dict(start_us=BASE-600_000_000,end_us=BASE+30*86400_000_000,model_id='model',plan_id='plan')
    raw=json.dumps(plan).encode();(directory/'forward.json').write_bytes(raw)
    (root/'flow-current.json').write_text(json.dumps(dict(directory='model',plan_file='forward.json',plan_sha256=hashlib.sha256(raw).hexdigest())))
    issue=dict(id='issue',eligible=True,predicted=True,as_of_us=BASE-60_000_000,issued_us=BASE-55_000_000,
        target_start_us=BASE,price_input_last_received_us=BASE-59_000_000,
        candidate_probabilities=dict(down=.7,flat=.1,up=.2),control_probabilities=dict(down=.2,flat=.1,up=.7),
        frozen_probabilities=dict(down=.2,flat=.1,up=.7),frequency_baseline=[.5,.1,.4])
    store.db.executescript('CREATE TABLE flow_research_issues(id TEXT,body BLOB,study_id TEXT,plan_id TEXT,target_start_us INTEGER); CREATE TABLE flow_research_scores(issue_id TEXT,actual INTEGER,status TEXT,forward INTEGER);')
    store.db.execute('INSERT INTO flow_research_issues VALUES(?,?,?,?,?)',('issue',gzip.compress(json.dumps(issue).encode()),'model','plan',BASE))
    store.db.execute('INSERT INTO flow_research_scores VALUES(?,?,?,?)',('issue',2,'resolved',1));store.db.commit()
    result=audit(path,root,clock=lambda:BASE+400_000_000)
    assert result['metrics']['candidate']['accuracy']==1 and result['metrics']['control']['accuracy']==0
    assert result['metrics']['native_vs_registered_label_changes']==1
    assert result['directional_reliability_established'] is False
    store.db.execute('UPDATE flow_research_scores SET forward=0');store.db.commit()
    assert audit(path,root,clock=lambda:BASE+400_000_000)['excluded']['not_forward_resolved']==1
    store.close()
