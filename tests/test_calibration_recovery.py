import gzip
import hashlib
import json
import sqlite3
import zipfile

import pytest

from scripts.archive_calibration_evidence import create, verify
from gold_observatory import forecast_calibration_shadow as shadow
from test_forecast_calibration_shadow import study, add_future, save_target, sample, SECOND


def resolved_study(study):
    directory, source, p=study;r=add_future(source)
    shadow.collect(directory,sample_clock=lambda:sample(r['issued_us']+SECOND))
    with sqlite3.connect(source) as db:
        for step in (2,6):save_target(db,r,step)
    shadow.score(directory)
    return directory,source,p


def test_evidence_recovery_verifies_without_the_production_database(study,tmp_path,monkeypatch):
    directory,source,p=resolved_study(study)
    archive=tmp_path/'evidence.zip'
    result=create(directory,archive)
    assert result['verified'] and result['resolved_endpoints_verified']==2
    assert result['full_candlex_database_backup'] is False
    connect=sqlite3.connect
    def without_source(database,*args,**kwargs):
        if source.name in str(database):raise AssertionError('Production database is unavailable')
        return connect(database,*args,**kwargs)
    monkeypatch.setattr(sqlite3,'connect',without_source)
    assert verify(archive)['resolved_endpoints_verified']==2
    with pytest.raises(ValueError,match='immutable'):create(directory,archive)


def test_archive_rejects_missing_or_changed_candle_inputs(study,tmp_path):
    directory,source,p=resolved_study(study)
    archive=tmp_path/'original.zip';create(directory,archive)
    with zipfile.ZipFile(archive) as z:files={n:z.read(n) for n in z.namelist()}
    evidence=json.loads(gzip.decompress(files['evidence.json.gz']))
    next(iter(evidence.values()))['event']['payload']['close']+=1
    files['evidence.json.gz']=gzip.compress(json.dumps(evidence).encode())
    # Even updating the transport manifest cannot make bad original candle
    # evidence agree with the previously frozen prediction/outcome identities.
    manifest=json.loads(files['SHA256.json'])
    manifest['evidence.json.gz']=hashlib.sha256(files['evidence.json.gz']).hexdigest()
    files['SHA256.json']=json.dumps(manifest).encode()
    changed=tmp_path/'changed.zip'
    with zipfile.ZipFile(changed,'x') as z:
        for name,body in files.items():z.writestr(name,body)
    with pytest.raises(ValueError,match='evidence mismatch'):verify(changed)


def test_empty_study_cannot_claim_recovery_of_forward_results(study,tmp_path):
    directory,_,_=study
    with pytest.raises(ValueError,match='No resolved prospective outcomes'):
        create(directory,tmp_path/'empty.zip')
