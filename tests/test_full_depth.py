import gzip
import json
import zlib
import pytest

from gold_observatory.delta_depth import DeltaDepth, DepthSyncError
from gold_observatory.providers import Packet, normalize
from gold_observatory.runtime import Runtime
from gold_observatory.depth_history import depth_history
from test_core import BASE


def snapshot(seq=10, t=BASE):
    # Original decimal spelling must survive; numeric equivalence isn't CRC
    # equivalence. This checksum is computed from the documented wire string.
    return dict(type='ob_updates',sy='BTCUSD',action='snapshot',seq=seq,ts=t,
                a=[['100.00','23'],['100.05','34']],
                b=[['99.04','87'],['98.65','102'],['98.30','16']],
                cs=zlib.crc32(b'100.00:23,100.05:34|99.04:87,98.65:102,98.30:16'))


def test_decimal_strings_crc_delete_insert_and_resynchronization():
    b=DeltaDepth('BTCUSD');b.apply(snapshot())
    assert b.snapshot()['a'][0]==('100.00','23')
    update=dict(type='ob_updates',sy='BTCUSD',action='update',seq=11,ts=BASE+1,
        a=[['100.00','0'],['100.05','710']],b=[['99.50','304']],
        cs=zlib.crc32(b'100.05:710|99.50:304,99.04:87,98.65:102,98.30:16'))
    b.apply(update)
    assert b.snapshot()['a']==[('100.05','710')]
    assert b.snapshot()['b'][0]==('99.50','304')
    with pytest.raises(DepthSyncError):b.apply({**update,'seq':13})
    assert b.sequence is None and not b.bids
    with pytest.raises(DepthSyncError):b.snapshot()
    with pytest.raises(DepthSyncError):b.apply(update)
    b.apply(snapshot(500));assert b.sequence==500
    with pytest.raises(DepthSyncError):b.apply({**snapshot(),'cs':0})
    assert b.sequence is None


@pytest.mark.parametrize('change',[dict(sy='PAXGUSD'),dict(action='error'),dict(a=[['100.00','NaN']]),dict(a=[['100.00','-1']]),dict(a=[[100.0,'23']]),dict(b=[['101','1']]),dict(a=[['100.00','23'],['100','1']])])
def test_invalid_full_book_never_remains_publishable(change):
    b=DeltaDepth('BTCUSD');b.apply(snapshot())
    with pytest.raises(DepthSyncError):b.apply({**snapshot(),**change})
    assert b.sequence is None and not b.asks


def test_compressed_archive_live_fallback_and_price_window(tmp_path):
    path=tmp_path/'depth.db';rt=Runtime(path,offline=True);b=DeltaDepth('BTCUSD')
    for i in range(12):
        t=BASE+i*1_000_000;b.apply(snapshot(i,t))
        p=Packet('delta','book_full',b.snapshot(),t,instrument='delta:BTCUSD')
        rt.accept(p)
    assert rt.engine.latest[('delta:BTCUSD','book')].payload.sequence==11
    assert rt.store.db.execute('SELECT COUNT(*) FROM compressed_depth').fetchone()[0]==3
    assert rt.store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0]==0
    raw=json.loads(gzip.decompress(rt.store.db.execute('SELECT body FROM compressed_depth LIMIT 1').fetchone()[0]))
    assert raw['raw']['a'][0]==['100.00','23']
    fallback=dict(result=dict(symbol='BTCUSD',last_updated_at=BASE+12e6,buy=[dict(price=99,size=1)],sell=[dict(price=100,size=1)]))
    rt.accept(Packet('delta','book_rest',fallback,BASE+12_000_000,instrument='delta:BTCUSD'))
    assert rt.engine.latest[('delta:BTCUSD','book')].payload.coverage=='full_book_checked'
    data=depth_history(path,'delta:BTCUSD',BASE,BASE+12_000_000,100)
    assert len(data['samples'])==3 and all(x['coverage']=='full_book_checked' for x in data['samples'])
    clipped=depth_history(path,'delta:BTCUSD',BASE,BASE+12_000_000,100,99,100.02)
    assert len(clipped['samples'][0]['asks'])==1 and len(clipped['samples'][0]['bids'])==1
    assert not depth_history(path,'delta:PAXGUSD',BASE,BASE+12_000_000)['samples']
    rt.store.close()
