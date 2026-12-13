"""Checksummed public Binance PAXG spot history, isolated from Delta data."""
import argparse
import csv
import hashlib
import io
import json
import math
import time
import zipfile
from pathlib import Path

MINUTE=60_000_000
BASE='https://data.binance.vision/data/spot'
FIELDS=['start_us','end_us','open','high','low','close','volume','quote_volume',
    'trades','taker_buy_base','taker_buy_quote']


def parse(content):
    """Do not fill missing minutes or relabel this venue's flow as Delta flow."""
    import numpy as np
    rows=[]
    for index,line in enumerate(csv.reader(io.StringIO(content.decode('utf-8-sig')))):
        if not line:continue
        if index==0 and line[0]=='open_time':continue
        if len(line)!=12:raise ValueError('Unexpected Binance kline schema')
        start=int(line[0]);end=int(line[6]);factor=1 if start>=10**14 else 1000
        start*=factor;end*=factor
        if start%MINUTE or end not in (start+MINUTE-1,start+MINUTE-1000):
            raise ValueError('Unexpected spot candle timestamp unit or interval')
        op,hi,lo,cl,vol=map(float,line[1:6]);quote=float(line[7]);trades=int(line[8])
        buy=float(line[9]);buy_quote=float(line[10])
        if not all(math.isfinite(x) for x in (op,hi,lo,cl,vol,quote,buy,buy_quote)):
            raise ValueError('Nonfinite spot input')
        if min(op,hi,lo,cl)<=0 or lo>min(op,cl) or hi<max(op,cl) or min(vol,quote,buy,buy_quote,trades)<0:
            raise ValueError('Invalid spot price/volume')
        if buy>vol+1e-7 or buy_quote>quote+1e-5:raise ValueError('Taker volume exceeds total')
        rows.append((start,start+MINUTE,op,hi,lo,cl,vol,quote,trades,buy,buy_quote))
    dtype=[(k,'int64' if k in ('start_us','end_us','trades') else 'float64') for k in FIELDS]
    result=np.asarray(rows,dtype=dtype)
    if len(result) and not (np.diff(result['start_us'])>0).all():raise ValueError('Duplicate/unsorted spot rows')
    return result


def objects():
    return ([f'monthly/klines/PAXGUSDT/1m/PAXGUSDT-1m-2026-{m:02d}.zip' for m in range(2,10)]+
        [f'daily/klines/PAXGUSDT/1m/PAXGUSDT-1m-2026-10-{d:02d}.zip' for d in range(1,21)])


def download(root='data/forecast-spot-paxg-20261021', *, requested_objects=None, reuse_archive_root=None):
    import httpx
    import numpy as np
    root=Path(root);root.mkdir(parents=True,exist_ok=True);archive=root/'archives';archive.mkdir(exist_ok=True)
    audit=[];arrays=[]
    with httpx.Client(timeout=45,follow_redirects=True) as client:
        for name in (objects() if requested_objects is None else requested_objects):
            path=archive/Path(name).name;check=path.with_suffix('.zip.CHECKSUM');url=BASE+'/'+name
            if not path.exists() and reuse_archive_root is not None:
                existing=Path(reuse_archive_root)/path.name
                if existing.exists() and existing.with_suffix('.zip.CHECKSUM').exists():
                    path=existing;check=existing.with_suffix('.zip.CHECKSUM')
            if path.exists() and check.exists():raw=path.read_bytes();expected=check.read_text().split()[0]
            else:
                c=client.get(url+'.CHECKSUM');c.raise_for_status();expected=c.text.split()[0]
                r=client.get(url);r.raise_for_status();raw=r.content
                if len(raw)>20*1024*1024:raise ValueError('Unexpected archive size')
                if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Spot archive checksum mismatch')
                with path.open('xb') as f:f.write(raw)
                with check.open('x',encoding='utf-8') as f:f.write(c.text)
                time.sleep(.1)
            if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Cached archive checksum mismatch')
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                files=z.namelist()
                if files!=[path.stem+'.csv']:raise ValueError('Unexpected archive members')
                if z.getinfo(files[0]).file_size>40*1024*1024:raise ValueError('Archive exceeds read limit')
                rows=parse(z.read(files[0]))
            audit.append({'url':url,'file':path.name,'sha256':expected,'rows':len(rows)})
            arrays.append(rows)
            print(json.dumps({'stage':'spot_archive','file':path.name,'rows':len(rows)}),flush=True)
    rows=np.concatenate(arrays)
    if not (np.diff(rows['start_us'])>0).all():raise ValueError('Overlapping spot archives')
    target=root/'minutes.npz'
    if target.exists():
        with np.load(target,allow_pickle=False) as saved:
            if not np.array_equal(saved['rows'],rows):raise ValueError('Existing spot dataset changed')
    else:np.savez_compressed(target,rows=rows)
    manifest={'schema':'candlex-binance-spot-v1','instrument':'Binance spot PAXGUSDT',
        'flow_units':'PAXG taker-buy base volume and USDT taker-buy quote volume; not Delta volume',
        'availability':'Final exchange archives; historical receipt time not known',
        'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'rows':len(rows),
        'first_start_us':int(rows['start_us'][0]),'last_end_us':int(rows['end_us'][-1]),'archives':audit}
    p=root/'manifest.json'
    if p.exists() and json.loads(p.read_text())!=manifest:raise ValueError('Spot provenance changed')
    if not p.exists():p.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='data/forecast-spot-paxg-20261021')
    print(json.dumps(download(p.parse_args().root)))
