"""Read-only registered collector lineage audit. Never reads outcomes or overrides a gate."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def functions(raw):
    tree=ast.parse(raw)
    result={}
    def walk(nodes,prefix=''):
        for node in nodes:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                result[prefix+node.name]=hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()
            elif isinstance(node,ast.ClassDef):walk(node.body,prefix+node.name+'.')
    walk(tree.body)
    return result


def audit(directory,root=ROOT):
    root=Path(root);directory=Path(directory)
    raw=(directory/'hypothesis.json').read_bytes();plan=json.loads(raw)
    registered=json.loads((directory/'registration.json').read_text(encoding='utf-8'))
    if hashlib.sha256(raw).hexdigest()!=registered['hypothesis_sha256']:raise ValueError('Frozen hypothesis changed')
    rows=[]
    for name,expected in plan['source_sha256'].items():
        current=(root/'gold_observatory'/name).read_bytes();actual=hashlib.sha256(current).hexdigest()
        item={'source':name,'registered_sha256':expected,'current_sha256':actual,'exact_match':actual==expected}
        if actual!=expected:
            for path in sorted((root/'backups').glob('*/source.zip'),reverse=True):
                try:
                    with zipfile.ZipFile(path) as z:old=z.read('gold_observatory/'+name)
                except (OSError,KeyError,zipfile.BadZipFile):continue
                if hashlib.sha256(old).hexdigest()!=expected:continue
                a,b=functions(old),functions(current)
                item.update(original_snapshot=str(path.relative_to(root)),
                    changed_functions=sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)),
                    meaning='AST comparison is engineering evidence only; it does not authorize including changed-source observations.')
                break
        rows.append(item)
    return {'schema':'forecast-lineage-audit-v1','hypothesis_sha256':registered['hypothesis_sha256'],
            'sources':rows,'registered_sources_match':all(r['exact_match'] for r in rows),
            'outcomes_read':False,'models_fitted':False,'gate_overridden':False,
            'next_action':'Keep the frozen study blocked on a source mismatch. Freeze an explicit compatible lineage protocol or new input study before training; preserve all original registrations and forward windows.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--hypothesis',type=Path,default=ROOT/'data/forecast-research/published-flow-157f2a37f613632fd4cd');p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();result=audit(args.hypothesis)
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps({'registered_sources_match':result['registered_sources_match'],'changed_sources':[{'source':r['source'],'changed_functions':r.get('changed_functions'),'original_snapshot_found':'original_snapshot' in r} for r in result['sources'] if not r['exact_match']],'outcomes_read':False,'gate_overridden':False}))
