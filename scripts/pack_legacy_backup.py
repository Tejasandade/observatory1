"""Losslessly pack an immutable legacy backup, verifying before removing duplicates."""
import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import zipfile
from contextlib import closing
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.backup_recovery import verify,digest


def pack(folder,apply=False,root=ROOT,remove_originals=False,restore_proof=None):
    folder=Path(folder).absolute();base=Path(root).resolve()/'backups'
    if folder.is_symlink() or folder.is_junction() or folder.resolve().parent!=base.resolve() or not re.fullmatch(r'observatory-\d{8}T\d{6}(?:\d{6})?Z',folder.name):
        raise ValueError('Choose one direct legacy backup inside the workspace backups directory')
    folder=folder.resolve()
    if any(x.is_symlink() or x.is_junction() for x in folder.iterdir()):raise ValueError('Backup links are not supported')
    files=sorted(folder.glob('*.sqlite3'));original=sum(x.stat().st_size for x in files)
    if not apply:return {'backup':str(folder),'apply':False,'database_files':[x.name for x in files],'uncompressed_bytes':original,'action':'Verify and losslessly compress; remove exact duplicate databases only after verification'}
    # A completed archive can safely finish pruning after an interrupted cleanup.
    completed=(folder/'VERIFIED.json').exists()
    if completed:
        report=verify(folder)
        manifest=report['databases']
        if not (folder/'LEGACY_SHA256.json').exists():raise ValueError('This is not a converted legacy backup')
    else:
        legacy=json.loads((folder/'SHA256.json').read_text(encoding='utf-8-sig'))
        if not files or 'observatory.sqlite3' not in [x.name for x in files]:raise ValueError('No full legacy database backup')
        if digest(folder/'source.zip')!=legacy.get('source.zip'):raise ValueError('Legacy source checksum mismatch')
        if shutil.disk_usage(folder).free<original+1024**3:raise RuntimeError('Need room for a worst-case archive plus 1 GiB reserve')
        manifest={}
        for file in files:
            if file.resolve().parent!=folder:raise ValueError('Database escaped the backup directory')
            if any(Path(str(file)+suffix).exists() and Path(str(file)+suffix).stat().st_size for suffix in ('-wal','-journal')):raise ValueError('Backup has a nonempty sidecar; do not pack it as immutable')
            print(json.dumps({'stage':'verify_original','database':file.name}),flush=True)
            value=digest(file)
            if value!=legacy.get(file.name):raise ValueError('Legacy database checksum mismatch: '+file.name)
            with closing(sqlite3.connect(file.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
                if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Legacy SQLite integrity failed: '+file.name)
            manifest[file.name]={'bytes':file.stat().st_size,'sha256':value}
        temporary=folder/'.packing-journals.zip'
        if temporary.exists() or (folder/'journals.zip').exists():raise ValueError('Packing output already exists; inspect interrupted work before retrying')
        with zipfile.ZipFile(temporary,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as archive:
            for file in files:
                print(json.dumps({'stage':'compressing','database':file.name}),flush=True);archive.write(file,file.name)
        # Verify every uncompressed byte against the original trusted manifest.
        with zipfile.ZipFile(temporary) as archive:
            for name,item in manifest.items():
                print(json.dumps({'stage':'verify_archive','database':name}),flush=True);value=hashlib.sha256()
                with archive.open(name) as member:
                    for chunk in iter(lambda:member.read(1<<20),b''):value.update(chunk)
                if value.hexdigest()!=item['sha256']:raise ValueError('Packed database checksum mismatch')
        # Publish the new manifest and completion marker before any removal.
        shutil.copyfile(folder/'SHA256.json',folder/'LEGACY_SHA256.json')
        temporary.rename(folder/'journals.zip')
        (folder/'DATABASES.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
        sums={name:digest(folder/name) for name in ('journals.zip','source.zip','DATABASES.json','LEGACY_SHA256.json')}
        (folder/'SHA256.json').write_text(json.dumps(sums,indent=2),encoding='utf-8')
        stamp={'verified':True,'source_only':False,'databases':list(manifest),'format':'compressed-sqlite-v1','converted_from':'legacy uncompressed; contents unchanged'}
        (folder/'VERIFIED.json').write_text(json.dumps(stamp,indent=2),encoding='utf-8')
        verify(folder)
    removed=0
    if not remove_originals:
        return {'backup':str(folder),'verified':True,'archive_bytes':(folder/'journals.zip').stat().st_size,
                'originals_retained':True,'removed_duplicate_bytes':0,'scope':'Compressed archive verified; original recovery files retained pending restore review and approval'}
    if not restore_proof:raise ValueError('A verified isolated restore proof is required before original removal')
    proof=json.loads(Path(restore_proof).read_text(encoding='utf-8-sig'))
    if not proof.get('verified') or Path(proof.get('backup','')).resolve()!=folder or proof.get('databases')!=manifest:
        raise ValueError('Restore proof does not match this exact verified backup')
    for file in files:
        if file.resolve().parent!=folder or file.is_symlink() or file.name not in manifest or digest(file)!=manifest[file.name]['sha256']:
            raise ValueError('Original changed before duplicate removal; retained')
        removed+=file.stat().st_size;file.unlink()
    return {'backup':str(folder),'verified':True,'removed_duplicate_bytes':removed,
            'archive_bytes':(folder/'journals.zip').stat().st_size,
            'net_bytes_saved':removed-(0 if completed else (folder/'journals.zip').stat().st_size),
            'scope':'Legacy backup only; live databases untouched; no history discarded'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('backup',type=Path);parser.add_argument('--apply',action='store_true',help='Create and verify an archive; keep originals')
    parser.add_argument('--remove-originals',action='store_true',help='Remove duplicate original files AFTER a verified restore and explicit approval')
    parser.add_argument('--restore-proof',type=Path,help='RESTORED.json proof from the isolated recovery check')
    args=parser.parse_args();print(json.dumps(pack(args.backup,args.apply,remove_originals=args.remove_originals,restore_proof=args.restore_proof)),flush=True)
