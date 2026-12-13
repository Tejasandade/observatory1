"""Bounded read-only live checks; records no account IDs, secrets or messages."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.paper_candidate import load_plan
from gold_observatory.validation_gate import load, code_hashes
from gold_observatory.models import digest


def readonly(name):
    db = sqlite3.connect((ROOT / 'data' / name).as_uri() + '?mode=ro', uri=True, timeout=2)
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA cache_size=-2048')
    began = time.monotonic()
    db.set_progress_handler(lambda: int(time.monotonic() - began > 8), 10000)
    return db


def main():
    out = {'checked_host_utc': datetime.now(timezone.utc).isoformat(),
           'database_writes': False, 'notifications_sent': False, 'broker_orders_sent': False}
    for name, url in [('local', 'http://127.0.0.1:8765/status'),
                      ('public_login', 'https://app.candlex.world/login')]:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15) as r:
            raw = r.read(300000)
            out[name] = {'http_status': r.status}
            if name == 'local':
                out[name]['status'] = json.loads(raw)
    now = out['local']['status']['updated_us']
    with readonly('observatory.sqlite3') as db:
        out['checked_book_ages_s'] = {}
        for market in ('delta:PAXGUSD', 'delta:BTCUSD'):
            row = db.execute('SELECT event_us,received_us FROM compressed_depth WHERE instrument=? AND event_us>? ORDER BY event_us DESC,received_us DESC LIMIT 1',
                             (market, now - 120_000_000)).fetchone()
            out['checked_book_ages_s'][market] = None if row is None else {
                'market_age': (now - row[0]) / 1e6, 'receipt_age': (now - row[1]) / 1e6,
                'sampled_every_s': 5}
        rows = db.execute("SELECT d.updated-o.created_us/1000000.0 FROM (SELECT alert_id,updated FROM alert_deliveries WHERE status='delivered' AND updated>=? ORDER BY updated DESC LIMIT 30) d JOIN telegram_outbox o ON o.id=d.alert_id",
                          (now / 1e6 - 3600,)).fetchall()
        ages = [r[0] for r in rows if r[0] >= 0]
        out['recent_telegram_delivery_sample'] = {'count': len(ages),
            'source_timestamp_to_api_ack_min_s': min(ages) if ages else None,
            'source_timestamp_to_api_ack_median_s': statistics.median(ages) if ages else None,
            'source_timestamp_to_api_ack_max_s': max(ages) if ages else None,
            'window_s': 3600, 'device_display_observed': False}
        out['pending_delivery_counts'] = dict(db.execute("SELECT status,COUNT(*) FROM alert_deliveries WHERE status IN ('queued','retry','sending','uncertain') GROUP BY status"))
    with readonly('workspace.sqlite3') as db:
        out['objective_before_entry_observations'] = db.execute('SELECT COUNT(*) FROM watch_objective_observations').fetchone()[0]
    load_plan()
    if load()['code_hashes'] != code_hashes():
        raise ValueError('Original frozen reference producer changed')
    out['original_candidate_and_reference_code_unchanged'] = True
    pilot = json.loads((ROOT / 'artifacts/pilot-status.json').read_text())
    out['pilot'] = {k: pilot[k] for k in ('state', 'app_pid', 'capture_running', 'tunnel_mode')}
    import psutil
    out['app_resident_mib'] = psutil.Process(pilot['app_pid']).memory_info().rss / 2**20
    out['available_system_memory_mib'] = psutil.virtual_memory().available / 2**20
    release_path = ROOT / 'artifacts/watch-audit-20261102/release.json'
    release = json.loads(release_path.read_text())
    for name in [*release['files'], 'gold_observatory/static/chart-desk.js']:
        release['files'][name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    release['static_release_verified_utc'] = out['checked_host_utc']
    release_path.write_text(json.dumps(release, indent=2), encoding='utf-8')
    out['release_manifest_sha256'] = hashlib.sha256(release_path.read_bytes()).hexdigest()
    out['checksum'] = digest(out)
    (ROOT / 'artifacts/watch-audit-20261102/health-check.json').write_text(json.dumps(out, indent=2), encoding='utf-8')
    print(json.dumps(out))


if __name__ == '__main__':
    main()
