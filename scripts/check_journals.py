"""Read-only integrity checks. Do not alter journal or checkpoint files."""
import json,sqlite3
from pathlib import Path
for path in (Path(__file__).resolve().parents[1]/'data').glob('*.sqlite3'):
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=20) as db:
        result=[r[0] for r in db.execute('PRAGMA quick_check')]
        print(json.dumps({'journal':path.name,'quick_check':result}))
        if result!=['ok']:raise SystemExit(1)
