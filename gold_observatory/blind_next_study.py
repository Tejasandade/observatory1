"""A locked historical confirmation period whose Delta outcomes were not cached.

Same model family and cutoffs as the cross-market development study. Register
before downloading the held-out Delta targets. Historical confirmation only.
"""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import os

from .models import canonical,now_us
from . import crossmarket_study as study

SETTINGS={**study.CONFIG,'version':'blind-crossmarket-next-v1',
    'test_start':'2026-01-01T00:00:00Z','test_end':'2026-02-19T00:00:00Z',
    'foundation':{**study.CONFIG['foundation'],'calibration_start':'2025-12-25T00:00:00Z',
        'test_start':'2026-01-01T00:00:00Z'},
    'prior_exposure':'Known project Delta caches begin 19 February 2026; these held-out Delta targets were not downloaded before this precommit',
    'qualification':'Independent historical confirmation only, not a live-issued certificate'}
FILES=['blind_next_study.py','crossmarket_features.py','crossmarket_study.py','chronos_worker.py',
    'spot_history.py','candle_download.py','historical_direction.py','advanced_minute_features.py',
    'advanced_minute_study.py','forecast_study.py']


def precommit():
    config={**SETTINGS,'foundation_model_revision':'ddec01313e50b6bc58ebaa92ede81bc24a3d9f9a',
        'checkpoint_published_before_calibration':'2025-12-03T11:57:35Z'}
    plan={'schema':'candlex-blind-historical-precommit-v1','config':config,
        'download_start':'2025-10-25T00:00:00Z','download_end':SETTINGS['test_end'],
        'code_fingerprints':{n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in FILES}}
    identifier=hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory=Path('data/forecast-research')/('blind-next-'+identifier)
    directory.mkdir(parents=True,exist_ok=True);path=directory/'precommit.json'
    if path.exists():
        old=json.loads(path.read_text());old.pop('registered_us')
        if old!=plan:raise ValueError('Historical confirmation precommit changed')
    else:
        # No target data may exist in this experiment before the first lock.
        if (directory/'delta/history-cache.sqlite3').exists():raise ValueError('Confirmation data existed before precommit')
        with path.open('x',encoding='utf-8') as f:f.write(canonical({**plan,'registered_us':now_us()}))
    return directory,identifier,plan


def set_config(directory):
    p=directory/'precommit.json';plan=json.loads(p.read_text())
    for name,expected in plan['code_fingerprints'].items():
        if hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Locked confirmation source changed: '+name)
    study.CONFIG={**SETTINGS,'precommit_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    return plan


def prepare(directory):
    from .candle_download import download_candles
    from .spot_history import download
    from .historical_direction import iso_us
    set_config(directory)
    report=asyncio.run(download_candles(str(directory/'delta'),'delta:PAXGUSD',['1m'],
        iso_us('2025-10-25T00:00:00Z')//1_000_000,iso_us(SETTINGS['test_end'])//1_000_000,
        progress=lambda p:print(canonical({'stage':'blind_delta_download',**p}),flush=True)))
    objects=[f'monthly/klines/PAXGUSDT/1m/PAXGUSDT-1m-{s}.zip' for s in
        ['2025-10','2025-11','2025-12','2026-01','2026-02']]
    spot=download(directory/'spot',requested_objects=objects,
        reuse_archive_root='data/forecast-spot-paxg-20261021/archives')
    return report,spot


def evaluate(directory,identifier):
    import numpy as np
    from threadpoolctl import threadpool_limits
    from .historical_direction import read_sources
    set_config(directory)
    if (directory/'report.json').exists():raise ValueError('Completed confirmation cannot be overwritten')
    root=directory/'spot';manifest=json.loads((root/'manifest.json').read_text())
    if hashlib.sha256((root/'minutes.npz').read_bytes()).hexdigest()!=manifest['sha256']:raise ValueError('Blind spot data changed')
    with threadpool_limits(limits=1):
        delta,audit=read_sources([directory/'delta/history-cache.sqlite3'])
        with np.load(root/'minutes.npz',allow_pickle=False) as f:spot=f['rows']
        plan={'schema':'candlex-crossmarket-v1','study_id':identifier,'config':study.CONFIG,
            'sources':audit,'spot_source':manifest,
            'code_fingerprints':{n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in FILES},
            'foundation_model':json.loads(Path('data/model-cache/chronos2-small/source-manifest.json').read_text()),
            'foundation_runtime':json.loads(Path('data/model-cache/chronos2-small/runtime.json').read_text()),
            'precommit_sha256':hashlib.sha256((directory/'precommit.json').read_bytes()).hexdigest()}
        path=directory/'plan.json'
        if path.exists() and json.loads(path.read_text())!=plan:raise ValueError('Blind final provenance changed')
        if not path.exists():path.write_text(canonical(plan),encoding='utf-8')
        data,foundation=study.data_set(delta,spot);del delta,spot
        print(canonical({'stage':'blind_dataset','origins':len(data['origins']),'features':data['cross'].shape[1]}),flush=True)
        report=study.fit_all(data,directory,identifier)
        with np.load(directory/'all-predictions.npz',allow_pickle=False) as f:allp={k:f[k] for k in f.files}
        idx=np.searchsorted(allp['origins'],foundation['origins']);ok=idx<len(allp['origins'])
        ok &= allp['origins'][np.minimum(idx,len(allp['origins'])-1)]==foundation['origins']
        foundation={k:v[ok] for k,v in foundation.items()};idx=idx[ok]
        foundation.update(truth=allp['targets'][idx],frequency=allp['training_frequency'][idx],
            price_control=allp['price_control'][idx],crossmarket=allp['crossmarket'][idx])
        np.savez_compressed(directory/'foundation-inputs.npz',**foundation)
        report['foundation_inputs_sha256']=hashlib.sha256((directory/'foundation-inputs.npz').read_bytes()).hexdigest()
        report['precommit_sha256']=plan['precommit_sha256']
        with (directory/'report.json').open('x',encoding='utf-8') as f:f.write(canonical(report))
        print(canonical({'stage':'blind_complete','primary':report['primary'],'directory':str(directory)}),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--download',action='store_true')
    parser.add_argument('--register-only',action='store_true');parser.add_argument('--score-foundation',action='store_true')
    args=parser.parse_args()
    # Listing metadata discovered after the precommit proves this period cannot
    # exist. The original locked runner is retained beside the unavailable plan.
    if study.iso_us(SETTINGS['test_end'])<=study.iso_us('2026-02-19T13:19:30Z'):
        print(canonical({'status':'confirmation_period_unavailable',
            'reason':'Delta PAXGUSD launched 19 February 2026, after this entire test period.',
            'source':'https://api.india.delta.exchange/v2/products/PAXGUSD',
            'download_started':False,'trained':False,'published':False}))
        return
    directory,identifier,_=precommit();set_config(directory)
    print(canonical({'stage':'blind_registered','directory':str(directory),'study_id':identifier}),flush=True)
    if args.register_only:return
    if args.score_foundation:
        report=study.foundation_score(directory)
        with (directory/'foundation-report.json').open('x',encoding='utf-8') as f:f.write(canonical(report))
        print(canonical(report));return
    if args.download:prepare(directory)
    evaluate(directory,identifier)


if __name__=='__main__':
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p;k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(),0x4000):raise OSError('Cannot lower research priority')
    main()
