import sqlite3

from gold_observatory.storage_plan import GIB, capacity, plan


def test_capacity_counts_all_archives_plus_largest_temporary_snapshot():
    rows = [{'snapshot_budget_bytes': n * GIB, 'reusable_page_bytes': 100}
            for n in (10, 8, 7)]
    result = capacity(rows, 30 * GIB)
    assert result['backup_capacity_ready'] is False
    assert result['backup_required_free_bytes'] > 37 * GIB
    assert result['backup_plus_compaction_required_free_bytes'] > 47 * GIB
    assert result['reusable_page_bytes'] == 300
    assert capacity(rows, 50 * GIB)['backup_plus_compaction_capacity_ready'] is True


def test_preflight_does_not_mutate_database_or_claim_a_verified_backup(tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    (tmp_path / 'backups').mkdir()
    path = data / 'journal.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE evidence(value TEXT)')
        db.execute("INSERT INTO evidence VALUES ('kept')")
    before = path.read_bytes()
    report = plan(tmp_path)
    assert path.read_bytes() == before
    assert report['read_only'] is True
    assert report['backup_performed'] is False
    assert report['integrity_verified'] is False
    assert report['archive_migration_performed'] is False
    assert report['inspection_errors'] == []
    assert report['databases'][0]['snapshot_budget_bytes'] >= len(before)


def test_unreadable_database_prevents_a_ready_capacity_result(tmp_path):
    (tmp_path / 'data').mkdir()
    (tmp_path / 'backups').mkdir()
    (tmp_path / 'data' / 'broken.sqlite3').write_bytes(b'not a database')
    report = plan(tmp_path)
    assert report['backup_capacity_ready'] is False
    assert report['inspection_errors']
