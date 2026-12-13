"""Build a source-only portable runtime bundle. Never includes data or credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def build(destination,root=ROOT):
    root=Path(root).resolve();destination=Path(destination).absolute()
    if destination.exists():raise ValueError('Bundle destination must be new')
    files=[]
    for p in (root/'gold_observatory').rglob('*'):
        if p.is_file() and not p.is_symlink() and not any(x.is_symlink() for x in p.parents) and '__pycache__' not in p.parts and (p.suffix=='.py' or 'static' in p.parts):files.append(p)
    for name in ('pyproject.toml','deploy/candlex.service','deploy/candlex-compact.conf','deploy/server.env.example','deploy/requirements-runtime.txt','deploy/check_host.py','deploy/build_bundle.py','deploy/VPS_MIGRATION.md','scripts/backup.py','scripts/backup_recovery.py','scripts/smoke_compact.py','docs/BACKUP_AND_STORAGE_PLAN_20261029.md','docs/WORKSPACE_VPS_UPGRADE_20261030.md','docs/UPGRADE_EXECUTION_20261029.md'):
        p=root/name
        if p.is_symlink() or not p.is_file():raise ValueError('Missing or linked bundle source: '+name)
        files.append(p)
    manifest={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
    destination.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(destination,'x',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(files):z.write(p,p.relative_to(root))
        z.writestr('BUNDLE.json',json.dumps({'kind':'runtime-source-only','data_included':False,'credentials_included':False,'models_included':False,'files':manifest},indent=2))
    with zipfile.ZipFile(destination) as z:
        for name,expected in manifest.items():
            if hashlib.sha256(z.read(name)).hexdigest()!=expected:raise ValueError('Bundle verification failed')
    return {'bundle':str(destination),'verified':True,'files':len(manifest),'bytes':destination.stat().st_size,'data_included':False,'models_included':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path)
    print(json.dumps(build(p.parse_args().destination),indent=2))
