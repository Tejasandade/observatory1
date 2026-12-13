from gold_observatory.candle_audit import candle_audit
from gold_observatory.storage import Store
from gold_observatory.features import MarketEngine
from test_core import BASE,event


def test_closed_revisions_are_auditable_and_market_isolated(tmp_path):
    path=tmp_path/'revisions.db';store=Store(str(path));engine=MarketEngine()
    original=event(0,volume=3_911_791)
    store.ingest(original,None,engine)
    store.ingest(original.model_copy(update=dict(received_us=original.received_us+1_000_000)),None,engine)
    changed=original.model_copy(update=dict(received_us=original.received_us+2_000_000,
        payload=original.payload.model_copy(update=dict(volume=3_911_800))))
    store.ingest(changed,None,engine)
    result=candle_audit([('live',path)],'delta:PAXGUSD','1m',BASE)
    assert len(result['revisions'])==2 and result['distinct_values']==2
    assert [r['volume'] for r in result['revisions']]==[3_911_791,3_911_800]
    assert not candle_audit([('live',path)],'delta:BTCUSD','1m',BASE)['revisions']
    assert 'aggregated' in candle_audit([('live',path)],'delta:PAXGUSD','3m',BASE)['message']
    store.close()
