import copy
import gzip
import json
import sqlite3
import zlib

import pytest

from gold_observatory.microstructure import FEATURE_NAMES,checked_top,read_flow,summarize

START=1792574700000000
END=START+240000000


def book(t,seq):
    bids=[['100.0','100'],['99.9','200']];asks=[['100.1','80'],['100.2','180']]
    spelling=lambda rows:','.join(':'.join(p) for p in rows)
    crc=zlib.crc32((spelling(asks)+'|'+spelling(bids)).encode()) & 0xffffffff
    return {'event':{'instrument':'delta:PAXGUSD','channel':'book_full','event_us':t,'received_us':t+100000,
        'historical':False,'payload':{'coverage':'full_book_checked','sequence':seq,'checksum':crc,
            'bids':[{'price':float(p),'size':float(s)} for p,s in bids],
            'asks':[{'price':float(p),'size':float(s)} for p,s in asks]}},
        'raw':{'type':'book_full','sy':'PAXGUSD','ts':t,'seq':seq,'cs':crc,'a':asks,'b':bids}}


def fixture():
    books=[checked_top(book(t,i),'delta:PAXGUSD',t,t+100000) for i,t in enumerate(range(START-5000000,END,5000000))]
    trades=[{'id':str(i),'event_us':t,'received_us':t+100000,'price':100.,'size':2.,'side':'buy' if i%3 else 'sell'}
        for i,t in enumerate(range(START+1000000,END-1000000,4000000))]
    return books,trades


def test_checked_book_inputs_and_known_time_prefix_are_enforced():
    books,trades=fixture();volume=sum(t['size'] for t in trades)
    f=summarize(books,trades,[],START,END,volume)
    assert f['eligible'] and len(f['values'])==len(FEATURE_NAMES)==24
    assert f['book_coverage']>.99 and f['volume_ratio']==1. and not f['identity_verified']
    future=copy.deepcopy(trades[-1]);future.update(id='future',received_us=END+1,size=999999.)
    late=copy.deepcopy(books[-1]);late.update(received_us=END+1)
    assert summarize(books+[late],trades+[future],[],START,END,volume)==f
    corrupt=book(START,1);corrupt['raw']['a'][0][1]='800'
    with pytest.raises(ValueError,match='checksum'):checked_top(corrupt,'delta:PAXGUSD',START,START+100000)


def test_missing_depth_interruptions_and_duplicate_ambiguity_block_eligibility():
    books,trades=fixture();volume=sum(t['size'] for t in trades)
    missing=summarize(books[:4],trades,[],START,END,volume)
    assert not missing['eligible'] and 'insufficient_fresh_depth' in missing['reasons']
    gaps=[{'received_us':START+1000000}]
    assert 'known_stream_interruption' in summarize(books,trades,gaps,START,END,volume)['reasons']
    duplicate=[dict(trades[0],id='dup'+str(i)) for i in range(3)]
    f=summarize(books,trades+duplicate,[],START,END,volume+6)
    assert not f['eligible'] and f['duplicate_fraction']>.01
    assert 'captured_volume_not_reconciled' in summarize(books,trades,[],START,END,volume*2)['reasons']


def database(path):
    db=sqlite3.connect(path)
    db.executescript('''CREATE TABLE compressed_depth(instrument TEXT,event_us INTEGER,received_us INTEGER,body BLOB);
        CREATE TABLE chart_trade_receipts(id TEXT,event_us INTEGER,received_us INTEGER,price REAL,size REAL,side TEXT,instrument TEXT);
        CREATE TABLE chart_archived_trade_receipts(id TEXT,event_us INTEGER,received_us INTEGER,price REAL,size REAL,side TEXT,instrument TEXT);
        CREATE TABLE chart_flow_gaps(instrument TEXT,received_us INTEGER,reason TEXT);''')
    _,trades=fixture()
    for i,t in enumerate(range(START-5000000,END,5000000)):
        db.execute('INSERT INTO compressed_depth VALUES(?,?,?,?)',('delta:PAXGUSD',t,t+100000,gzip.compress(json.dumps(book(t,i)).encode())))
    for t in trades:db.execute('INSERT INTO chart_trade_receipts VALUES(?,?,?,?,?,?,?)',tuple(t[k] for k in ('id','event_us','received_us','price','size','side'))+('delta:PAXGUSD',))
    db.commit();return db


def test_read_only_snapshot_excludes_future_receipts_and_detects_corrupt_books(tmp_path):
    path=tmp_path/'capture.sqlite3';db=database(path)
    _,trades=fixture();volume=sum(t['size'] for t in trades)
    a=read_flow(path,START,END,volume);assert a['eligible']
    db.execute('INSERT INTO chart_trade_receipts VALUES(?,?,?,?,?,?,?)',('late',END-1000000,END+1,100.,10000.,'buy','delta:PAXGUSD'));db.commit()
    b=read_flow(path,START,END,volume)
    assert a['values']==b['values'] and a['source_hash']==b['source_hash']
    db.execute('UPDATE compressed_depth SET body=? WHERE event_us=?',(gzip.compress(b'{}'),START));db.commit()
    c=read_flow(path,START,END,volume)
    assert not c['eligible'] and c['invalid_books']==1
    db.close()
