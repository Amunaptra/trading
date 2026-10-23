"""Publish verified cold peer artifacts only; never deploy trading code."""
import hashlib,json,shutil
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    manifest=json.loads((STAGE/'peer_publication_inputs.json').read_bytes())
    resolved={}
    for relative,expected in manifest.items():
        name=Path(relative).name
        source=STAGE/('tools' if relative.startswith('tools/') else '')/name
        if not source.exists():source=ROOT/relative
        if sha(source)!=expected:raise ValueError('input_hash:'+relative)
        resolved[relative]=source
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    expected_native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=expected_native:raise ValueError('native_source_drift')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/peer_component_pack_v1'
    for relative,source in resolved.items():
        targets=[pack/relative]
        if relative.startswith('research_lab/reports/successor_peer_'):targets.append(ROOT/relative)
        for target in targets:
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                if sha(target)!=manifest[relative]:raise ValueError('immutable_target_conflict:'+str(target))
            else:
                with target.open('xb') as out,source.open('rb') as inp:shutil.copyfileobj(inp,out)
            if sha(target)!=manifest[relative]:raise ValueError('published_hash:'+str(target))
    publication=dict(schema='SuccessorPeerColdPublicationV1',input_hashes=manifest,
                     native_sha256=expected_native,runtime_authority='NONE',economic_cure='OPEN')
    raw=(json.dumps(publication,sort_keys=True,indent=2)+'\n').encode()
    p=pack/'publication.json'
    if p.exists():
        if p.read_bytes()!=raw:raise ValueError('manifest_conflict')
    else:
        with p.open('xb') as out:out.write(raw)
    if sha(native)!=expected_native:raise ValueError('native_changed_during_publish')
    docs=Path('/tmp/successor_full_docs')
    for relative in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        source=STAGE/Path(relative).name
        if sha(source)!=manifest[relative]:raise ValueError('doc_stage_hash')
        target=docs/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    print(json.dumps(dict(pack=str(pack),files=len(manifest),native_unchanged=True)))

if __name__=='__main__':main()
