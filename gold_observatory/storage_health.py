"""Cheap storage telemetry and lossless raw-provider payload encoding."""
import gzip
import shutil
import time
from pathlib import Path


def pack_raw(text):
    encoded = text.encode('utf-8')
    if len(encoded) < 256:
        return text
    compressed = gzip.compress(encoded, compresslevel=3, mtime=0)
    return compressed if len(compressed) + 64 < len(encoded) else text


def unpack_raw(body):
    if isinstance(body, bytes):
        # Unknown/corrupt encodings must fail explicitly, never silently alter
        # audit evidence. Legacy SQLite text remains readable unchanged.
        return gzip.decompress(body).decode('utf-8')
    if not isinstance(body, str):
        raise ValueError('Unsupported raw message storage encoding')
    return body


class StorageHealth:
    def __init__(self, database):
        self.database = database
        self.samples = []
        self.cached = None
        self.checked = 0

    def snapshot(self):
        now = time.monotonic()
        if self.cached is not None and now - self.checked < 60:
            return self.cached
        if self.database == ':memory:':
            return {'status': 'memory', 'journal_bytes': 0, 'free_bytes': None}
        path = Path(self.database).resolve()
        try:
            disk = shutil.disk_usage(path.parent)
            sizes = {suffix or 'database': Path(str(path) + suffix).stat().st_size
                     if Path(str(path) + suffix).is_file() else 0
                     for suffix in ('', '-wal', '-shm')}
            size = sum(sizes.values())
            # The database file is monotonic during normal capture; WAL resets
            # must not masquerade as a negative data-growth measurement.
            self.samples.append((now, sizes['database']))
            self.samples = [s for s in self.samples if now - s[0] <= 3600]
            elapsed = now - self.samples[0][0]
            growth = max(0, sizes['database'] - self.samples[0][1])
            rate = growth / elapsed if elapsed >= 600 else None
            warning = max(2 * 1024**3, disk.total // 10)
            remaining_days=disk.free/(rate*86400) if rate and rate>0 else None
            self.cached = {
                'estimated_days_remaining':remaining_days,
                'status': 'critical' if disk.free < 512 * 1024**2 else
                          'warning' if disk.free < warning else 'ok',
                'journal_bytes': size, 'database_bytes': sizes['database'],
                'wal_bytes': sizes['-wal'], 'free_bytes': disk.free,
                'drive_total_bytes': disk.total, 'warning_free_bytes': warning,
                'growth_bytes_per_hour': rate * 3600 if rate is not None else None,
                'growth_window_seconds': round(elapsed),
                'raw_encoding': 'lossless gzip and verified cold blocks; legacy text supported',
                'retention': 'All market history retained',
            }
        except OSError:
            self.cached = {'status': 'unavailable', 'journal_bytes': None, 'free_bytes': None}
        self.checked = now
        return self.cached
