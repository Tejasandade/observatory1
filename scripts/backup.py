"""Verified compressed source and SQLite backups; secrets are separately protected."""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
EXCLUDED = {'data', 'artifacts', 'backups', 'build', 'dist', '.venv', '__pycache__',
            '.pytest_cache', 'gold_observatory.egg-info', '.git', '.secrets', '.tools', 'tmp', 'output'}


def file_hash(path):
    checksum = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(8 << 20), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def source_files(root):
    for directory, children, files in os.walk(root):
        children[:] = [d for d in children if d not in EXCLUDED and not Path(directory, d).is_symlink()]
        for name in files:
            p = Path(directory, name)
            if not name.startswith('.env') and not p.is_symlink():
                yield p


def database_files(root):
    """Snapshot journals plus account hashes/sessions, never raw tunnel secrets."""
    result = {}
    for p in sorted((root/'data').rglob('*.sqlite3')):
        if p.is_symlink() or any(x.is_symlink() for x in p.parents):
            raise ValueError('Refusing a database through a symbolic link')
        result[p.relative_to(root/'data').as_posix()] = p
    candidates = [root/'.secrets/access.sqlite3', root/'.secrets/pilot/access.sqlite3']
    configured = os.getenv('GOLD_ACCESS_DB')
    if configured:
        p = Path(configured)
        candidates.append(p if p.is_absolute() else root/p)
    seen = {p.resolve() for p in result.values()}
    for p in candidates:
        if not p.is_file() or p.resolve() in seen: continue
        if p.is_symlink() or any(x.is_symlink() for x in p.parents):
            raise ValueError('Refusing an account database through a symbolic link')
        seen.add(p.resolve())
        result['__account_recovery__/'+str(len(seen))+'-access.sqlite3'] = p
    return result


