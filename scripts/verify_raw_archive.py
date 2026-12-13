"""Bounded-memory verification of cold body references against original hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_observatory.raw_archive import RawArchiveReader, MAGIC


def verify(path):
    started=time.monotonic();checked=references=0
    with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=3) as db:
        db.execute('BEGIN');reader=RawArchiveReader(db)
        through=db.execute('SELECT cursor FROM raw_archive_progress WHERE id=1').fetchone()[0]
        for raw_id,body,checksum in db.execute('SELECT id,body,body_hash FROM raw_messages WHERE id<=? ORDER BY id',(through,)):
            value=reader.unpack(body,raw_id,checksum)
            if hashlib.sha256(value.encode()).hexdigest()!=checksum:raise ValueError('Raw body hash mismatch at row '+str(raw_id))
            checked+=1;references+=isinstance(body,bytes) and body.startswith(MAGIC)
    return {'status':'verified','through_id':through,'checked':checked,'cold_references':references,'elapsed_s':round(time.monotonic()-started,1)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',default='data/observatory.sqlite3');args=parser.parse_args()
    print(json.dumps(verify(args.database)),flush=True)
