"""Create first pilot grants once; never print or pass passwords as arguments."""
import argparse
import json
import re
import secrets
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.access import AccessStore

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--owner-email',required=True)
    parser.add_argument('--client-email',required=True)
    args=parser.parse_args()
    emails=[args.owner_email.strip().lower(),args.client_email.strip().lower()]
    if len(set(emails))!=2 or any(not re.fullmatch(r'[a-z0-9._+\-]+@[a-z0-9.\-]+\.[a-z]{2,}',e) for e in emails):
        raise SystemExit('Two distinct exact email addresses are required; wildcard access is refused.')
    private=ROOT/'.secrets/pilot'
    if not private.is_dir():raise SystemExit('Run prepare-pilot.ps1 first to secure the directory.')
    config=private/'config.json'
    database=private/'access.sqlite3'
    if config.exists() or database.exists():
        raise SystemExit('Pilot already exists. Use the owner page/CLI to manage accounts; setup will not overwrite credentials.')
    store=AccessStore(str(database))
    passwords={name:secrets.token_urlsafe(24) for name in ('owner','client')}
    try:
        store.grant('owner',passwords['owner'],'owner')
        store.grant('client',passwords['client'],'trader')
        (private/'credentials.txt').write_text(
            'OWNER-PRIVATE HANDOFF — do not send this entire file to the client.\n'
            'The current URL is shown in artifacts/pilot-link.html after Start-Pilot.cmd.\n'
            f'Owner contact: {emails[0]}\nOwner username: owner\nOwner passphrase: {passwords["owner"]}\n\n'
            f'Client contact: {emails[1]}\nClient username: client\nClient passphrase: {passwords["client"]}\n\n'
            'Send the client ONLY the URL and its own username/passphrase, privately.\n'
            'Sign in using the Observatory account above. The temporary pilot uses app authentication over HTTPS, without the experimental Cloudflare email/PIN gate.\n'
            'Use /owner from the owner account to revoke, disable or reset access.\n'
            'This file records initial credentials only; a later reset does not update it.\n',encoding='utf-8')
        config.write_text(json.dumps({'allowed_emails':emails,'gateway_mode':'app_login','port':8765,'workspace':'Private client demo'},indent=2),encoding='utf-8')
        import sqlite3
        with sqlite3.connect(private/'access.initial-backup.sqlite3') as backup:
            store.db.backup(backup)
        print('Owner and client created. Credentials are in the owner-private pilot directory; none were logged.')
    finally:store.close()

if __name__=='__main__':main()
