# Recovery and storage preparation

No full production backup, cold migration, journal deletion or live VACUUM was performed. The owner confirmed no backup destination is available yet. The verified source snapshot is not a journal backup.

## Commands ready for an external destination

Use a private drive/folder; full archives contain account password hashes/session metadata and client records. They do not contain raw tunnel tokens or private environment files. Encrypt the external volume or destination using its supported facilities before transporting it. Do not upload these archives to a public location.

```powershell
python scripts/backup.py --destination E:/CandlexRecovery --plan
python scripts/backup.py --destination E:/CandlexRecovery --no-rotate
python scripts/backup_recovery.py E:/CandlexRecovery/observatory-TIMESTAMP
python scripts/backup_recovery.py E:/CandlexRecovery/observatory-TIMESTAMP --restore-to E:/CandlexRehearsal
```

The path above is an example, not a detected drive. Preflight is read only, includes all journal databases and known/configured access databases, and assumes no compression saving. A snapshot is pinned in SQLite so committed WAL changes are included. Every copied database passes quick_check and its streamed ZIP member hash is checked. Restoration verifies the independent manifest, extracts into a new isolated folder, checks SQLite again, and publishes its completion marker last. It cannot overwrite or activate the live workspace.

Access databases restore under `data/__account_recovery__/` for explicit private placement during cutover; they are never activated by the restore tool. Match the intended database to GOLD_ACCESS_DB. Separately preserve environment values, cloud tunnel credentials and any Windows-encrypted credentials using their supported secure recovery process. Windows DPAPI credentials cannot simply be moved to Linux. Revoke old sessions during an agreed hosting cutover.

## Current storage boundary

The main database is about 18.8 GiB, with about 22 GiB free on D:. That is insufficient for conservative snapshot/archive/rehearsal headroom. Re-run preflight because capture keeps growing. Plan at least 64 GiB of free recovery space for current data plus rehearsal and growth, preferably on independent storage; actual preflight remains authoritative.

```powershell
python -m gold_observatory.storage_plan --root . --output artifacts/storage-capacity-NEW.json
```

This additional capacity report includes WAL and reusable SQLite pages. Reusable pages reduce future allocation but do not shrink the file. A report is not an integrity certificate.

Keep hot chart/capture state on the live volume; move older immutable raw blocks into a hashed cold tier only after recovery rehearsal. Preserve source IDs, exchange/receipt clocks, CRC coverage, revisions and raw links. Before enabling any tier migration, test footprints, all history readers, replay, candle audit and forecast data lineage against the restored copy. Do not silently discard data to meet a VPS limit. A future archive budget must stop admission or request more storage before losing evidence.

Source snapshots can follow existing verified retention. Full database retention belongs on external/off-machine storage with its own verified policy. Oracle's included object-storage quota is not a sufficient indefinite backup plan for this growing dataset.
