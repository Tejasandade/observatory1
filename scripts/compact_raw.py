"""Bounded, resumable lossless body compression; no deleted observation rows."""
import argparse
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_observatory.raw_archive import prepare_file, commit
from gold_observatory.models import now_us


def run(database, seconds=60, backup='backups/raw-body-recovery', sleep=.05):
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
    started=time.monotonic();blocks=saved=0;last_report=0
    with sqlite3.connect(database,timeout=2) as db:
        db.execute('PRAGMA busy_timeout=2000')
        while time.monotonic()-started<seconds:
            if shutil.disk_usage(Path(database).resolve().parent).free<2*1024**3:raise RuntimeError('Cold compression stopped at 2 GiB disk reserve')
            chunk=prepare_file(database,now_us()-7*86400_000_000,512,backup)
            before=db.execute('SELECT cursor FROM raw_archive_progress WHERE id=1').fetchone()[0]
            try:
                committed=commit(db,chunk);saved+=committed
            except sqlite3.OperationalError:
                db.rollback();time.sleep(.2);continue
            blocks+=bool(chunk['block'] and committed)
            if time.monotonic()-last_report>15:
                progress=dict(zip(('cursor','blocks','rows','saved_bytes'),db.execute('SELECT cursor,blocks,rows,saved_bytes FROM raw_archive_progress').fetchone()))
                print(json.dumps(progress),flush=True);last_report=time.monotonic()
            # Runtime maintenance can advance the cursor during preparation.
            # A stale chunk is a harmless retry, not the end of cold history.
            if chunk['cursor']<=chunk['from_cursor'] and before==chunk['from_cursor']:break
            time.sleep(sleep)
    return {'blocks_this_run':blocks,'body_bytes_saved_this_run':saved,'elapsed_s':round(time.monotonic()-started,1)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',default='data/observatory.sqlite3')
    parser.add_argument('--seconds',type=int,default=60)
    parser.add_argument('--backup',default='backups/raw-body-recovery')
    args=parser.parse_args()
    if not 1<=args.seconds<=3600:parser.error('Choose a bounded run from 1 to 3600 seconds')
    print(json.dumps(run(args.database,args.seconds,args.backup)),flush=True)
