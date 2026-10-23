"""Publish the frozen follow-up to cold storage; never install runtime code."""
import hashlib
import json
from pathlib import Path
import shutil
from tools.publish_successor_full_docs import main as publish_docs

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def immutable_copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if sha(source) != sha(target):
            raise ValueError('immutable_collision:' + str(target))
        return
    with target.open('xb') as output:
        output.write(source.read_bytes())
    if sha(source) != sha(target):
        raise ValueError('copy_mismatch:' + str(target))

def main():
    native = ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    expected = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native) != expected:
        raise ValueError('native_drift')
    prior = STAGE/'successor_native_selection_actual170_20261011_v1.json'
    prior_sha = 'de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c'
    if sha(prior) != prior_sha:
        raise ValueError('prior_inventory_drift')
    files = {
        'tools/read_successor_verified_prefix_tail.py': STAGE/'tools/read_successor_verified_prefix_tail.py',
        'tools/test_successor_verified_prefix_tail.py': STAGE/'tools/test_successor_verified_prefix_tail.py',
        'successor_context_followup_contract_20261011.md': STAGE/'successor_context_followup_contract_20261011.md',
        'successor_context_followup_review_20261011.md': STAGE/'successor_context_followup_review_20261011.md',
        'successor_context_followup_closures_20261011_v1.json': STAGE/'new_context_followup_20261011T1845/remainder.json',
        'canonical_read_model.json': STAGE/'new_context_followup_20261011T1845/canonical_read_model.json',
        'successor_new_context_followup_sources_20261011_v1.json': STAGE/'successor_new_context_followup_sources_20261011_v1.json',
        'successor_context_followup_20261011_v1.json': STAGE/'successor_context_followup_20261011_v1.json',
    }
    pinned = {
        'canonical_read_model.json': 'd2f0d5096b9cbeed9b6f0b33ba95765f94aeeead60b64945829107008d23d592',
        'successor_new_context_followup_sources_20261011_v1.json': 'f77786973fe190837042cc9b0e2a305e2e7fba919901acdabf8fdde409b453d0',
        'successor_context_followup_20261011_v1.json': '8a40ab0a76ca378ca3d29555c05df6bf25f3243e1079eb2a2ab47862cefb5d3b',
    }
    hashes = {name: sha(source) for name, source in files.items()}
    for name, expected_sha in pinned.items():
        if hashes[name] != expected_sha:
            raise ValueError('evidence_drift:' + name)
    pack = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/context_followup_pack_v1'
    for name, source in files.items():
        immutable_copy(source, pack/name)
    manifest = dict(schema='successor_context_followup_pack_v1', files=hashes,
        native_sha256=expected, prior_inventory_sha256=prior_sha,
        actual_scan_override_sha256=hashes['tools/read_successor_verified_prefix_tail.py'],
        nominal_reader_role='canonical_digest_helper_not_stream_scanner',
        runtime_authority='NONE', economic_cure='OPEN', old_full_chain_proof='REUSED')
    manifest_path = pack/'manifest.json'
    content = (json.dumps(manifest, sort_keys=True, indent=2)+'\n').encode()
    if manifest_path.exists():
        if manifest_path.read_bytes() != content:
            raise ValueError('manifest_collision')
    else:
        with manifest_path.open('xb') as output:
            output.write(content)
    for name, value in hashes.items():
        if sha(pack/name) != value:
            raise ValueError('packet_verify:' + name)
    for name in files:
        if name.startswith('successor_'):
            immutable_copy(pack/name, ROOT/'research_lab/reports'/name)
    if sha(native) != expected:
        raise ValueError('native_changed_during_publication')
    docs_stage = Path('/tmp/successor_full_docs')
    for name, source in (
        ('CHANGELOG_AFTER_FULL_BACKUP.md', STAGE/'CHANGELOG_AFTER_FULL_BACKUP.md'),
        ('docs/ops/CURRENT_PROJECT_HANDOFF.md', STAGE/'CURRENT_PROJECT_HANDOFF.md'),
    ):
        target = docs_stage/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    print('verified_cold_packet=' + str(pack), flush=True)
    publish_docs()

if __name__ == '__main__':
    main()
