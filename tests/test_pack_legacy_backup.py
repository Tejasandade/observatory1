import json
import sqlite3
import zipfile
from contextlib import closing
import pytest
from scripts.pack_legacy_backup import pack
from scripts.backup_recovery import digest,verify


def fixture(root):
    folder=root/'backups'/'observatory-20261006T115327Z';folder.mkdir(parents=True)
    with closing(sqlite3.connect(folder/'observatory.sqlite3')) as db,db:
        db.execute('CREATE TABLE history(value TEXT)');db.executemany('INSERT INTO history VALUES(?)',[('complete-history-'*100,)]*500)
    with zipfile.ZipFile(folder/'source.zip','w') as z:z.writestr('source.py','preserved source')
    hashes={x.name:digest(x) for x in folder.iterdir()}
    (folder/'SHA256.json').write_text(json.dumps(hashes),encoding='utf-8');return folder,hashes


def test_archive_is_verified_byte_identical_and_legacy_hash_preserved(tmp_path):
    folder,hashes=fixture(tmp_path)
    assert pack(folder,root=tmp_path)['apply'] is False
    archive=pack(folder,True,root=tmp_path)
    assert archive['originals_retained'] and (folder/'observatory.sqlite3').exists()
    with pytest.raises(ValueError,match='restore proof'):pack(folder,True,root=tmp_path,remove_originals=True)
    proof=tmp_path/'RESTORED.json';proof.write_text(json.dumps({'verified':True,'backup':str(folder),'databases':verify(folder)['databases']}))
    report=pack(folder,True,root=tmp_path,remove_originals=True,restore_proof=proof)
    assert report['removed_duplicate_bytes']>0 and not (folder/'observatory.sqlite3').exists()
    assert verify(folder)['databases']['observatory.sqlite3']['sha256']==hashes['observatory.sqlite3']
    assert json.loads((folder/'LEGACY_SHA256.json').read_text())==hashes
    assert pack(folder,True,root=tmp_path,remove_originals=True,restore_proof=proof)['removed_duplicate_bytes']==0


def test_integrity_failure_preserves_original_and_wrong_path_rejected(tmp_path):
    folder,_=fixture(tmp_path);original=folder/'observatory.sqlite3'
    with original.open('ab') as stream:stream.write(b'modified')
    with pytest.raises(ValueError,match='checksum'):pack(folder,True,root=tmp_path)
    assert original.exists() and not (folder/'VERIFIED.json').exists()
    with pytest.raises(ValueError,match='direct legacy'):pack(tmp_path/'data',True,root=tmp_path)


def test_nonempty_wal_requires_separate_recovery(tmp_path):
    folder,_=fixture(tmp_path);(folder/'observatory.sqlite3-wal').write_bytes(b'not-empty')
    with pytest.raises(ValueError,match='sidecar'):pack(folder,True,root=tmp_path)
    assert (folder/'observatory.sqlite3').exists()
