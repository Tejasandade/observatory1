"""Small per-user preferences and declared paper sessions, separate from evidence."""
import json
import sqlite3
import threading
import zlib
from pathlib import Path
from uuid import uuid4

from .models import now_us


class WorkspaceError(ValueError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


class WorkspaceStore:
    LIMITS = {'layouts': 24, 'risk': 8, 'sessions': 50}

    def __init__(self, path):
        if str(path) != ':memory:':
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('''CREATE TABLE IF NOT EXISTS workspace_records (
            id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL,
            name TEXT NOT NULL, revision INTEGER NOT NULL, updated_us INTEGER NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0, payload BLOB NOT NULL)''')
        self.db.execute('CREATE INDEX IF NOT EXISTS workspace_owner ON workspace_records(owner,kind,archived)')
        if 'summary' not in {r[1] for r in self.db.execute('PRAGMA table_info(workspace_records)')}:
            self.db.execute("ALTER TABLE workspace_records ADD COLUMN summary TEXT NOT NULL DEFAULT '{}'")
        self.db.commit()

    def close(self):
        with self.lock:
            self.db.close()

    def _kind(self, kind):
        if kind not in self.LIMITS:
            raise WorkspaceError(404, 'Unknown workspace collection')

    def list(self, owner, kind):
        self._kind(kind)
        with self.lock:
            rows = self.db.execute('SELECT id,kind,name,revision,updated_us,summary FROM workspace_records WHERE owner=? AND kind=? AND archived=0 ORDER BY updated_us DESC', (owner, kind)).fetchall()
            return [{**dict(r),'summary':json.loads(r['summary'])} for r in rows]

    def get(self, owner, kind, ident):
        self._kind(kind)
        with self.lock:
            row = self.db.execute('SELECT * FROM workspace_records WHERE id=? AND owner=? AND kind=? AND archived=0', (ident, owner, kind)).fetchone()
        if row is None:
            raise WorkspaceError(404, 'Saved item not found')
        return {k: row[k] for k in ('id', 'kind', 'name', 'revision', 'updated_us')} | {'payload': json.loads(zlib.decompress(row['payload']))}

    def put(self, owner, kind, name, payload, ident=None, revision=None):
        self._kind(kind)
        name = name.strip()
        if not 1 <= len(name) <= 80:
            raise WorkspaceError(422, 'Choose a name of 1–80 characters')
        encoded = json.dumps(payload, allow_nan=False, separators=(',', ':')).encode('utf-8')
        if len(encoded) > (2_000_000 if kind == 'sessions' else 48_000):
            raise WorkspaceError(413, 'Saved item exceeds its size budget')
        packed = zlib.compress(encoded, 3)
        summary = {}
        if kind == 'risk':summary={'instrument':payload.get('instrument')}
        if kind == 'sessions':
            from .performance import metrics
            trades = payload.get('state',{}).get('manual',[])
            # Declared manual cohort; bounded display metrics only, never research promotion.
            summary = {'instrument':payload['input']['instrument'],'timeframe':payload['input']['timeframe'],
                       'tags':payload.get('tags',[]),'notes':payload.get('notes','')[:240],
                       'review':metrics([{k:v for k,v in t.items() if k in ('id','outcome','net_r','ambiguous')} |
                           {'id':str(t.get('id','')), 'exit_us':t.get('exit_us') if isinstance(t.get('exit_us'),(int,float)) else 0,
                            'cost_r':t.get('cost_r') if isinstance(t.get('cost_r'),(int,float)) else 0} for t in trades]),
                       'cohort':'declared_manual_replay'}
        summary = json.dumps(summary,allow_nan=False,separators=(',',':'))
        with self.lock, self.db:
            if ident:
                current = self.get(owner, kind, ident)
                if revision != current['revision']:
                    raise WorkspaceError(409, 'This item changed in another tab. Reload before saving.')
                self.db.execute('UPDATE workspace_records SET name=?,payload=?,summary=?,revision=revision+1,updated_us=? WHERE id=? AND owner=?', (name, packed, summary, now_us(), ident, owner))
            else:
                # Archived records count too: no unlimited disk growth by save/archive cycles.
                n = self.db.execute('SELECT COUNT(*) FROM workspace_records WHERE owner=? AND kind=?', (owner, kind)).fetchone()[0]
                if n >= self.LIMITS[kind]:
                    raise WorkspaceError(409, 'Saved-item limit reached; update an existing item or export it.')
                ident = str(uuid4())
                self.db.execute('INSERT INTO workspace_records VALUES (?,?,?,?,1,?,0,?,?)', (ident, owner, kind, name, now_us(), packed, summary))
        return self.get(owner, kind, ident)

    def archive(self, owner, kind, ident, revision):
        with self.lock, self.db:
            current = self.get(owner, kind, ident)
            if revision != current['revision']:
                raise WorkspaceError(409, 'This item changed in another tab. Reload before archiving.')
            self.db.execute('UPDATE workspace_records SET archived=1,revision=revision+1,updated_us=? WHERE id=? AND owner=?', (now_us(), ident, owner))
        return {'archived': True}
