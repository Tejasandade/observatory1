"""Pinned, CPU-only Kronos research adapter. Never imported by the live app.

Use individual sampled paths, not the upstream predictor's averaged candle,
to estimate colour frequencies. These frequencies still require calibration.
"""
import hashlib
import json
import sys
from pathlib import Path


def verified_source(root):
    root = Path(root).resolve()
    manifest = json.loads((root/'source-manifest.json').read_text())
    for name, expected in manifest['hashes'].items():
        path = (root/name).resolve()
        if root not in path.parents or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('Kronos source/checkpoint hash mismatch: '+name)
    return root, manifest


def raw_inputs(rows, frame_us=60_000_000, horizon=6):
    """Only supplied closed observations; unavailable turnover is explicitly zero."""
    import numpy as np
    from datetime import datetime, timezone
    if len(rows)<16:
        raise ValueError('Insufficient context')
    starts = rows['start_us']
    if not (np.diff(starts)==frame_us).all() or not ((rows['end_us']-starts)==frame_us).all():
        raise ValueError('Kronos context is not a continuous closed-candle grid')
    x = np.column_stack([rows[k] for k in ('open','high','low','close','volume')]+[np.zeros(len(rows))]).astype('float32')
    if not np.isfinite(x).all() or (x[:,:4]<=0).any() or (x[:,4]<0).any():
        raise ValueError('Invalid price or volume input')
    if ((x[:,2]>np.minimum(x[:,0],x[:,3])) | (x[:,1]<np.maximum(x[:,0],x[:,3]))).any():
        raise ValueError('Invalid observed OHLC')
    def stamps(us):
        return [[d.minute,d.hour,d.weekday(),d.day,d.month] for d in
            (datetime.fromtimestamp(int(u)/1e6, timezone.utc) for u in us)]
    cutoff = int(rows['end_us'][-1])
    future = cutoff+np.arange(horizon)*frame_us
    return x, np.asarray(stamps(starts), dtype='float32'), np.asarray(stamps(future),dtype='float32')


def summarize(paths, tick=.01, *, horizon=6):
    import numpy as np
    paths = np.asarray(paths)
    if horizon not in (2,6) or paths.ndim!=3 or paths.shape[1:]!=(horizon,6) or len(paths)<2 or not np.isfinite(paths).all():
        raise ValueError('Invalid sampled path tensor')
    # Step 0 finishes the CURRENT five-minute candle. Steps 1..5 form the next.
    # Native 5m inputs instead predict two five-minute candles; step 1 is next.
    opens = paths[:,1,0]; closes = paths[:,-1,3]
    labels = np.where(closes-opens>tick, 2, np.where(closes-opens < -tick, 0, 1))
    counts = np.bincount(labels,minlength=3)
    # Jeffreys smoothing is fixed in advance, not confidence fitted on the test.
    p = (counts+.5)/(len(paths)+1.5)
    valid = ((paths[:,:,2]<=np.minimum(paths[:,:,0],paths[:,:,3])) &
        (paths[:,:,1]>=np.maximum(paths[:,:,0],paths[:,:,3])) & (paths[:,:,:4]>0).all(axis=2))
    return {'probabilities':p.tolist(), 'counts':counts.tolist(),
        'valid_ohlc_fraction':float(valid.mean()),
        'next_close_quantiles':np.quantile(closes,[.1,.5,.9]).tolist()}


class KronosMini:
    def __init__(self, root='data/model-cache/kronos-mini'):
        import torch
        from safetensors.torch import load_file
        root, self.manifest = verified_source(root)
        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        sys.path.insert(0,str(root/'vendor'))
        from model.kronos import Kronos, KronosTokenizer, auto_regressive_inference
        def load(cls,name):
            directory=root/name
            instance=cls(**json.loads((directory/'config.json').read_text()))
            instance.load_state_dict(load_file(str(directory/'model.safetensors')),strict=True)
            return instance.cpu().eval()
        self.tokenizer=load(KronosTokenizer,'Kronos-Tokenizer-2k')
        self.model=load(Kronos,'Kronos-mini')
        self.infer=auto_regressive_inference
        self.torch=torch

    def predict(self, rows, *, seed=23, samples=32, batch=4, frame_us=60_000_000, horizon=6):
        import numpy as np
        if samples<2 or samples%batch or batch<1:
            raise ValueError('Samples must be divisible by the small inference batch')
        torch=self.torch; torch.manual_seed(seed)
        x, stamps, future = raw_inputs(rows, frame_us, horizon)
        mean=x.mean(axis=0); std=x.std(axis=0)+1e-5
        normalized=np.clip((x-mean)/std,-5,5)
        collected=[]
        with torch.inference_mode():
            for _ in range(samples//batch):
                # Independent batch entries retain paths: sample_count=1 avoids
                # the upstream function averaging away the colour distribution.
                values=self.infer(self.tokenizer,self.model,
                    torch.from_numpy(np.repeat(normalized[None],batch,axis=0)),
                    torch.from_numpy(np.repeat(stamps[None],batch,axis=0)),
                    torch.from_numpy(np.repeat(future[None],batch,axis=0)),
                    max_context=len(rows)+horizon,pred_len=horizon,clip=5,T=1.,top_k=0,top_p=1.,sample_count=1,verbose=False)
                collected.append(values[:,-horizon:,:]*std+mean)
        return summarize(np.concatenate(collected),horizon=horizon)
