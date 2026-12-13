import hashlib
import json

import pytest

from gold_observatory.storage import Store
from gold_observatory.raw_archive import prepare, commit, backup_chunk, restore_backup, RawArchiveReader, MAGIC
from gold_observatory.research import export_dataset,verify_export


def seed(store):
    for i in range(30):
        store.raw('delta','test',i,{'levels':[f'{1000+j*.1:.2f}:{(j*234791)%9999}' for j in range(100)],'unicode':'₹金','row':i},'delta:PAXGUSD')


def test_cold_blocks_preserve_all_raw_text_hashes_and_export(tmp_path):
    store=Store(str(tmp_path/'journal.sqlite3'));seed(store)
    original={r['id']:RawArchiveReader(store.db).unpack(r['body']) for r in store.db.execute('SELECT id,body FROM raw_messages')}
    counts=store.stats();chunk=prepare(store.db,1000)
    assert chunk['saved']>0
    with pytest.raises(ValueError):commit(store.db,chunk)
    backup_chunk(chunk,tmp_path/'backup');saved=commit(store.db,chunk)
    assert saved>0 and store.stats()==counts
    reader=RawArchiveReader(store.db)
    for row in store.db.execute('SELECT * FROM raw_messages'):
        assert row['body'].startswith(MAGIC)
        text=reader.unpack(row['body']);assert text==original[row['id']]
        assert hashlib.sha256(text.encode()).hexdigest()==row['body_hash']
    assert commit(store.db,chunk)==0
    assert restore_backup(store.db,chunk['backup']['path'])==30
    assert all(RawArchiveReader(store.db).unpack(row['body'])==original[row['id']] for row in store.db.execute('SELECT id,body FROM raw_messages'))
    # Re-encode a fresh fixture for export verification below.
    store.db.execute('UPDATE raw_archive_progress SET cursor=0');store.db.commit()
    again=prepare(store.db,1000);backup_chunk(again,tmp_path/'backup');commit(store.db,again)
    store.close()
    destination=tmp_path/'export';export_dataset(str(tmp_path/'journal.sqlite3'),str(destination))
    assert verify_export(str(destination))['status']=='verified'
    assert len(list((tmp_path/'backup').glob('*.raw.gz')))==1


def test_changed_body_aborts_the_whole_reencoding_transaction(tmp_path):
    store=Store(str(tmp_path/'journal.sqlite3'));seed(store)
    chunk=prepare(store.db,1000);backup_chunk(chunk,tmp_path/'backup')
    store.db.execute("UPDATE raw_messages SET body='changed' WHERE id=2");store.db.commit()
    with pytest.raises(ValueError):commit(store.db,chunk)
    assert store.db.execute('SELECT COUNT(*) FROM raw_archive_blocks').fetchone()[0]==0
    assert store.db.execute('SELECT cursor FROM raw_archive_progress').fetchone()[0]==0
    assert not store.db.execute('SELECT body FROM raw_messages WHERE id=1').fetchone()[0].startswith(MAGIC)
    store.close()


def test_archive_references_fail_closed_on_missing_or_corrupt_blocks(tmp_path):
    store=Store(str(tmp_path/'journal.sqlite3'));seed(store)
    chunk=prepare(store.db,1000);backup_chunk(chunk,tmp_path/'backup');commit(store.db,chunk)
    ref=store.db.execute('SELECT body FROM raw_messages LIMIT 1').fetchone()[0]
    store.db.execute("UPDATE raw_archive_blocks SET body=?",(b'bad',));store.db.commit()
    with pytest.raises((ValueError,OSError,EOFError)):RawArchiveReader(store.db).unpack(ref)
    store.db.execute('DELETE FROM raw_archive_blocks');store.db.commit()
    with pytest.raises(ValueError):RawArchiveReader(store.db).unpack(ref)
    store.close()


def test_concurrent_recovery_publication_never_replaces_an_open_backup(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    import copy
    store=Store(str(tmp_path/'journal.sqlite3'));seed(store)
    chunk=prepare(store.db,1000)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:backup_chunk(copy.deepcopy(chunk),tmp_path/'backup'),range(4)))
    files=list((tmp_path/'backup').glob('*.raw.gz'))
    assert len(files)==1 and not list((tmp_path/'backup').glob('*.tmp'))
    with files[0].open('rb') as opened:
        backup_chunk(chunk,tmp_path/'backup')
        assert opened.read()==chunk['block'][1]
    commit(store.db,chunk);store.close()
