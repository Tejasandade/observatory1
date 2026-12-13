"""Lossless compressed cold blocks inside SQLite, with transparent raw reads.

Raw rows, hashes, receipt clocks and all foreign keys remain in place. Replacing
body encodings never deletes a market observation. A block and its references
commit atomically. SQLite backups include both without external dependencies.
"""
from collections import OrderedDict
import gzip
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import struct
import os
from uuid import uuid4

from .storage_health import unpack_raw, pack_raw

MAGIC=b'CXRB1'
MAX_BLOCK=4*1024**2
BLOCK_MAGIC=b'CXRW1'


def block_encode(rows):
    value=bytearray(BLOCK_MAGIC+struct.pack('>I',len(rows)))
    for row in rows:
        body=row['body'].encode()
        value.extend(struct.pack('>QI',row['id'],len(body)))
        value.extend(bytes.fromhex(row['hash']));value.extend(body)
    return bytes(value)


def block_decode(raw):
    if raw[:5]!=BLOCK_MAGIC or len(raw)<9:raise ValueError('Unknown raw archive schema')
    count=struct.unpack('>I',raw[5:9])[0]
    if count>1024:raise ValueError('Raw archive record count exceeds bound')
    rows=[];offset=9
    for _ in range(count):
        if offset+44>len(raw):raise ValueError('Truncated raw archive header')
        raw_id,length=struct.unpack('>QI',raw[offset:offset+12]);checksum=raw[offset+12:offset+44].hex();offset+=44
        if offset+length>len(raw):raise ValueError('Truncated raw archive body')
        rows.append({'id':raw_id,'hash':checksum,'body':raw[offset:offset+length].decode()});offset+=length
    if offset!=len(raw):raise ValueError('Unexpected raw archive trailing bytes')
    return rows


class RawArchiveReader:
    def __init__(self, db):
        self.db=db
        self.cache=OrderedDict()

    def unpack(self, body, expected_id=None, expected_hash=None):
        if not isinstance(body,bytes) or not body.startswith(MAGIC):
            return unpack_raw(body)
        if len(body)!=49:raise ValueError('Invalid raw archive reference')
        block_id=body[5:37].hex();raw_id,index=struct.unpack('>QI',body[37:])
        if expected_id is not None and raw_id!=expected_id:raise ValueError('Raw archive parent row mismatch')
        rows=self.cache.get(block_id)
        if rows is None:
            value=self.db.execute('SELECT body FROM raw_archive_blocks WHERE id=?',(block_id,)).fetchone()
            if not value:raise ValueError('Missing raw archive block')
            with gzip.GzipFile(fileobj=io.BytesIO(value[0])) as archive:raw=archive.read(MAX_BLOCK+1)
            if len(raw)>MAX_BLOCK or hashlib.sha256(raw).hexdigest()!=block_id:
                raise ValueError('Raw archive block checksum mismatch')
            rows=block_decode(raw);self.cache[block_id]=rows
            if len(self.cache)>2:self.cache.popitem(last=False)
        self.cache.move_to_end(block_id)
        if index>=len(rows):raise ValueError('Raw archive row outside block')
        row=rows[index]
        if row['id']!=raw_id or hashlib.sha256(row['body'].encode()).hexdigest()!=row['hash']:
            raise ValueError('Raw archive row identity mismatch')
        if expected_hash is not None and row['hash']!=expected_hash:raise ValueError('Raw archive parent checksum mismatch')
        return row['body']


def prepare(db, cutoff_us, limit=512):
    """Read at most one bounded chunk. Compress and verify before write lock."""
    progress=db.execute('SELECT cursor FROM raw_archive_progress WHERE id=1').fetchone()
    cursor=progress[0] if progress else 0
    candidates=db.execute('SELECT id,body,body_hash,received_us FROM raw_messages WHERE id>? AND received_us<? ORDER BY id LIMIT ?',
                          (cursor,cutoff_us,min(1024,max(1,limit))))
    selected=[];content=[];size=0;last=cursor
    for raw_id,body,checksum,received in candidates:
        if isinstance(body,bytes) and body.startswith(MAGIC):last=raw_id;continue
        text=unpack_raw(body)
        encoded=text.encode();item={'id':raw_id,'hash':checksum,'body':text}
        contribution=len(encoded)+44
        if contribution>MAX_BLOCK//2:
            if not selected:last=raw_id
            break
        if size+contribution>MAX_BLOCK-1024:break
        if hashlib.sha256(encoded).hexdigest()!=checksum:raise ValueError('Original raw body checksum mismatch')
        last=raw_id;size+=contribution
        selected.append((raw_id,body,checksum,received))
        content.append(item)
    if not content:return {'from_cursor':cursor,'cursor':last,'rows':[],'block':None,'saved':0}
    raw=block_encode(content)
    if len(raw)>MAX_BLOCK:raise ValueError('Raw archive block exceeds bound')
    block_id=hashlib.sha256(raw).hexdigest();packed=gzip.compress(raw,compresslevel=6,mtime=0)
    # Verify the actual produced bytes before an old body encoding is replaced.
    if gzip.decompress(packed)!=raw:raise ValueError('Raw archive compression verification failed')
    old=sum(len(body.encode()) if isinstance(body,str) else len(body) for _,body,_,_ in selected)
    saved=old-len(packed)-len(selected)*49
    if saved<max(1024,old*.1):return {'from_cursor':cursor,'cursor':last,'rows':[],'block':None,'saved':0}
    return {'from_cursor':cursor,'cursor':last,'rows':selected,'block':(block_id,packed,len(raw),len(selected),min(r[3] for r in selected),max(r[3] for r in selected)),
            'saved':saved,'old_body_bytes':old}


