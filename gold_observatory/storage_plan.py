"""Read-only disk/recovery preflight; never compacts or deletes a journal."""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

GIB = 1024 ** 3


def capacity(databases, free_bytes, reserve_bytes=2 * GIB):
    """Assume no compression gain; count the pinned snapshot and zip together."""
    sizes = [d['snapshot_budget_bytes'] for d in databases]
    largest = max(sizes, default=0)
    # Deflate can slightly expand incompressible input. Keep a separate margin.
    archive = sum(sizes) + max(1024 ** 2, sum(sizes) // 100)
    backup = archive + largest + reserve_bytes
    compact = archive + largest * 2 + reserve_bytes
    return {
        'reserve_bytes': reserve_bytes,
        'compressed_backup_budget_bytes': archive,
        'backup_required_free_bytes': backup,
        'backup_shortfall_bytes': max(0, backup - free_bytes),
        'backup_capacity_ready': bool(sizes) and free_bytes >= backup,
        'backup_plus_compaction_required_free_bytes': compact,
        'backup_plus_compaction_shortfall_bytes': max(0, compact - free_bytes),
        'backup_plus_compaction_capacity_ready': bool(sizes) and free_bytes >= compact,
        'reusable_page_bytes': sum(d['reusable_page_bytes'] for d in databases),
    }


def inspect_database(path):
    if path.is_symlink():
        raise ValueError('Journal preflight refuses linked databases')
    physical = path.stat().st_size
    wal_path = Path(str(path) + '-wal')
    wal = wal_path.stat().st_size if wal_path.is_file() else 0
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True,
                                 timeout=1)) as db:
        db.execute('PRAGMA query_only=ON')
        page_size = db.execute('PRAGMA page_size').fetchone()[0]
        pages = db.execute('PRAGMA page_count').fetchone()[0]
        reusable = db.execute('PRAGMA freelist_count').fetchone()[0] * page_size
    return {'path': str(path.resolve()), 'database_bytes': physical, 'wal_bytes': wal,
            'logical_page_bytes': pages * page_size, 'reusable_page_bytes': reusable,
            'snapshot_budget_bytes': max(physical, pages * page_size) + wal}


def plan(root, destination=None):
    root = Path(root).resolve()
    target = Path(destination or root / 'backups').resolve()
    if not target.is_dir():
        raise ValueError('Choose an existing backup directory for capacity inspection')
    databases, errors = [], []
    for path in sorted((root / 'data').rglob('*.sqlite3')):
        try:
            if any(p.is_symlink() for p in path.parents):
                raise ValueError('Journal preflight refuses linked parent directories')
            databases.append(inspect_database(path))
        except (OSError, sqlite3.Error, ValueError) as exc:
            errors.append({'path': str(path), 'error': str(exc)})
    disk = shutil.disk_usage(target)
    result = capacity(databases, disk.free)
    if errors:
        result['backup_capacity_ready'] = False
        result['backup_plus_compaction_capacity_ready'] = False
    return {'schema': 'storage-preflight-v1', 'read_only': True,
            'project': str(root), 'destination': str(target),
            'destination_free_bytes': disk.free, 'destination_total_bytes': disk.total,
            'databases': databases, 'inspection_errors': errors, **result,
            'integrity_verified': False, 'backup_performed': False,
            'compaction_performed': False, 'archive_migration_performed': False,
            'basis': 'Capacity estimate only. No compression gain is assumed. WAL '
                     'is budgeted conservatively; concurrent growth remains possible. '
                     'Free pages can be reused by capture without shrinking the file.',
            'required_before_migration': [
                'Verify a consistent full recovery snapshot and a restore rehearsal.',
                'Keep raw IDs, hashes, receipt clocks and correction identities intact.',
                'Exercise replay, footprints, candle audits and archive reads on a copy.',
                'Use a bounded cutover with an intact rollback copy; no live VACUUM.',
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    parser.add_argument('--destination', help='Existing directory; inspected only')
    parser.add_argument('--output', help='Save the capacity report as JSON')
    args = parser.parse_args()
    result = plan(args.root, args.destination)
    text = json.dumps(result, indent=2)
    if args.output:
        Path(args.output).write_text(text + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items()
                      if k not in {'databases', 'required_before_migration'}}))


if __name__ == '__main__':
    main()
