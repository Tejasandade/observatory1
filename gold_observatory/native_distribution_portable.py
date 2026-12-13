"""Hash-checked numeric forest inference, without sklearn or pickle.

This loader has no publication or trading authority. A model's evidence and
future admission are separate from numerical export/inference parity.
"""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

from .native_distribution import DistributionForest,FEATURE_NAMES


def load(directory,frame,forest_sha256,donor_sha256):
    import numpy as np
    if frame not in ('5m','15m'):raise ValueError('Unregistered native forecast interval')
    directory=Path(directory);tree_path=directory/(frame+'-forest.json');donor_path=directory/(frame+'-donors.npz')
    if tree_path.stat().st_size>16*1024**2 or donor_path.stat().st_size>64*1024**2:raise ValueError('Numeric model size budget exceeded')
    raw=tree_path.read_bytes();donors=donor_path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=forest_sha256 or hashlib.sha256(donors).hexdigest()!=donor_sha256:raise ValueError('Numeric forest artifact hash mismatch')
    with zipfile.ZipFile(donor_path) as archive:
        if len(archive.infolist())!=3 or sum(v.file_size for v in archive.infolist())>128*1024**2:
            raise ValueError('Donor expansion budget exceeded')
    spec=json.loads(raw)
    if spec.get('schema')!='native-distribution-forest-v1' or spec.get('execution_eligible') is not False or not 1<=len(spec['trees'])<=64:
        raise ValueError('Invalid native numeric forest schema')
    with np.load(donor_path,allow_pickle=False) as saved:
        paths=saved['paths'];labels=saved['labels'];leaves=saved['leaves']
    if (paths.ndim!=2 or paths.shape[1]!=7 or not 1<=len(paths)<=24000 or labels.shape!=(len(paths),)
        or leaves.shape!=(len(paths),len(spec['trees'])) or not np.isfinite(paths).all()
        or not np.isin(labels,[0,1,2]).all() or leaves.dtype.kind not in 'iu'):
        raise ValueError('Invalid native donor dimensions or values')
    trees=[]
    for j,t in enumerate(spec['trees']):
        n=len(t['left'])
        if not 1<=n<=511 or any(len(t[k])!=n for k in ('right','feature','threshold')):
            raise ValueError('Invalid native tree size')
        def walk(i,ancestors):
            if not isinstance(i,int) or not 0<=i<n or i in ancestors or len(ancestors)>8:raise ValueError('Invalid native tree graph')
            if t['left'][i]==-1:
                if t['right'][i]!=-1:raise ValueError('Asymmetric native leaf')
            else:
                if not isinstance(t['feature'][i],int) or not 0<=t['feature'][i]<len(FEATURE_NAMES):raise ValueError('Invalid native tree feature')
                walk(t['left'][i],ancestors|{i});walk(t['right'][i],ancestors|{i})
        walk(0,set())
        if not np.isfinite(t['threshold']).all() or any(t['left'][int(i)]!=-1 for i in np.unique(leaves[:,j]) if 0<=i<n) or (leaves[:,j]<0).any() or (leaves[:,j]>=n).any():
            raise ValueError('Invalid native donor leaves')
        trees.append({k:np.asarray(v) for k,v in t.items()})
    forest=DistributionForest();forest.paths=paths;forest.labels=labels;forest.members=[]
    for j in range(len(trees)):
        order=np.argsort(leaves[:,j],kind='stable');values=leaves[order,j];cuts=np.r_[0,np.flatnonzero(np.diff(values))+1,len(order)]
        forest.members.append({int(values[a]):order[a:b] for a,b in zip(cuts[:-1],cuts[1:])})
    def apply(x):
        x=np.asarray(x,dtype='float32')
        if x.ndim!=2 or x.shape[1]!=len(FEATURE_NAMES) or not np.isfinite(x).all():raise ValueError('Invalid native model input')
        output=[];row=np.arange(len(x))
        for tree in trees:
            node=np.zeros(len(x),dtype=int)
            for _ in range(9):
                active=tree['left'][node]!=-1
                if not active.any():break
                ids=row[active];at=node[active];left=x[ids,tree['feature'][at]]<=tree['threshold'][at]
                node[active]=np.where(left,tree['left'][at],tree['right'][at])
            if (tree['left'][node]!=-1).any():raise ValueError('Native tree did not terminate')
            output.append(node)
        return np.column_stack(output)
    forest.model=SimpleNamespace(apply=apply)
    return forest
