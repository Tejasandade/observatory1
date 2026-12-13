"""Offline compact-profile route check on isolated sample storage, not live data."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ['GOLD_DEPLOY_PROFILE']='compact'
from fastapi.testclient import TestClient
from gold_observatory.app import create_app


def run():
    from gold_observatory.access import AccessSettings
    started=time.monotonic();results={}
    (ROOT/'tmp').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='compact-smoke-',dir=ROOT/'tmp') as folder:
        previous=Path.cwd();os.chdir(folder)
        try:
            app=create_app(str(Path(folder)/'sample.sqlite3'),True,AccessSettings())
            with TestClient(app) as c:
                for url in ('/status','/','/api/state?instrument=delta:PAXGUSD&timeframe=5m','/api/live-snapshot?instrument=delta:PAXGUSD&timeframe=5m','/api/depth-snapshot?instrument=delta:BTCUSD','/api/workspace/layouts'):
                    r=c.get(url);results[url]=r.status_code
                    if r.status_code!=200:raise RuntimeError('Offline smoke failed: '+url+' '+r.text[:200])
        finally:os.chdir(previous)
    return {'profile':'compact','isolated_fixture':True,'production_data_read':False,'routes':results,'elapsed_s':round(time.monotonic()-started,3),'actual_linux_arm_test':False}


if __name__=='__main__':print(json.dumps(run(),indent=2))
