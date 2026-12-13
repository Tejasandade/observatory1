import gzip
import json

from gold_observatory.features import MarketEngine
from gold_observatory.projection_checkpoint import freeze, encode
from gold_observatory.storage import Store
from gold_observatory.models import Event, Quote
from test_core import event, BASE


def checkpoint(store, engine):
    assert store.save_checkpoint(store.checkpoint_marker(),encode(freeze(engine)))


def test_checkpoint_tail_is_identical_to_full_replay_including_revisions(tmp_path):
    store=Store(str(tmp_path/'journal.sqlite3'));engine=MarketEngine()
    for i in range(630):store.ingest(event(i),None,engine)
    quote=Event(instrument='delta:PAXGUSD',event_us=BASE,received_us=BASE+1000,channel='quote',payload=Quote(bid=4000,ask=4001))
    store.ingest(quote,None,engine);checkpoint(store,engine)
    for i in range(630,635):store.ingest(event(i),None,engine)
    store.ingest(event(620,close=4623,received=BASE+650*60_000_000),None,engine)
    loaded=store.replay(MarketEngine(),bounded_live=True)
    assert store.replay_info['mode']=='checkpoint' and store.replay_info['replayed_events']==6
    assert loaded.fingerprint()==engine.fingerprint()==store.replay(MarketEngine()).fingerprint()
    assert loaded.latest==engine.latest and loaded.series_versions==engine.series_versions
    store.close()


def test_corrupt_or_incompatible_checkpoint_falls_back_without_partial_state(tmp_path):
    store=Store(str(tmp_path/'journal.sqlite3'));engine=MarketEngine()
    for i in range(30):store.ingest(event(i),None,engine)
    checkpoint(store,engine)
    store.db.execute("UPDATE projection_checkpoints SET body=?",(b'corrupt',));store.db.commit()
    loaded=store.replay(MarketEngine(),bounded_live=True)
    assert store.replay_info['mode']=='full' and loaded.fingerprint()==engine.fingerprint()
    checkpoint(store,engine)
    store.db.execute("UPDATE projection_checkpoints SET producer='old-code'");store.db.commit()
    assert store.replay(MarketEngine(),bounded_live=True).fingerprint()==engine.fingerprint()
    assert store.replay_info['mode']=='full'
    store.close()


def test_history_mutation_invalidates_checkpoint_and_features_repair(tmp_path):
    store=Store(str(tmp_path/'journal.sqlite3'));engine=MarketEngine()
    for i in range(30):store.ingest(event(i),None,engine)
    checkpoint(store,engine)
    store.db.execute('DELETE FROM features');store.db.commit()
    loaded=store.replay(MarketEngine(),bounded_live=True)
    assert store.replay_info['mode']=='full'
    assert loaded.fingerprint()==engine.fingerprint() and store.stats()['features']==30
    store.close()


def test_empty_journal_does_not_publish_a_checkpoint():
    store=Store(':memory:');assert store.checkpoint_marker() is None
    assert not store.save_checkpoint(None,encode(freeze(MarketEngine())))
    store.close()
