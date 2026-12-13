"""Single-writer SQLite journal and append-only feature revisions.

Raw provider bodies are saved before normalization. Invalid responses remain
auditable. No credentials or request headers are journaled.
"""
from __future__ import annotations

import hashlib
import gzip
import json
import sqlite3
import logging
import time
from pathlib import Path

from .models import Candle, Event, canonical, digest, now_us
from .storage_health import pack_raw


class JournalConnection(sqlite3.Connection):
    """Nested transaction scopes join the enclosing packet transaction."""
    def __enter__(self):
        self._scope_depth = getattr(self, '_scope_depth', 0) + 1
        return self

    def __exit__(self, exc_type, exc, traceback):
        if exc_type is not None:
            self._scope_failed = True
        self._scope_depth -= 1
        if self._scope_depth:
            return False
        failed = getattr(self, '_scope_failed', False)
        self._scope_failed = False
        if failed:
            self.rollback()
            if exc_type is None:
                raise RuntimeError('Nested journal transaction failed')
            return False
        return super().__exit__(exc_type, exc, traceback)


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, factory=JournalConnection)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS schema_info(version INTEGER PRIMARY KEY);
            INSERT OR IGNORE INTO schema_info VALUES(1);
            CREATE TABLE IF NOT EXISTS raw_messages(
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, channel TEXT NOT NULL,
                received_us INTEGER NOT NULL, body TEXT NOT NULL, body_hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL,
                raw_id INTEGER REFERENCES raw_messages(id), instrument TEXT NOT NULL,
                kind TEXT NOT NULL, event_us INTEGER NOT NULL, received_us INTEGER NOT NULL,
                body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS event_time ON events(instrument,event_us);
            CREATE INDEX IF NOT EXISTS event_projection ON events(instrument,kind,event_us,received_us);
            CREATE INDEX IF NOT EXISTS candle_history ON events(instrument,json_extract(body,'$.payload.timeframe'),event_us DESC,seq DESC) WHERE kind='candle';
            CREATE TABLE IF NOT EXISTS features(
                seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, instrument TEXT NOT NULL,
                timeframe TEXT NOT NULL, event_us INTEGER NOT NULL, available_us INTEGER NOT NULL,
                body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS feature_time ON features(instrument,timeframe,event_us,available_us);
            CREATE TABLE IF NOT EXISTS quality_issues(
                id INTEGER PRIMARY KEY, received_us INTEGER NOT NULL, source TEXT NOT NULL,
                channel TEXT NOT NULL, raw_id INTEGER REFERENCES raw_messages(id), reason TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS levels(
                seq INTEGER PRIMARY KEY, id TEXT NOT NULL, created_us INTEGER NOT NULL,
                status TEXT NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS drawings(
                seq INTEGER PRIMARY KEY, id TEXT NOT NULL, created_us INTEGER NOT NULL,
                status TEXT NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS paper_signals(
                seq INTEGER PRIMARY KEY, id TEXT NOT NULL, updated_us INTEGER NOT NULL,
                body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS paper_by_id ON paper_signals(id,seq);
            CREATE TABLE IF NOT EXISTS open_interest(
                seq INTEGER PRIMARY KEY, raw_id INTEGER REFERENCES raw_messages(id),
                timeframe TEXT NOT NULL, start_us INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS oi_interval ON open_interest(timeframe,start_us,seq);
            CREATE TABLE IF NOT EXISTS trade_theses(
                seq INTEGER PRIMARY KEY, id TEXT NOT NULL, version INTEGER NOT NULL,
                body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS raw_receipt ON raw_messages(received_us);
            CREATE TABLE IF NOT EXISTS entry_assessments(
                seq INTEGER PRIMARY KEY, id TEXT NOT NULL, assessed_us INTEGER NOT NULL,
                body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS entry_by_id ON entry_assessments(id,seq);
            CREATE TABLE IF NOT EXISTS clock_calibrations(id TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS market_assessments(
                seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, instrument TEXT NOT NULL,
                timeframe TEXT NOT NULL, available_us INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS market_assessment_time ON market_assessments(instrument,timeframe,available_us);
            CREATE TABLE IF NOT EXISTS decision_evidence(
                seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, instrument TEXT NOT NULL,
                available_us INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS autonomous_updates(
                seq INTEGER PRIMARY KEY, id TEXT NOT NULL, instrument TEXT NOT NULL,
                updated_us INTEGER NOT NULL, stage TEXT NOT NULL, body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS autonomous_by_id ON autonomous_updates(id,seq);
            CREATE INDEX IF NOT EXISTS autonomous_by_market ON autonomous_updates(instrument,seq);
            CREATE TABLE IF NOT EXISTS cost_profiles(
                seq INTEGER PRIMARY KEY, instrument TEXT NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS compressed_depth(
                seq INTEGER PRIMARY KEY, instrument TEXT NOT NULL,
                event_us INTEGER NOT NULL, received_us INTEGER NOT NULL, body BLOB NOT NULL);
            CREATE INDEX IF NOT EXISTS compressed_depth_time ON compressed_depth(instrument,event_us,received_us);
            CREATE TABLE IF NOT EXISTS projection_generation(id INTEGER PRIMARY KEY CHECK(id=1), value INTEGER NOT NULL);
            INSERT OR IGNORE INTO projection_generation VALUES(1,0);
            CREATE TABLE IF NOT EXISTS projection_checkpoints(
                id INTEGER PRIMARY KEY CHECK(id=1), through_seq INTEGER NOT NULL,
                anchor TEXT NOT NULL, generation INTEGER NOT NULL, producer TEXT NOT NULL,
                created_us INTEGER NOT NULL, sha256 TEXT NOT NULL, body BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS raw_archive_blocks(
                id TEXT PRIMARY KEY, body BLOB NOT NULL, raw_bytes INTEGER NOT NULL,
                rows INTEGER NOT NULL, first_received_us INTEGER NOT NULL,last_received_us INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS raw_archive_progress(
                id INTEGER PRIMARY KEY CHECK(id=1),cursor INTEGER NOT NULL,blocks INTEGER NOT NULL,
                rows INTEGER NOT NULL,saved_bytes INTEGER NOT NULL);
            INSERT OR IGNORE INTO raw_archive_progress VALUES(1,0,0,0,0);
        """)
        # Additive migration. Legacy raw packets intentionally retain NULL routing;
        # their documented legacy identities remain PAXGUSD / XAUUSD on replay.
        for table in ("raw_messages", "quality_issues", "open_interest"):
            columns = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            if "instrument" not in columns:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN instrument TEXT")
        self.db.execute("UPDATE open_interest SET instrument=json_extract(body,'$.instrument') WHERE instrument IS NULL")
        self.db.execute("CREATE INDEX IF NOT EXISTS oi_market_interval ON open_interest(instrument,timeframe,start_us,seq)")
        self.db.execute("INSERT OR IGNORE INTO schema_info VALUES(2)")
        self.db.execute("INSERT OR IGNORE INTO schema_info VALUES(3)")
        for column, kind in (("clock_id","TEXT"),("host_received_us","INTEGER")):
            if column not in {r[1] for r in self.db.execute('PRAGMA table_info(raw_messages)')}:
                self.db.execute(f'ALTER TABLE raw_messages ADD COLUMN {column} {kind}')
        self.db.execute("INSERT OR IGNORE INTO schema_info VALUES(4)")
        self.db.execute("INSERT OR IGNORE INTO schema_info VALUES(5)")
        self.db.execute("INSERT OR IGNORE INTO schema_info VALUES(6)")
        self.db.commit()
        self.initialize_counters()
        for table in ('events','features'):
            for action in ('DELETE','UPDATE'):
                self.db.execute(f'CREATE TRIGGER IF NOT EXISTS checkpoint_{table}_{action.lower()} AFTER {action} ON {table} BEGIN UPDATE projection_generation SET value=value+1 WHERE id=1; END')
        self.db.commit()

    def initialize_counters(self):
        # Bootstrap once, then let the same insert/delete transactions maintain
        # exact counts. Repeated full-archive scans contend with live capture on
        # a small laptop even when the scan itself runs in another thread.
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('CREATE TABLE IF NOT EXISTS journal_counters(name TEXT PRIMARY KEY, rows INTEGER NOT NULL CHECK(rows>=0))')
            for table in ('raw_messages', 'events', 'features', 'quality_issues'):
                if self.db.execute('SELECT 1 FROM journal_counters WHERE name=?', (table,)).fetchone() is None:
                    total = self.db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                    self.db.execute('INSERT INTO journal_counters VALUES(?,?)', (table,total))
                self.db.execute(f"CREATE TRIGGER IF NOT EXISTS count_{table}_insert AFTER INSERT ON {table} BEGIN UPDATE journal_counters SET rows=rows+1 WHERE name='{table}'; END")
                self.db.execute(f"CREATE TRIGGER IF NOT EXISTS count_{table}_delete AFTER DELETE ON {table} BEGIN UPDATE journal_counters SET rows=rows-1 WHERE name='{table}'; END")

    def save_decision_evidence(self, row):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO decision_evidence(id,instrument,available_us,body) VALUES(?,?,?,?)',
                            (row['id'],row['instrument'],row['available_us'],canonical(row)))

    def ingest_depth(self, event, packet, engine):
        # Retain the original decimal-string checked state and its normalized
        # observation together. Every 100ms incremental update is not archived.
        saved=getattr(self,'_depth_saved',{})
        if event.received_us-saved.get(event.instrument,0) >= 5_000_000:
            value = {'event':event.model_dump(), 'raw':packet.body,
                     'timing':packet.timing, 'sampling':'validated state every 5 seconds'}
            # Lossless level 6 retains every sampled state and original decimal
            # string. Measured ~17% smaller than level 3 for recent depth books.
            body = gzip.compress(canonical(value).encode('utf-8'), compresslevel=6)
            with self.db:
                self.db.execute('INSERT INTO compressed_depth(instrument,event_us,received_us,body) VALUES(?,?,?,?)',
                                (event.instrument,event.event_us,event.received_us,body))
            saved[event.instrument]=event.received_us
            self._depth_saved=saved
        engine.apply(event)
        return True

    def latest_depth(self):
        rows=self.db.execute('SELECT c.body FROM compressed_depth c JOIN (SELECT instrument,MAX(seq) seq FROM compressed_depth GROUP BY instrument) b ON c.seq=b.seq')
        return [Event.model_validate(json.loads(gzip.decompress(r[0]))['event']) for r in rows]

    def save_autonomous(self, row):
        with self.db:
            self.db.execute('INSERT INTO autonomous_updates(id,instrument,updated_us,stage,body) VALUES(?,?,?,?,?)',
                            (row['id'],row['instrument'],row['updated_us'],row['stage'],canonical(row)))

    def autonomous_rows(self, instrument=None, before=0, limit=40, active_only=False):
        # Select latest state BEFORE filtering or paging, so an old active
        # revision can never resurrect a finished plan.
        query='SELECT a.* FROM autonomous_updates a JOIN (SELECT id,MAX(seq) seq FROM autonomous_updates GROUP BY id) b ON a.seq=b.seq WHERE 1=1'
        args=[]
        if instrument:
            query+=' AND a.instrument=?';args.append(instrument)
        if before:
            query+=' AND a.seq<?';args.append(before)
        terminal="'expired','invalidated','cancelled','suspended','stopped','target_reached','time_exit'"
        query+=f' AND a.stage {"NOT IN" if active_only else "IN"} ({terminal})'
        query+=' ORDER BY a.seq DESC LIMIT ?';args.append(limit)
        return [{**json.loads(r['body']),'cursor':r['seq']} for r in self.db.execute(query,args)]

    def autonomous_history(self, instrument, before=0):
        rows=self.autonomous_rows(instrument,before,41)
        return {'items':rows[:40],'next_cursor':rows[39]['cursor'] if len(rows)>40 else None}

    def autonomous_trace(self, identifier, before=0):
        rows=self.db.execute('SELECT seq,body FROM autonomous_updates WHERE id=? AND (?=0 OR seq<?) ORDER BY seq DESC LIMIT 101',
                             (identifier,before,before)).fetchall()
        return {'items':[json.loads(r['body']) for r in reversed(rows[:100])],
                'next_cursor':rows[99]['seq'] if len(rows)>100 else None}

    def autonomous_stats(self, instrument):
        query='SELECT a.stage,a.body FROM autonomous_updates a JOIN (SELECT id,MAX(seq) seq FROM autonomous_updates GROUP BY id) b ON a.seq=b.seq WHERE a.instrument=?'
        counts={}; outcomes=[]; unknown=0
        for row in self.db.execute(query,(instrument,)):
            counts[row['stage']]=counts.get(row['stage'],0)+1
            body=json.loads(row['body'])
            if body.get('paper') and body['paper'].get('net_r') is not None:
                outcomes.append(body['paper']['net_r'])
            if row['stage']=='suspended' and body.get('paper'):
                unknown+=1
        return {'counts':counts,'resolved_paper':len(outcomes),'unknown_paper_paths':unknown,
                'mean_scenario_net_r':sum(outcomes)/len(outcomes) if outcomes else None,
                'total_scenario_net_r':sum(outcomes) if outcomes else None,
                'basis':'Forward sampled bid/ask paper paths; configured additional cost scenarios. No cash sizing, broker fills, calibrated probabilities or validated edge.'}

    def save_cost_profile(self, row):
        with self.db:
            self.db.execute('INSERT INTO cost_profiles(instrument,body) VALUES(?,?)',(row['instrument'],canonical(row)))

    def cost_profiles(self):
        return {r['instrument']:json.loads(r['body']) for r in self.db.execute('SELECT c.* FROM cost_profiles c JOIN (SELECT instrument,MAX(seq) seq FROM cost_profiles GROUP BY instrument) b ON c.seq=b.seq')}

    def raw(self, source: str, channel: str, received_us: int, body, instrument=None, timing=None) -> int:
        # Preserve even non-finite JSON extension values for quarantine; domain
        # models still reject them. This is archival text, not a valid feature.
        text = json.dumps(body, sort_keys=True, separators=(",", ":"))
        with self.db:
            timing = timing or {}
            cursor = self.db.execute("INSERT INTO raw_messages(source,channel,received_us,body,body_hash,instrument,clock_id,host_received_us) VALUES(?,?,?,?,?,?,?,?)", (source, channel, received_us, pack_raw(text), hashlib.sha256(text.encode()).hexdigest(), instrument, timing.get('clock_id'),timing.get('host_received_us')))
        return cursor.lastrowid

    def save_clock(self, calibration):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO clock_calibrations VALUES(?,?)',
                            (calibration['id'],canonical(calibration)))

    def save_market_assessment(self, row):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO market_assessments(id,instrument,timeframe,available_us,body) VALUES(?,?,?,?,?)',
                            (row['id'],row['instrument'],row['timeframe'],row['available_us'],canonical(row)))

    def ingest(self, event: Event, raw_id: int | None, engine) -> bool:
        if isinstance(event.payload, Candle):
            # Several timeframes can share an interval end. Match the natural
            # candle key, not just the timestamp, when detecting revisions.
            previous = self.db.execute("SELECT body FROM events WHERE instrument=? AND kind='candle' AND event_us=? ORDER BY seq DESC", (event.instrument, event.event_us))
            for row in previous:
                prior = Event.model_validate_json(row[0])
                if prior.payload.timeframe != event.payload.timeframe:
                    continue
                if prior.payload == event.payload:
                    return False
                # A -> B -> A is a real provider correction, not a duplicate of
                # the first A. Keep a distinct, explicitly internal revision.
                event = event.model_copy(update={"ingest_revision": prior.ingest_revision + 1})
                break
        # Commit event first. A crash between event and feature writes is repaired
        # by deterministic projection replay on the next startup.
        with self.db:
            cursor = self.db.execute("INSERT OR IGNORE INTO events(id,raw_id,instrument,kind,event_us,received_us,body) VALUES(?,?,?,?,?,?,?)", (event.identity(), raw_id, event.instrument, event.payload.kind, event.event_us, event.received_us, event.model_dump_json()))
        if cursor.rowcount == 0:
            return False
        self.save_features(engine.apply(event))
        return True

    def save_features(self, features):
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO features(id,instrument,timeframe,event_us,available_us,body) VALUES(?,?,?,?,?,?)", [(f["id"], f["instrument"], f["timeframe"], f["event_us"], f["available_us"], canonical(f)) for f in features])

    def replay(self, engine, repair=True, bounded_live=False):
        started=time.monotonic();checkpoint_seq=0
        self.replay_info={'mode':'full','checkpoint_seq':0,'replayed_events':0}
        if bounded_live:
            try:
                from .projection_checkpoint import producer, decode
                row=self.db.execute('SELECT * FROM projection_checkpoints WHERE id=1').fetchone()
                generation=self.db.execute('SELECT value FROM projection_generation WHERE id=1').fetchone()[0]
                if row and row['producer']==producer() and row['generation']==generation:
                    anchor=self.db.execute('SELECT id FROM events WHERE seq=?',(row['through_seq'],)).fetchone()
                    if anchor and anchor[0]==row['anchor']:
                        # Decode into a fresh object; a failed checkpoint must
                        # not partially populate the full-replay fallback.
                        loaded=decode(row['body'],row['sha256'],type(engine)())
                        engine=loaded;checkpoint_seq=row['through_seq']
                        self.replay_info.update(mode='checkpoint',checkpoint_seq=checkpoint_seq)
            except Exception:
                logging.getLogger(__name__).warning('Projection checkpoint rejected; replaying the journal',exc_info=True)
        query="SELECT body FROM events ORDER BY seq"
        if bounded_live:
            # All candle revisions still replay and repair their features. Other
            # events have no derived history: the live engine retains one latest
            # observation per kind and at most 80 trade receipts per market.
            # Keep those exact projections without decoding every old book.
            keep=[]
            groups=self.db.execute("SELECT DISTINCT instrument,kind FROM events WHERE kind!='candle'").fetchall()
            for instrument,kind in groups:
                order='event_us DESC,received_us DESC,seq DESC' if kind=='trade' else 'event_us DESC,seq DESC'
                limit=80 if kind=='trade' else 1
                keep.extend(r[0] for r in self.db.execute(
                    f"SELECT seq FROM events WHERE instrument=? AND kind=? ORDER BY {order} LIMIT ?",
                    (instrument,kind,limit)))
            ids=','.join(str(seq) for seq in keep) or 'NULL'
            # Read candle revisions through their existing partial index. The
            # previous OR query could scan every historical trade/book row in
            # the multi-GB journal just to reconstruct a small live projection.
            # UNION keeps every candle revision and the same latest observations,
            # merged in original receipt sequence for deterministic repair.
            source='events NOT INDEXED' if checkpoint_seq else 'events INDEXED BY candle_history'
            query=f"SELECT body,seq FROM {source} WHERE kind='candle' AND seq>{checkpoint_seq} UNION ALL SELECT body,seq FROM events WHERE seq IN ({ids}) AND seq>{checkpoint_seq} ORDER BY seq"
        for row in self.db.execute(query):
            features = engine.apply(Event.model_validate_json(row[0]))
            if repair:
                self.save_features(features)
            self.replay_info['replayed_events']+=1
        self.replay_info['elapsed_ms']=round((time.monotonic()-started)*1000,1)
        return engine

    def checkpoint_marker(self):
        row=self.db.execute('SELECT seq,id FROM events ORDER BY seq DESC LIMIT 1').fetchone()
        generation=self.db.execute('SELECT value FROM projection_generation WHERE id=1').fetchone()[0]
        return (row[0],row[1],generation) if row else None

    def save_checkpoint(self, marker, encoded):
        if not marker:return False
        from .projection_checkpoint import producer
        if marker[2]!=self.db.execute('SELECT value FROM projection_generation WHERE id=1').fetchone()[0]:return False
        body,checksum=encoded
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO projection_checkpoints VALUES(1,?,?,?,?,?,?,?)',
                (*marker,producer(),now_us(),checksum,body))
        return True

    def issue(self, source, channel, reason, raw_id=None, instrument=None):
        with self.db:
            self.db.execute("INSERT INTO quality_issues(received_us,source,channel,reason,raw_id,instrument) VALUES(?,?,?,?,?,?)", (now_us(), source, channel, str(reason)[:400], raw_id, instrument))

    def stats(self):
        return dict(self.db.execute('SELECT name,rows FROM journal_counters'))

    @staticmethod
    def read_stats(path):
        """Four maintained counters; no repeated multi-GB archive scan."""
        db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=2)
        try:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='journal_counters'").fetchone():
                return dict(db.execute('SELECT name,rows FROM journal_counters'))
            # Read-only compatibility for archives never opened by this version.
            return {table: db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                    for table in ('raw_messages', 'events', 'features', 'quality_issues')}
        finally:
            db.close()

    def recent_issues(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM quality_issues ORDER BY id DESC LIMIT 10")]

    def add_level(self, data, level_id, created_us):
        with self.db:
            self.db.execute("INSERT INTO levels(id,created_us,status,body) VALUES(?,?,?,?)", (level_id, created_us, "active", canonical(data)))

    def levels(self):
        return [{**json.loads(r["body"]), "id": r["id"], "created_us": r["created_us"], "status": r["status"]} for r in self.db.execute("SELECT * FROM levels WHERE seq IN (SELECT MAX(seq) FROM levels GROUP BY id) ORDER BY seq DESC")]

    def archive_level(self, level_id):
        rows = self.db.execute("SELECT * FROM levels WHERE id=? ORDER BY seq DESC LIMIT 1", (level_id,)).fetchone()
        if not rows:
            return False
        with self.db:
            self.db.execute("INSERT INTO levels(id,created_us,status,body) VALUES(?,?,?,?)", (level_id, now_us(), "archived", rows["body"]))
        return True

    def close(self):
        self.db.close()

    def save_drawing(self, data, drawing_id, status="active"):
        timestamp = now_us()
        with self.db:
            self.db.execute("INSERT INTO drawings(id,created_us,status,body) VALUES(?,?,?,?)", (drawing_id, timestamp, status, canonical(data)))
        return {**data,'id':drawing_id,'created_us':timestamp,'status':status}

    def drawings(self):
        return [{**json.loads(r["body"]), "id": r["id"], "created_us": r["created_us"], "status": r["status"]}
                for r in self.db.execute("SELECT * FROM drawings WHERE seq IN (SELECT MAX(seq) FROM drawings GROUP BY id) ORDER BY seq DESC")]

    def save_signal(self, signal):
        with self.db:
            self.db.execute("INSERT INTO paper_signals(id,updated_us,body) VALUES(?,?,?)", (signal["id"], now_us(), canonical(signal)))

    def save_thesis(self, thesis):
        with self.db:
            self.db.execute('INSERT INTO trade_theses(id,version,body) VALUES(?,?,?)',
                            (thesis['id'], thesis['version'], canonical(thesis)))

    def theses(self):
        return [json.loads(r[0]) for r in self.db.execute('SELECT body FROM trade_theses WHERE seq IN (SELECT MAX(seq) FROM trade_theses GROUP BY id) ORDER BY seq DESC')]

    def save_entry_assessment(self, assessment):
        with self.db:
            self.db.execute('INSERT INTO entry_assessments(id,assessed_us,body) VALUES(?,?,?)',
                            (assessment['id'], assessment['assessed_us'], canonical(assessment)))

    def entry_history(self, instrument):
        return [json.loads(r[0]) for r in self.db.execute("SELECT body FROM entry_assessments WHERE json_extract(body,'$.instrument')=? ORDER BY seq DESC LIMIT 40", (instrument,))]

    def latest_entry_assessment(self, identifier):
        row = self.db.execute('SELECT body FROM entry_assessments WHERE id=? ORDER BY seq DESC LIMIT 1', (identifier,)).fetchone()
        return json.loads(row[0]) if row else None

    def signals(self):
        return [json.loads(r[0]) for r in self.db.execute("SELECT body FROM paper_signals WHERE seq IN (SELECT MAX(seq) FROM paper_signals GROUP BY id) ORDER BY seq DESC LIMIT 500")]

    def signal_history(self,instrument,before=0,status="all"):
        rows = self.db.execute("""SELECT seq,body FROM paper_signals
            WHERE seq IN (SELECT MAX(seq) FROM paper_signals GROUP BY id)
            AND json_extract(body,'$.instrument')=?
            AND json_extract(body,'$.status') NOT IN ('pending','active')
            AND (?=0 OR seq<?) AND (?='all' OR json_extract(body,'$.status')=?)
            ORDER BY seq DESC LIMIT 31""",(instrument,before,before,status,status)).fetchall()
        page = rows[:30]
        return {"items":[json.loads(r["body"]) for r in page],"next_cursor":page[-1]["seq"] if len(rows)>30 else None}

    def save_oi(self,body,raw_id):
        row = self.db.execute("SELECT body FROM open_interest WHERE instrument=? AND timeframe=? AND start_us=? ORDER BY seq DESC LIMIT 1",(body["instrument"],body["timeframe"],body["start_us"])).fetchone()
        if row and json.loads(row[0])["id"]==body["id"]:
            return False
        with self.db:
            self.db.execute("INSERT INTO open_interest(raw_id,instrument,timeframe,start_us,body) VALUES(?,?,?,?,?)",(raw_id,body["instrument"],body["timeframe"],body["start_us"],canonical(body)))
        return True

    def oi_series(self,frame,instrument="delta:PAXGUSD"):
        rows = self.db.execute("""SELECT body FROM open_interest WHERE instrument=? AND timeframe=? AND seq IN
            (SELECT MAX(seq) FROM open_interest WHERE instrument=? AND timeframe=? GROUP BY start_us)
            ORDER BY start_us DESC LIMIT 600""",(instrument,frame,instrument,frame))
        return [json.loads(r[0]) for r in rows][::-1]
