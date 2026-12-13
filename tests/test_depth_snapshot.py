from types import SimpleNamespace
from gold_observatory.depth_snapshot import snapshot
from gold_observatory.models import Book


def runtime(book=None):
    return SimpleNamespace(engine=SimpleNamespace(latest={} if book is None else {
        ('delta:PAXGUSD','book'):SimpleNamespace(payload=book,event_us=10000000,received_us=11000000)}))


def test_no_book_and_other_market_do_not_reuse_a_different_market():
    assert snapshot(runtime(),'delta:BTCUSD',12000000)['book'] is None
    book=Book(bids=[{'price':100,'size':2}],asks=[{'price':101,'size':1}],coverage='top_15_snapshot')
    assert snapshot(runtime(book),'delta:BTCUSD',12000000)['book'] is None


def test_display_copy_retains_source_clocks_crc_and_full_coverage():
    book=Book(bids=[{'price':100-i*.1,'size':1} for i in range(100)],asks=[{'price':100.1+i*.1,'size':2} for i in range(100)],coverage='full_book_checked',sequence=123,checksum=456)
    result=snapshot(runtime(book),'delta:PAXGUSD',13000000)['book']
    assert result['coverage']=='full_book_checked' and result['sequence']==123 and result['checksum']==456
    assert result['event_us']==10000000 and result['received_us']==11000000
    assert result['age_s']==3 and result['receipt_age_s']==2
    assert len(result['bids'])<100 and len(book.bids)==100
    assert result['display_window_bps']==200


def test_partial_depth_is_never_relabelled_as_checked_full_book():
    book=Book(bids=[{'price':100,'size':1}],asks=[{'price':101,'size':1}],coverage='top_15_snapshot')
    value=snapshot(runtime(book),'delta:PAXGUSD',12000000)['book']
    assert value['coverage']=='top_15_snapshot' and value['checksum'] is None
