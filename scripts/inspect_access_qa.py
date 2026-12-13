"""Print only login audit results and session ages, never tokens or hashes."""
import sqlite3,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with sqlite3.connect((root/'.secrets/pilot/access.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
    print('Recent audit (age seconds, account, action, result):')
    for at,subject,action,result in db.execute('SELECT at,subject,action,result FROM access_audit ORDER BY seq DESC LIMIT 12'):
        print(round(time.time()-at,1),subject,action,result)
