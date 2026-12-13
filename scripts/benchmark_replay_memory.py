import ctypes
from ctypes import wintypes
import gzip
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gold_observatory.replay import simulate_replay
from gold_observatory.models import digest

class Counters(ctypes.Structure):
    _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
        'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
        'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]

def memory():
    value = Counters()
    value.cb = ctypes.sizeof(value)
    api = ctypes.WinDLL('psapi')
    api.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    api.GetProcessMemoryInfo.restype = wintypes.BOOL
    kernel = ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    if not api.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(value), value.cb):
        raise ctypes.WinError()
    return {n: getattr(value, n) for n in ('PeakWorkingSetSize', 'WorkingSetSize', 'PeakPagefileUsage')}

data = json.load(gzip.open('artifacts/entry-study-20261101/frozen-inputs.json.gz', 'rt'))
bars = data['datasets']['delta:PAXGUSD']['5m']
s = data['scenarios']['delta:PAXGUSD']
settings = SimpleNamespace(instrument='delta:PAXGUSD', timeframe='5m', before=bars[-1]['end_us'],
    limit=600, minimum_rr=1.5, thesis=None, costs=s['costs'], spread=s['spread'],
    slippage=s['slippage'], tick_size=s['tick'])
started = time.monotonic()
result = simulate_replay(bars, settings, retain_details=sys.argv[1] == 'detailed')
proof = {'mode': sys.argv[1], 'bars': len(bars), 'elapsed_s': time.monotonic() - started,
    'memory_bytes': memory(), 'trade_checksum': digest(result['trades']),
    'skip_checksum': digest(result['skipped']), 'resolved': result['summary']['resolved']}
path = Path('artifacts/extended-entries-20261102') / ('memory-' + sys.argv[1] + '.json')
path.write_text(json.dumps(proof, indent=2), encoding='utf-8')
print(json.dumps(proof))
