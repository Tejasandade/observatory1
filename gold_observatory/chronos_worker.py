"""Fixed Chronos-2 body-change inference, in a separate optional runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path

os.environ['USE_TF']='0';os.environ['HF_HUB_OFFLINE']='1'
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'


def from_quantiles(values,levels,tick=.01):
    import numpy as np
    q=np.asarray(values,dtype=float)
    if q.shape!=(len(levels),) or not np.isfinite(q).all():raise ValueError('Invalid body quantiles')
    # Fixed monotone rearrangement; raw crossing frequency is reported separately.
    q=np.sort(q);low=float(np.interp(-tick,q,levels,left=0.,right=1.))
    high=float(np.interp(tick,q,levels,left=0.,right=1.))
    p=np.maximum([low,high-low,1-high],1e-6);return p/p.sum()


def run(directory):
    import numpy as np
    import torch
    from chronos import Chronos2Pipeline
    from .kronos_study import free_memory_mb
    directory=Path(directory);plan=json.loads((directory/'plan.json').read_text())
    from importlib.metadata import version
    for package,expected in plan['foundation_runtime']['packages'].items():
        if version(package)!=expected:raise ValueError('Registered foundation runtime changed: '+package)
    import chronos
    package_root=Path(chronos.__file__).parent
    for name,expected in plan['foundation_runtime']['chronos_source_sha256'].items():
        if hashlib.sha256((package_root/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Foundation package source changed: '+name)
    for name,expected in plan['code_fingerprints'].items():
        if hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Registered experiment source changed')
    report=json.loads((directory/'report.json').read_text())
    if hashlib.sha256((directory/'foundation-inputs.npz').read_bytes()).hexdigest()!=report['foundation_inputs_sha256']:
        raise ValueError('Foundation input changed')
    model_root=Path('data/model-cache/chronos2-small')
    for name,expected in plan['foundation_model']['hashes'].items():
        if hashlib.sha256((model_root/name).read_bytes()).hexdigest()!=expected:raise ValueError('Checkpoint changed')
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    pipeline=Chronos2Pipeline.from_pretrained(str(model_root),device_map='cpu',dtype=torch.float32,
        local_files_only=True,use_safetensors=True)
    with np.load(directory/'foundation-inputs.npz',allow_pickle=False) as f:
        origins=f['origins'];target=f['target'];cov=f['covariates']
    result={};diagnostic={}
    names=['delta_prefix_body','delta_prefix_range','spot_prefix_body','spot_taker_imbalance','lagged_ratio','spot_log_quote_volume']
    for mode,count in [('price',2),('cross',6)]:
        path=directory/f'foundation-{mode}.jsonl';records=[]
        if path.exists():records=[json.loads(line) for line in path.read_text().splitlines()]
        if [r['origin_us'] for r in records]!=origins[:len(records)].tolist():raise ValueError('Resumed origins changed')
        for start in range(len(records),len(origins),8):
            available=free_memory_mb()
            if available is not None and available<256:raise MemoryError('Foundation inference paused safely; records retained')
            stop=min(len(origins),start+8)
            inputs=[{'target':target[i],'past_covariates':{names[j]:cov[i,j] for j in range(count)}} for i in range(start,stop)]
            with torch.inference_mode():
                values=pipeline.predict(inputs,prediction_length=1,batch_size=64,context_length=64,cross_learning=False)
            for i,pred in zip(range(start,stop),values):
                q=pred[0,:,0].cpu().numpy().astype(float);p=from_quantiles(q,pipeline.quantiles)
                r={'origin_us':int(origins[i]),'probabilities':p.tolist(),'raw_quantiles':q.tolist(),
                    'crossed':bool((np.diff(q)<0).any())}
                with path.open('a',encoding='utf-8') as f:f.write(json.dumps(r)+'\n')
                records.append(r)
            if stop%160==0 or stop==len(origins):print(json.dumps({'stage':'chronos_body','mode':mode,'completed':stop,'total':len(origins)}),flush=True)
        result[mode]=np.asarray([r['probabilities'] for r in records])
        diagnostic[mode]={'quantile_crossing_fraction':sum(r['crossed'] for r in records)/len(records),
            'records_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    output=directory/'foundation-output.npz'
    if output.exists():raise ValueError('Foundation output already complete')
    np.savez_compressed(output,origins=origins,**result)
    diagnostic.update(model_id=plan['foundation_model']['revision'],cross_learning=False,current_target_masked=True)
    (directory/'foundation-diagnostics.json').write_text(json.dumps(diagnostic,indent=2))


if __name__=='__main__':
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p;k.SetPriorityClass.argtypes=(ctypes.c_void_p,ctypes.c_ulong)
        if not k.SetPriorityClass(k.GetCurrentProcess(),0x4000):raise OSError('Cannot lower priority')
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--study',required=True)
    run(p.parse_args().study)
