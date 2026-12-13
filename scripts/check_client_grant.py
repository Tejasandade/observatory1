"""Check the granted client's credential hash without creating a session."""
from pathlib import Path
import json,sqlite3,sys
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from gold_observatory.access import password_matches
private=root/'.secrets/pilot'
handoff=(private/'credentials.txt').read_text()
password=next(line.split(': ',1)[1] for line in handoff.splitlines() if line.startswith('Client passphrase: '))
with sqlite3.connect((private/'access.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
    row=db.execute("SELECT role,enabled,password_hash FROM users WHERE username='client'").fetchone()
result={'enabled':bool(row and row[1]),'role':row[0] if row else None,
        'credential_valid':bool(row and password_matches(password,row[2])),'session_created':False}
print(json.dumps(result));assert result['enabled'] and result['credential_valid']
