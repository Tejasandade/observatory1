"""Check a frozen forecast on later candles; optionally download public OHLC.

Run when the laptop is available. This does not start a background monitor,
retrain a candidate, change the live model, or claim live-issued predictions.
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gold_observatory.models import canonical, now_us


def checked_study(path=None):
    root = ROOT/'data/forecast-research'
    if path is None:
        choices = list(root.glob('regime-*/candidate-manifest.json'))
        if not choices: raise ValueError('No frozen regime candidate is available')
        path = max(choices, key=lambda p: json.loads(p.read_text())['frozen_us']).parent
    directory = Path(path).resolve()
    if directory.parent!=root.resolve() or not directory.name.startswith('regime-'):
        raise ValueError('Study must be a registered regime directory inside data/forecast-research')
    plan_path = directory/'plan.json'
    plan = json.loads(plan_path.read_text()); manifest = json.loads((directory/'candidate-manifest.json').read_text())
    if manifest['file']!='candidate.json.gz' or manifest['study_id']!=plan['study_id']:
        raise ValueError('Candidate identity mismatch')
    if hashlib.sha256(plan_path.read_bytes()).hexdigest()!=manifest['plan_sha256']:
        raise ValueError('Candidate plan changed')
    if hashlib.sha256((directory/'candidate.json.gz').read_bytes()).hexdigest()!=manifest['sha256']:
        raise ValueError('Frozen candidate changed')
    if manifest['frozen_us']>=plan['later_window']['start_us']:
        raise ValueError('Candidate was not frozen before its reserved window')
    return directory, plan


def check(directory, plan, *, download=False, clock=now_us, downloader=None, evaluator=None):
    from gold_observatory.minute_features import MINUTE
    from gold_observatory.regime_study import later, utc
    directory = Path(directory); start = plan['later_window']['start_us']; end = plan['later_window']['end_us']
    now = clock(); available_end = min(end, (now-5_000_000)//MINUTE*MINUTE)
    # No forecast can be assessed before a later target could actually close.
    if available_end<start+10*MINUTE:
        return {'status':'awaiting_new_candles','study_id':plan['study_id'],
            'window_start':utc(start),'window_end':utc(end),'earliest_check':utc(start+10*MINUTE),
            'message':'The reserved dates have not produced a completed target yet. No download or training was started.',
            'refitted':False,'published':False}
    cache_dir = directory/'later-candles'
    if download:
        if downloader is None:
            from gold_observatory.candle_download import download_candles
            downloader = download_candles
        asyncio.run(downloader(str(cache_dir), 'delta:PAXGUSD', ['1m'],
            (start-240*MINUTE)//1_000_000, available_end//1_000_000,
            progress=lambda p:print(canonical({'stage':'public_candles',**p}),flush=True)))
    cache = cache_dir/'history-cache.sqlite3'
    if not cache.exists():
        return {'status':'download_required','message':'Run again with --download to fetch public later-period candles.',
            'study_id':plan['study_id'],'refitted':False,'published':False}
    evaluator = evaluator or later
    stamp = datetime.fromtimestamp(now/1e6,timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = ROOT/'artifacts'/('regime-'+plan['study_id']+'-later-'+stamp+'.json')
    report = evaluator(directory, [str(cache)], str(output))
    return {'status':'later_replay_checked','study_id':plan['study_id'],'report':str(output),
        'heads':{k:v.get('primary',{}).get('status',v.get('status')) for k,v in report['heads'].items()},
        'refitted':False,'published':False,'live_reliability_established':False}


def main():
    p = argparse.ArgumentParser(description=__doc__);p.add_argument('--study');p.add_argument('--download',action='store_true')
    args = p.parse_args()
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p
        k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(),0x4000):raise OSError('Could not lower replay priority')
    from threadpoolctl import threadpool_limits
    directory,plan=checked_study(args.study)
    with threadpool_limits(limits=1):result=check(directory,plan,download=args.download)
    print(canonical(result),flush=True)


if __name__=='__main__':main()
