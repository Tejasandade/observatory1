import json
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from scripts.backup import backup, preflight
from scripts.backup_recovery import restore, verify, safe_name


def project(tmp_path):
    root=tmp_path/'project';(root/'data').mkdir(parents=True)
    (root/'app.py').write_text('print("sample")',encoding='utf-8')
    (root/'.secrets').mkdir();(root/'.secrets'/'token.txt').write_text('never copy',encoding='utf-8')
    db=sqlite3.connect(root/'data'/'journal.sqlite3');db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE observations(id INTEGER PRIMARY KEY,value TEXT)')
    db.execute('INSERT INTO observations(value) VALUES(?)',('committed in WAL',));db.commit()
    return root,db


def test_external_backup_restores_committed_wal_and_excludes_secrets(tmp_path):
    root,db=project(tmp_path);dest=tmp_path/'external'
    plan=preflight(root,destination=dest);assert plan['space_ok'];assert not dest.exists()
    result=backup(root,destination=dest);folder=Path(result['backup'])
    checked=verify(folder);assert checked['verified'] and not checked['source_only']
    with zipfile.ZipFile(folder/'source.zip') as z:
        assert 'app.py' in z.namelist();assert not any('.secrets' in name for name in z.namelist())
    target=tmp_path/'restored';report=restore(folder,target);assert report['activated'] is False
    with closing(sqlite3.connect(target/'data'/'journal.sqlite3')) as restored:
        assert restored.execute('SELECT value FROM observations').fetchone()[0]=='committed in WAL'
    assert (target/'RESTORED.json').exists();assert db.execute('SELECT COUNT(*) FROM observations').fetchone()[0]==1
    db.close()


def test_restore_refuses_existing_output_and_corrupted_archives(tmp_path):
    root,db=project(tmp_path);folder=Path(backup(root,destination=tmp_path/'external')['backup'])
    existing=tmp_path/'existing';existing.mkdir();(existing/'keep').write_text('untouched')
    with pytest.raises(ValueError,match='must not exist'):restore(folder,existing)
    assert (existing/'keep').read_text()=='untouched'
    with (folder/'journals.zip').open('ab') as f:f.write(b'corruption')
    with pytest.raises(ValueError,match='checksum'):verify(folder)
    assert not (tmp_path/'new').exists();db.close()


def test_space_and_destination_guards_are_not_bypassed(tmp_path,monkeypatch):
    root,db=project(tmp_path)
    with pytest.raises(ValueError,match='outside'):preflight(root,destination=root/'data'/'backup')
    monkeypatch.setattr('scripts.backup.shutil.disk_usage',lambda _:type('Disk',(),{'free':1})())
    plan=preflight(root,destination=tmp_path/'external');assert not plan['space_ok']
    with pytest.raises(RuntimeError,match='Insufficient'):backup(root,destination=tmp_path/'external')
    assert not (tmp_path/'external').exists();db.close()


def test_account_database_is_consistent_private_recovery_not_source(tmp_path):
    root,db=project(tmp_path)
    with closing(sqlite3.connect(root/'.secrets'/'access.sqlite3')) as account:
        account.execute('CREATE TABLE users(name TEXT)');account.execute("INSERT INTO users VALUES('test-owner')");account.commit()
    plan=preflight(root,destination=tmp_path/'external');assert plan['account_databases']==1
    folder=Path(backup(root,destination=tmp_path/'external')['backup']);verified=verify(folder)
    assert any(k.startswith('__account_recovery__/') for k in verified['databases'])
    with zipfile.ZipFile(folder/'source.zip') as z:assert not any('access.sqlite3' in n for n in z.namelist())
    restore(folder,tmp_path/'restored')
    recovered=next((tmp_path/'restored'/'data'/'__account_recovery__').glob('*.sqlite3'))
    with closing(sqlite3.connect(recovered)) as account:assert account.execute('SELECT name FROM users').fetchone()==('test-owner',)
    db.close()


@pytest.mark.parametrize('name',['../escape.sqlite3','/absolute.sqlite3','C:/x.sqlite3','a\\x.sqlite3','a/./x.sqlite3'])
def test_zip_paths_cannot_escape_restore(name):
    with pytest.raises(ValueError):safe_name(name)


def test_source_snapshot_cannot_be_misrepresented_as_data_recovery(tmp_path):
    root,db=project(tmp_path);folder=Path(backup(root,source_only=True,destination=tmp_path/'external')['backup'])
    assert verify(folder)['source_only']
    with pytest.raises(ValueError,match='source-only'):restore(folder,tmp_path/'restore')
    db.close()