def prepare_file(path, cutoff_us, limit=512, backup_dir=None):
    with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        value=prepare(db,cutoff_us,limit)
    if value['block'] and backup_dir:backup_chunk(value,backup_dir)
    return value


def backup_chunk(chunk, directory):
    """Verified recovery copy for precisely the bodies being re-encoded."""
    block=chunk['block']
    if not block:return
    directory=Path(directory).resolve();directory.mkdir(parents=True,exist_ok=True)
    if directory.is_symlink():raise ValueError('Raw archive backup cannot be a link')
    target=directory/(block[0]+'.raw.gz');temporary=directory/(block[0]+'.'+uuid4().hex+'.tmp')
    checksum=hashlib.sha256(block[1]).hexdigest()
    if not target.exists():
        try:
            with temporary.open('xb') as stream:stream.write(block[1]);stream.flush();os.fsync(stream.fileno())
            if hashlib.sha256(temporary.read_bytes()).hexdigest()!=checksum:raise ValueError('Raw backup file checksum mismatch')
            # Publish once. Two compactors may prepare the same block; never
            # replace an existing recovery file another Windows reader opened.
            try:os.link(temporary,target)
            except FileExistsError:pass
        finally:
            if temporary.exists():temporary.unlink()
    if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest()!=checksum:raise ValueError('Existing raw backup checksum mismatch')
    chunk['backup']={'path':str(target),'sha256':checksum}


def commit(db, chunk):
    block=chunk['block']
    if block:
        proof=chunk.get('backup',{});backup=Path(proof.get('path',''))
        if not backup.is_file() or backup.is_symlink() or hashlib.sha256(backup.read_bytes()).hexdigest()!=proof.get('sha256'):
            raise ValueError('A verified raw-body recovery backup is required')
    with db:
        db.execute('BEGIN IMMEDIATE')
        current=db.execute('SELECT cursor FROM raw_archive_progress WHERE id=1').fetchone()[0]
        if chunk['from_cursor']!=current or chunk['cursor']<=current:return 0
        if block:
            db.execute('INSERT OR IGNORE INTO raw_archive_blocks VALUES(?,?,?,?,?,?)',block)
            for index,(raw_id,body,checksum,received) in enumerate(chunk['rows']):
                ref=MAGIC+bytes.fromhex(block[0])+struct.pack('>QI',raw_id,index)
                changed=db.execute('UPDATE raw_messages SET body=? WHERE id=? AND body_hash=? AND body=?',(ref,raw_id,checksum,body))
                if changed.rowcount!=1:raise ValueError('Raw body changed before archive commit')
        db.execute('UPDATE raw_archive_progress SET cursor=?,blocks=blocks+?,rows=rows+?,saved_bytes=saved_bytes+? WHERE id=1',
                   (chunk['cursor'],int(block is not None),len(chunk['rows']),chunk['saved']))
    return chunk['saved']


def restore_backup(db, path):
    """Restore only backed-up body encodings; never overwrite row metadata."""
    path=Path(path)
    with gzip.open(path,'rb') as stream:raw=stream.read(MAX_BLOCK+1)
    if len(raw)>MAX_BLOCK or hashlib.sha256(raw).hexdigest()!=path.name.split('.')[0]:
        raise ValueError('Raw recovery backup checksum mismatch')
    rows=block_decode(raw)
    for row in rows:
        if hashlib.sha256(row['body'].encode()).hexdigest()!=row['hash']:raise ValueError('Raw recovery row checksum mismatch')
    restored=0
    with db:
        db.execute('BEGIN IMMEDIATE')
        for row in rows:
            cur=db.execute('UPDATE raw_messages SET body=? WHERE id=? AND body_hash=?',(pack_raw(row['body']),row['id'],row['hash']))
            if cur.rowcount!=1:raise ValueError('Raw recovery metadata does not match this database')
            restored+=1
    return restored
