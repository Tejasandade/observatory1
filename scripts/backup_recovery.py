"""Independently verify a Candlex backup and restore to a NEW isolated folder.

Never attaches a restored database to a running instance. Never overwrites an
existing folder or extracts arbitrary ZIP paths. Uses bounded streaming copies.
"""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath


def digest(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):value.update(chunk)
    return value.hexdigest()


def safe_name(name):
    p=PurePosixPath(name)
    if not name or p.is_absolute() or any(x in ('','..','.') for x in name.split('/')) or '\\' in name or ':' in name:
        raise ValueError('Unsafe backup member name')
    return p


def verify(folder):
    folder=Path(folder).resolve()
    stamp=json.loads((folder/'VERIFIED.json').read_text(encoding='utf-8-sig'))
    if stamp.get('verified') is not True:raise ValueError('Backup is not marked verified')
    manifest=json.loads((folder/'SHA256.json').read_text(encoding='utf-8-sig'))
    for name,expected in manifest.items():
        safe_name(name)
        if '/' in name:raise ValueError('Archive manifest must contain top-level files')
        file=folder/name
        if file.is_symlink() or not file.is_file() or digest(file)!=expected:raise ValueError('Backup checksum mismatch: '+name)
    if not {'DATABASES.json','source.zip'}.issubset(manifest):raise ValueError('Incomplete archive manifest')
    databases=json.loads((folder/'DATABASES.json').read_text(encoding='utf-8-sig'))
    if not stamp.get('source_only') and not databases:raise ValueError('Full backup has no databases')
    if set(stamp.get('databases',[]))!=set(databases):raise ValueError('Database inventory mismatch')
    if databases:
        if 'journals.zip' not in manifest:raise ValueError('Missing database archive')
        with zipfile.ZipFile(folder/'journals.zip') as z:
            names=z.namelist()
            if len(names)!=len(set(names)) or set(names)!=set(databases):raise ValueError('Unexpected database archive members')
            for name,item in databases.items():
                safe_name(name)
                expected_size=item.get('bytes')
                if not isinstance(expected_size,int) or expected_size<0 or z.getinfo(name).file_size!=expected_size:raise ValueError('Database size mismatch')
                value=hashlib.sha256();count=0
                with z.open(name) as f:
                    for chunk in iter(lambda:f.read(1<<20),b''):
                        count+=len(chunk)
                        if count>expected_size:raise ValueError('Expanded database exceeds declared size')
                        value.update(chunk)
                if count!=expected_size or value.hexdigest()!=item.get('sha256'):raise ValueError('Database checksum mismatch: '+name)
    return {'verified':True,'source_only':bool(stamp.get('source_only')),'databases':databases,
            'database_bytes':sum(x['bytes'] for x in databases.values()),'backup':str(folder)}


def restore(folder,destination):
    report=verify(folder)
    if report['source_only']:raise ValueError('A source-only backup cannot restore the journal')
    destination=Path(destination).expanduser().absolute()
    if destination.exists() or destination.is_symlink():raise ValueError('Restore destination must not exist')
    parent=destination.parent.resolve()
    if not parent.is_dir():raise ValueError('Restore parent must already exist')
    destination=parent/destination.name
    if shutil.disk_usage(parent).free<report['database_bytes']+1024**3:raise RuntimeError('Insufficient restore space including 1 GiB reserve')
    # A new sibling staging directory is ours exclusively. A failure leaves no
    # partially restored production destination.
    with tempfile.TemporaryDirectory(prefix='candlex-restore-',dir=parent) as stage:
        stage=Path(stage).resolve()
        if stage.parent!=parent:raise ValueError('Restore staging folder escaped its selected parent')
        with zipfile.ZipFile(Path(folder)/'journals.zip') as z:
            for name,item in report['databases'].items():
                safe_name(name);target=stage/'data'/name
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(name) as src,target.open('xb') as dst:
                    shutil.copyfileobj(src,dst,length=1<<20)
                if digest(target)!=item['sha256']:raise ValueError('Restored file checksum mismatch')
                with closing(sqlite3.connect(target.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                    if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Restored SQLite integrity failed: '+name)
        (stage/'RESTORED.json').write_text(json.dumps({'verified':True,'backup':report['backup'],
            'databases':report['databases'],'scope':'isolated restore; not activated'},indent=2),encoding='utf-8')
        # Claim a new isolated output exclusively. Publish the completion marker
        # last so interrupted publication cannot look like a complete restore.
        if destination.exists():raise ValueError('Restore destination appeared during verification')
        destination.mkdir()
        try:
            for child in stage.iterdir():
                if child.name!='RESTORED.json':child.rename(destination/child.name)
            (stage/'RESTORED.json').rename(destination/'RESTORED.json')
        except Exception:
            # Preserve evidence on partial publication rather than deleting a
            # directory another process might have observed.
            raise RuntimeError('Restore publication incomplete; inspect '+str(destination))
    return {'verified':True,'destination':str(destination),'databases':len(report['databases']),
            'activated':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup',type=Path)
    parser.add_argument('--restore-to',type=Path,help='NEW isolated folder; never a live data directory')
    args=parser.parse_args()
    print(json.dumps(restore(args.backup,args.restore_to) if args.restore_to else verify(args.backup),indent=2))
