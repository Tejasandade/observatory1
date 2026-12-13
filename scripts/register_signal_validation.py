"""Freeze a new forward-paper protocol without modifying trading settings."""
import argparse
import sqlite3
import json
from pathlib import Path

from gold_observatory.validation_gate import register, supersede, DEFAULT_PLAN


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',default='data/observatory.sqlite3')
    parser.add_argument('--output',default=str(DEFAULT_PLAN))
    parser.add_argument('--supersede-reason',help='Explicitly archive the prior plan and register this code/cost candidate with a new evidence boundary')
    args=parser.parse_args()
    with sqlite3.connect(Path(args.db).resolve().as_uri()+'?mode=ro',uri=True,timeout=3) as db:
        db.execute('BEGIN')
        cutoff=db.execute('SELECT COALESCE(MAX(seq),0) FROM autonomous_updates').fetchone()[0]
        profiles={market:json.loads(body)['id'] for market,body in db.execute('SELECT c.instrument,c.body FROM cost_profiles c JOIN (SELECT instrument,MAX(seq) seq FROM cost_profiles GROUP BY instrument) b ON c.seq=b.seq')}
    result=(supersede(args.output,cutoff,args.supersede_reason,cost_profiles=profiles) if args.supersede_reason else register(args.output,cutoff,cost_profiles=profiles))
    print('Registered forward paper protocol at journal sequence',cutoff)
    print('Plan checksum:',result['checksum'])
    print('No settings changed; live orders remain disabled. Older inspected results are excluded.')


if __name__=='__main__':main()