def preflight(root=ROOT, source_only=False, destination=None):
    root=Path(root).resolve()
    base=Path(destination).expanduser().resolve() if destination else root/'backups'
    if base.is_relative_to(root) and base!=root/'backups':
        raise ValueError('Use the project backups directory or a destination outside the project')
    if base.exists() and not base.is_dir():raise ValueError('Backup destination is not a directory')
    ancestor=base
    while not ancestor.exists():ancestor=ancestor.parent
    inventory={} if source_only else database_files(root)
    databases=list(inventory.values())
    if not source_only and not databases:raise RuntimeError('No data databases found; refusing an empty recovery backup')
    # Include the worst-case archive and one temporary consistent snapshot.
    from gold_observatory.storage_plan import inspect_database
    sizes=[inspect_database(p)['snapshot_budget_bytes'] for p in databases]
    total=sum(sizes)
    largest=max(sizes,default=0)
    required=total+largest+max(1024**2,total//100)+2*1024**3 if databases else 32*1024**2
    free=shutil.disk_usage(ancestor).free
    return {'destination':str(base),'source_only':source_only,'databases':len(databases),
            'database_bytes':total,'largest_database_bytes':largest,'required_free_bytes':required,
            'free_bytes':free,'space_ok':free>=required,'writes_performed':False,
            'account_databases':sum(k.startswith('__account_recovery__/') for k in inventory),
            'sensitive_backup':not source_only}


def backup(root=ROOT, source_only=False, destination=None):
    root=Path(root).resolve()
    plan=preflight(root,source_only,destination)
    if not plan['space_ok']:raise RuntimeError('Insufficient backup space: '+json.dumps(plan))
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest = Path(plan['destination']) / ('observatory-' + stamp)
    dest.mkdir(parents=True, exist_ok=False)
    files = list(source_files(root))
    with zipfile.ZipFile(dest / 'source.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for p in files:
            archive.write(p, p.relative_to(root))
    with zipfile.ZipFile(dest / 'source.zip') as archive:
        if archive.testzip() is not None:
            raise RuntimeError('Source archive verification failed')
    # Portable numeric models and their study reports are not source code or
    # SQLite. Preserve them even in a lightweight pre-deployment backup.
    research_root = root / 'data' / 'forecast-research'
    research_files = sorted(p for p in research_root.rglob('*')
                            if p.is_file() and not p.is_symlink()
                            and p.suffix in {'.json', '.gz'}
                            and not any(parent.is_symlink() for parent in p.parents))
    if research_files:
        with zipfile.ZipFile(dest / 'forecast-research.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
            for p in research_files:
                archive.write(p, p.relative_to(research_root))
        with zipfile.ZipFile(dest / 'forecast-research.zip') as archive:
            if archive.testzip() is not None:
                raise RuntimeError('Research model archive verification failed')
    database_manifest = {}
    if not source_only:
        inventory = database_files(root)
        databases = list(inventory.values())
        if not databases:
            raise RuntimeError('No data databases found; refusing an empty recovery backup')
        largest = max(p.stat().st_size for p in databases)
        if shutil.disk_usage(dest).free < largest * 2 + 1024**3:
            raise RuntimeError('Insufficient free space for a consistent temporary snapshot and compressed backup')
        with tempfile.TemporaryDirectory(prefix='snapshot-', dir=dest) as temporary:
            with zipfile.ZipFile(dest / 'journals.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
                for rel,p in inventory.items():
                    snapshot = Path(temporary) / 'snapshot.sqlite3'
                    print(json.dumps({'stage': 'sqlite_snapshot', 'database': rel}), flush=True)
                    last_progress = [time.monotonic()]
                    def progress(status, remaining, total):
                        if time.monotonic() - last_progress[0] >= 20:
                            print(json.dumps({'stage': 'sqlite_snapshot', 'database': rel,
                                              'pages_remaining': remaining, 'pages_total': total}), flush=True)
                            last_progress[0] = time.monotonic()
                    with closing(sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)) as src:
                        # Pin one WAL read snapshot. Without this, heavy live
                        # writes can repeatedly restart a paged online backup.
                        src.execute('BEGIN')
                        src.execute('SELECT COUNT(*) FROM sqlite_master').fetchone()
                        with closing(sqlite3.connect(snapshot)) as out:
                            src.backup(out, pages=2048, sleep=.1, progress=progress)
                            print(json.dumps({'stage': 'checking_snapshot', 'database': rel}), flush=True)
                            if out.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                                raise RuntimeError('Database snapshot quick_check failed: ' + rel)
                    print(json.dumps({'stage': 'hashing_snapshot', 'database': rel}), flush=True)
                    database_manifest[rel] = {'sha256': file_hash(snapshot), 'bytes': snapshot.stat().st_size}
                    print(json.dumps({'stage': 'compressing_snapshot', 'database': rel}), flush=True)
                    archive.write(snapshot, rel)
                    snapshot.unlink()
            with zipfile.ZipFile(dest / 'journals.zip') as archive:
                for name, expected in database_manifest.items():
                    print(json.dumps({'stage': 'verifying_compressed_snapshot', 'database': name}), flush=True)
                    digest = hashlib.sha256()
                    with archive.open(name) as member:
                        for chunk in iter(lambda: member.read(8 << 20), b''):
                            digest.update(chunk)
                    if digest.hexdigest() != expected['sha256']:
                        raise RuntimeError('Compressed database verification failed: ' + name)
    (dest / 'DATABASES.json').write_text(json.dumps(database_manifest, indent=2), encoding='utf-8')
    manifest = {p.name: file_hash(p) for p in dest.iterdir() if p.is_file()}
    (dest / 'SHA256.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    (dest / 'VERIFIED.json').write_text(json.dumps({'verified': True, 'source_only': source_only,
        'databases': list(database_manifest), 'research_files': len(research_files),
        'format': 'compressed-sqlite-v1'}), encoding='utf-8')
    result = {'backup': str(dest), 'verified': True, 'source_files': len(files),
              'source_only': source_only, 'bytes': sum(p.stat().st_size for p in dest.iterdir() if p.is_file())}
    print(json.dumps(result), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-only', action='store_true')
    parser.add_argument('--destination', type=Path, help='Backup base directory on another drive/mounted destination')
    parser.add_argument('--plan', action='store_true', help='Read-only inventory and free-space check')
    parser.add_argument('--no-rotate', action='store_true', help='Skip verified-backup retention housekeeping')
    args = parser.parse_args()
    if args.plan:
        print(json.dumps(preflight(source_only=args.source_only,destination=args.destination),indent=2))
        raise SystemExit(0)
    backup(source_only=args.source_only,destination=args.destination)
    if os.name == 'nt' and not args.no_rotate and args.destination is None:
        # Rotate only after a verified backup exists. Retained backup hashes
        # are rechecked; live data, credentials and test profiles are excluded.
        subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                        '-File', str(ROOT / 'scripts' / 'Manage-Storage.ps1'),
                        '-Apply', '-BackupsOnly'], check=True, cwd=ROOT)
