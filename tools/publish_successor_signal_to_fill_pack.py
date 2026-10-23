"""Copy a hash-verified cold packet and merge ops notes; never deploy trading code."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

NAME='successor_signal_to_fill_20261017_v1'
STAGE=Path('/tmp/successor_signal_to_fill_publish_20261017_v1')
ROOT=Path('/mnt/SlotEng/Project/trading')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    base=Path(__file__).resolve().parents[1]
    bundle=base/'data_lake/research/successor_signal_to_fill_bundle_20261017_v1'
    bundle.mkdir()
    files=[
        'docs/arch/cpc_successor_v1/SignalToFillPublicPathDiagnosticV1.md',
        'tools/collect_successor_signal_to_fill_public.py',
        'tools/analyze_successor_signal_to_fill_public.py',
        'tools/test_successor_signal_to_fill_public.py',
        'tools/publish_successor_signal_to_fill_pack.py',
        'research_lab/reports/successor_fresh14_source_findings_20261017.md',
        'research_lab/reports/successor_fresh14_source_review_20261017_v1.json',
        'research_lab/reports/successor_signal_to_fill_review_20261017.md',
        'research_lab/reports/successor_signal_to_fill_public_20261017_v1.json',
        'data_lake/research/successor_signal_to_fill_20261017_local/observations_v1.json',
    ]
    raw=sorted((base/'data_lake/research/successor_signal_to_fill_20261017_local/connector_v1').glob('*.json'))
    if len(raw)!=14:raise ValueError('whole14_required')
    files.extend(str(p.relative_to(base)).replace('\\','/') for p in raw)
    manifest={}
    for name in files:
        source=base/name;dest=bundle/'pack'/name
        if source.stat().st_size>16*1024**2:raise ValueError('artifact_bound')
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
        manifest[name]=dict(sha256=sha(dest),bytes=dest.stat().st_size)
    (bundle/'pack/manifest.json').write_text(json.dumps(dict(files=manifest,runtime_authority='NONE'),indent=2),encoding='utf-8')
    from tools.publish_successor_full_docs import first_section
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        content=(base/name).read_text(encoding='utf-8-sig')
        target=bundle/'ops'/name;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(content.splitlines()[0]+'\n\n'+first_section(content),encoding='utf-8')
    print(bundle)


def publish():
    sys.path.insert(0,str(ROOT))
    from tools import publish_successor_full_docs as ops
    target=ROOT/'data_lake/research'/NAME
    if target.exists():raise ValueError('immutable_pack_exists_audit_before_retry')
    manifest=json.loads((STAGE/'pack/manifest.json').read_bytes())
    if manifest['runtime_authority']!='NONE' or len(manifest['files'])!=24:raise ValueError('manifest_scope')
    for name,facts in manifest['files'].items():
        path=(STAGE/'pack'/name).resolve()
        if not path.is_relative_to(STAGE/'pack') or path.is_symlink():raise ValueError('artifact_path')
        if path.stat().st_size!=facts['bytes'] or sha(path)!=facts['sha256']:raise ValueError('artifact_hash')
    finance=('research_lab/cpc_successor_v1/entry_window_v2.py',
             'execution_layer_v4/config/settings.json','execution_layer_v4/successor_demo_consumer_v2.py')
    before={name:sha(ROOT/name) for name in finance}
    shutil.copytree(STAGE/'pack',target)
    for name,facts in manifest['files'].items():
        if sha(target/name)!=facts['sha256']:raise ValueError('published_hash')
    ops.STAGE=STAGE/'ops';sys.argv=['publish','--ops-only'];ops.main()
    after={name:sha(ROOT/name) for name in finance}
    if after!=before:raise ValueError('concurrent_financial_change')
    print(json.dumps(dict(pack=str(target),verified_files=len(manifest['files']),
                          financial_hashes_unchanged=after)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('prepare','publish'))
    mode=parser.parse_args().mode
    prepare() if mode=='prepare' else publish()
