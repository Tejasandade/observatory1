# Storage recovery and restarting the pilot

The October 6 journal failure was an SQLite disk I/O error after the D: drive reached zero free bytes. Saving independent decision updates failed, so new plans were suspended. Historical data was not deleted as a recovery step. An older verified backup was relocated to C:\Users\tejas\ObservatoryBackups\observatory-20261005T174316Z; its copied files were hashed before their originals were removed. The owner subsequently freed additional D: space.

Runtime capture now checks available space on the database drive at most once every two seconds. Below 512 MiB, it pauses capture and new decisions before further runtime journal writes and shows an explicit storage message. It stays paused until restart: missed quotes must not silently become a known paper-trade path. This is a reserve for safe operation, not a disk quota or an automatic history-deletion policy.

If storage pauses, free space or relocate backups first, then run Start-Pilot.cmd. Never delete live SQLite WAL/SHM files to free space. The temporary Cloudflare URL changes on each pilot restart; share the new link only after sign-in and capture are verified. Account credentials and MT5 setup are retained.

The focused storage/core/autonomous regression suite passed: 44 tests. The complete prior release suite passed 203 tests. Read-only journal checking uses scripts/check_journals.py; it does not modify or checkpoint the live journals.

Recovery verification on October 7: all three journals (live-smoke, observatory and research) returned `ok` from SQLite `quick_check`. The public browser test passed owner sign-in, protected-resource access checks, fresh Delta alert baselines, an advancing capture revision, empty capture queue, checked UTC clock, Telegram worker polling and no fatal journal status. The source archive was verified at backups/observatory-20261007T055030Z; this verification note was added afterward.
