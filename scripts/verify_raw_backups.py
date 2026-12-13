"""Compare each independent raw recovery file with its committed SQLite block."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import time


def verify(database,directory):
    started=time.monotonic();count=size=0
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True,timeout=3) as db:
        db.execute('BEGIN')
        for block_id,body in db.execute('SELECT id,body FROM raw_archive_blocks ORDER BY rowid'):
            backup=Path(directory)/(block_id+'.raw.gz')
            if backup.is_symlink() or not backup.is_file():raise ValueError('Missing independent recovery file: '+block_id)
            if hashlib.sha256(backup.read_bytes()).digest()!=hashlib.sha256(body).digest():
                raise ValueError('Independent recovery file differs from committed block: '+block_id)
            count+=1;size+=len(body)
    return dict(status='verified',blocks=count,bytes=size,elapsed_s=round(time.monotonic()-started,1))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',default='data/observatory.sqlite3')
    parser.add_argument('--directory',default='backups/raw-body-recovery')
    args=parser.parse_args();print(json.dumps(verify(args.database,args.directory)),flush=True)
