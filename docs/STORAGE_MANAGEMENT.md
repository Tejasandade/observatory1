# Storage management

Market history is preserved. No automatic deletion of candles, trade receipts,
footprints, depth samples, client records, decisions, or evidence is enabled.

New raw-provider bodies use gzip level 3 only when it saves at least 64 bytes.
Small messages remain text. This is lossless: original JSON text, hashes,
receipt times, routing, clock metadata, duplicate receipts and corrections are
unchanged. Existing raw text remains readable. Research export expands gzip
back into original text, keeping the exported dataset format unchanged.
Use the current implementation to export journals containing compressed raw
bodies; old source snapshots do not understand the new storage encoding.

Data health shows journal/WAL size, drive free space, and database allocation
growth after ten minutes. Measurement is cached for sixty seconds and never
scans the project tree during chart polling. Growth is recent, database-only,
and may be bursty; it is not a guaranteed forecast. Low-space warning begins
at the larger of 2 GiB or 10% of drive capacity. The existing 512 MiB capture
headroom gate remains in place.

## Backups

Run `C:\Python312\python.exe scripts/backup.py` from the project directory.
The script makes a consistent SQLite snapshot of each database under `data`,
including nested candle caches, and stores them in `journals.zip`. It checks
SQLite `quick_check` before compression and compares the SHA-256 of each
decompressed member to the verified snapshot. `DATABASES.json` records member
hashes and sizes; `SHA256.json` records archive hashes; `VERIFIED.json` is
written only after all checks succeed. Never treat a folder without that
marker as a completed new-format recovery backup.

The Windows backup command then applies backup retention automatically:
two full copies, three source copies, and all named baselines. Use `--no-rotate`
to deliberately preserve additional recovery copies. Failed/incomplete backups
never trigger rotation. Full backup verification is a heavy disk task; run it
during quiet usage on a laptop with limited memory.

The live projection uses the existing candle index rather than scanning every
historical trade/book row. A bounded cache of 2,048 immutable candle identities
also reduces repeated hashing in feature windows without changing feature
values or revision identities.

Source-only backups use `--source-only`. Source traversal excludes data,
backups, secrets, test artifacts, browser profiles and scratch files at the
directory level, so a source snapshot does not traverse those large trees.
Authentication and connector secrets stay protected separately in `.secrets`;
do not delete that directory or distribute it with research/source archives.

To restore, stop the application, verify archive/member hashes, and extract
the required database member into its original relative location under `data`.
SQLite WAL/SHM files belong to the stopped original database; retain them with
that original recovery copy instead of attaching them to the restored file.
Restart using the source implementation associated with the backup.

## Housekeeping

Preview with `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Manage-Storage.ps1`.
Apply that policy with the same command plus `-Apply` after reviewing the
generated JSON report. Default retention is two full backups, three source
backups, all named baseline snapshots, and the last two days of test folders.
Only explicitly named backup/test directories can be candidates. Live data,
credentials, runtime folders, loose screenshots and ordinary files are never
candidates. Referenced process paths, junctions and symbolic links are refused.
Retained backup checksums must match before cleanup proceeds. The report
records candidates, removed files, failures and bytes freed.

This housekeeping policy does not stop indefinite market-history growth.
Long-term storage needs a disk budget and either more capacity or a verified
cold archive with transparent historical reads. Existing raw-message
compression/compaction should be a separate maintenance operation with a
fresh verified backup and full evidence checks; do not bulk-delete raw data
or VACUUM the live database just to reduce its displayed size.
