"""Versioned, hash-checked numeric/JSON projection checkpoints, never pickle."""
import gzip
import hashlib
import io
import json
from pathlib import Path

from .features import FEATURE_VERSION, DETECTOR_VERSION
from .models import Event, Candle, canonical, digest

VERSION = 'projection-checkpoint-v1'
MAX_BYTES = 128 * 1024**2


def producer():
    root = Path(__file__).parent
    return digest({'schema': VERSION, 'feature': FEATURE_VERSION, 'detector': DETECTOR_VERSION,
        'sources': {name: hashlib.sha256((root/name).read_bytes()).hexdigest()
                    for name in ('features.py', 'models.py', 'timeframes.py', 'instruments.py')}})


def freeze(engine):
    # Event models are frozen; feature dictionaries are replaced, never edited.
    # Detach all mutable containers on the owner loop before off-thread encoding.
    return {'series': [(key, list(rows), list(engine.features[key]), engine.series_versions.get(key, 0))
                       for key, rows in engine.series.items()],
            'latest': list(engine.latest.items()),
            'trades': [(market, list(rows)) for market, rows in engine.trades.items()]}


def encode(snapshot):
    value = {'version': VERSION,
        'series': [{'key': list(key), 'events': [e.model_dump() for e in rows],
                    'features': features, 'revision': revision}
                   for key, rows, features, revision in snapshot['series']],
        'latest': [{'key': list(key), 'event': e.model_dump()} for key, e in snapshot['latest']],
        'trades': [{'instrument': market, 'events': [e.model_dump() for e in rows]}
                   for market, rows in snapshot['trades']]}
    raw = canonical(value).encode('utf-8')
    if len(raw) > MAX_BYTES:
        raise ValueError('Projection checkpoint exceeds bounded size')
    body = gzip.compress(raw, compresslevel=3, mtime=0)
    return body, hashlib.sha256(body).hexdigest()


def decode(body, sha256, engine):
    if not isinstance(body, bytes) or len(body) > MAX_BYTES or hashlib.sha256(body).hexdigest() != sha256:
        raise ValueError('Projection checkpoint checksum mismatch')
    with gzip.GzipFile(fileobj=io.BytesIO(body)) as archive:
        raw = archive.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Projection checkpoint expanded size exceeded')
    value = json.loads(raw)
    if value.get('version') != VERSION or len(value['series']) > 128 or len(value['latest']) > 256 or len(value['trades']) > 32:
        raise ValueError('Unsupported checkpoint schema or dimensions')
    for item in value['series']:
        key = tuple(item['key'])
        rows = [Event.model_validate(e) for e in item['events']]
        features = item['features']
        if len(key) != 2 or key in engine.series or len(rows) > 600 or len(rows) != len(features):
            raise ValueError('Invalid checkpoint candle dimensions')
        for i, (event, feature) in enumerate(zip(rows, features)):
            if not isinstance(event.payload, Candle) or not event.payload.complete or (event.instrument,event.payload.timeframe) != key:
                raise ValueError('Checkpoint candle key mismatch')
            if i and rows[i-1].payload.start_us >= event.payload.start_us:
                raise ValueError('Checkpoint candles are not strictly ordered')
            if feature.get('id') != digest({k:v for k,v in feature.items() if k!='id'}):
                raise ValueError('Checkpoint feature identity mismatch')
            if feature.get('event_us') != event.event_us or feature.get('bar_start_us') != event.payload.start_us:
                raise ValueError('Checkpoint feature/candle mismatch')
        engine.series[key] = rows
        engine.features[key] = features
        engine.series_versions[key] = int(item['revision'])
    for item in value['latest']:
        key = tuple(item['key']);event = Event.model_validate(item['event'])
        if len(key) != 2 or isinstance(event.payload, Candle) or key != (event.instrument,event.payload.kind):
            raise ValueError('Checkpoint observation key mismatch')
        engine.latest[key] = event
    for item in value['trades']:
        rows = [Event.model_validate(e) for e in item['events']]
        if len(rows) > 80 or any(e.payload.kind!='trade' or e.instrument!=item['instrument'] for e in rows):
            raise ValueError('Checkpoint trade tape mismatch')
        engine.trades[item['instrument']] = rows
    return engine
