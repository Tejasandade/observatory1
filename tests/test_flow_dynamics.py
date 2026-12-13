import copy
import pytest

from gold_observatory.flow_dynamics import economic_features,sampled_quote_flow,FEATURE_NAMES


def data():
    books=[]
    for i in range(49):
        b=dict(event_us=i*5_000_000-1,received_us=i*5_000_000,sequence=i+1,mid=100+i*.001,
            bid=99.9+i*.001,ask=100.1+i*.001,bid_size=20,ask_size=10,values=[1/3,1/3,1/3,.16,20,3])
        books.append(b)
    trades=[dict(id=str(i),event_us=i*10_000_000,received_us=i*10_000_000+1000,price=100.05,size=1,side='buy') for i in range(24)]
    return books,trades


def test_recency_economic_features_exclude_future_receipts_and_operational_metrics():
    books,trades=data();before=economic_features(books,trades,0,240_000_000,100,.5)
    future=copy.deepcopy(books[-1]);future.update(event_us=230_000_000,received_us=241_000_000,mid=999)
    after=economic_features(books+[future],trades+[dict(id='late',event_us=230_000_000,received_us=241_000_000,price=999,size=999,side='sell')],0,240_000_000,100,.5)
    assert before==after and len(before)==len(FEATURE_NAMES)
    assert not any(k in name for name in FEATURE_NAMES for k in ('coverage','gap_seconds','delay_seconds','duplicate_fraction'))
    assert before[FEATURE_NAMES.index('last_60s_trade_size_imbalance')]==1
    assert before[FEATURE_NAMES.index('last_mid_minus_mark')]>0


def test_sampled_quote_flow_is_explicit_net_quote_proxy_and_does_not_bridge_gaps():
    books,_=data();a=books[0];b={**books[1],'bid':a['bid'],'ask':a['ask'],'bid_size':30,'ask_size':10}
    assert sampled_quote_flow(a,b)>0
    assert sampled_quote_flow(a,{**b,'received_us':20_000_000}) is None
    assert sampled_quote_flow(a,{**b,'sequence':a['sequence']}) is None


def test_recency_window_without_fresh_depth_fails_closed():
    books,trades=data()
    with pytest.raises(ValueError):economic_features(books[:-4],trades,0,240_000_000,100,.5)


def test_economic_reader_respects_receipt_cutoff_and_rejects_corrupt_or_unknown_flow(tmp_path):
    import gzip
    from gold_observatory.flow_dynamics import read_dynamics
    from test_microstructure import START,END,database,fixture
    path=tmp_path/'capture.sqlite3';db=database(path)
    _,trades=fixture();volume=sum(t['size'] for t in trades)
    a=read_dynamics(path,'delta:PAXGUSD',START,END,volume,100,.5)
    assert a['quality']['eligible'] and len(a['values'])==len(FEATURE_NAMES)
    db.execute('INSERT INTO chart_trade_receipts VALUES(?,?,?,?,?,?,?)',
        ('late',END-1_000_000,END+1,999.,999.,'sell','delta:PAXGUSD'));db.commit()
    b=read_dynamics(path,'delta:PAXGUSD',START,END,volume,100,.5)
    assert a['values']==b['values'] and a['source_hash']==b['source_hash']
    db.execute("UPDATE chart_trade_receipts SET side='unknown' WHERE id IN ('1','2')");db.commit()
    c=read_dynamics(path,'delta:PAXGUSD',START,END,volume,100,.5)
    assert c['values'] is None and 'ambiguous_trade_receipts' in c['quality']['reasons']
    db.execute('UPDATE compressed_depth SET body=? WHERE event_us=?',
               (gzip.compress(b'{}'),START));db.commit()
    d=read_dynamics(path,'delta:PAXGUSD',START,END,volume,100,.5)
    assert d['values'] is None and d['quality']['invalid_books']==1
    db.close()
