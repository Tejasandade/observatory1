"""Small verified research/code recovery archive; excludes production databases."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    files = set((ROOT / 'gold_observatory').glob('*.py'))
    files.update(ROOT / name for name in (
        'pyproject.toml', 'requirements.lock.txt', 'PROJECT_CONTEXT.md',
        'scripts/study_extended_entries.py', 'scripts/study_strategy_lab.py',
        'scripts/verify_strategy_lab.py', 'scripts/study_strategy_transfer.py',
        'scripts/verify_strategy_transfer.py', 'scripts/report_strategy_lab.py',
        'scripts/archive_strategy_lab.py', 'tests/test_strategy_lab.py',
        'tests/test_strategy_transfer.py', 'docs/STRATEGY_LAB_20261102.md'))
    frozen = ROOT / 'artifacts/extended-entries-20261102'
    files.update(frozen.glob('*.jsonl.gz'))
    files.update(frozen / name for name in ('inputs.json', 'specification.json'))
    for name in ('strategy-lab-20261102', 'strategy-transfer-20261102', 'strategy-transfer-20261102-v2'):
        files.update(p for p in (ROOT / 'artifacts' / name).glob('*') if p.is_file() and p.name not in ('progress.json',))
    path = ROOT / 'backups/strategy-research-20261102.zip'
    manifest = {}
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for source in sorted(files):
            label = source.relative_to(ROOT).as_posix()
            raw = source.read_bytes()
            manifest[label] = {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
            archive.writestr(label, raw, compress_type=zipfile.ZIP_STORED if source.suffix == '.gz' else zipfile.ZIP_DEFLATED)
        archive.writestr('RESEARCH-MANIFEST.json', json.dumps(manifest, indent=2))
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None: raise ValueError('Research archive CRC failure')
        for name, expected in manifest.items():
            raw = archive.read(name)
            if len(raw) != expected['bytes'] or hashlib.sha256(raw).hexdigest() != expected['sha256']:
                raise ValueError('Research archive content mismatch')
    proof = {'archive': str(path), 'files': len(manifest), 'bytes': path.stat().st_size,
             'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'all_contents_verified': True,
             'scope': 'Research inputs, results and source recovery only. No market/account database, credentials or full Candlex recovery.'}
    with path.with_suffix('.verified.json').open('x', encoding='utf-8') as f: json.dump(proof, f, indent=2)
    print(json.dumps(proof))


if __name__ == '__main__': main()
