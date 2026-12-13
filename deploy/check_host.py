"""Read-only deployment readiness. Does not install, provision or change quotas."""
import argparse
import json
import os
import platform
import shutil
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.resource_budget import available_memory, MIB


def inspect(root=ROOT,system=None,machine=None,available=None,disk_free=None):
    root=Path(root);system=system or platform.system();machine=machine or platform.machine()
    available=available_memory() if available is None else available
    disk_free=shutil.disk_usage(root).free if disk_free is None else disk_free
    db=root/'data'/'observatory.sqlite3';size=db.stat().st_size if db.exists() else 0
    checks=[{'name':'linux_host','passed':system=='Linux'},
            {'name':'supported_cpu','passed':machine.lower() in ('aarch64','arm64','x86_64','amd64')},
            {'name':'python_3_12_or_newer','passed':sys.version_info>=(3,12)},
            {'name':'available_memory_at_least_1_gib','passed':available is not None and available>=1024*MIB},
            {'name':'disk_headroom','passed':disk_free>=max(10*1024*MIB,size//2)}]
    return {'profile':'compact','system':system,'machine':machine,'python':platform.python_version(),
        'available_memory_mib':None if available is None else round(available/MIB),
        'free_disk_gib':round(disk_free/1024**3,2),'journal_gib':round(size/1024**3,2),
        'checks':checks,'host_checks_pass':all(x['passed'] for x in checks),'oracle_quota_verified':False,
        'notes':['One app process/SQLite writer; no model training on the live host.',
                 'ARM dependency resolution is separate from a real ARM runtime test.',
                 'Native MT5 needs a separate supported Windows collector.',
                 'No claim that a 1 GiB micro VM supports every module.']}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT)
    args=p.parse_args();print(json.dumps(inspect(args.root),indent=2))
