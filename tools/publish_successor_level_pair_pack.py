"""Preserve cold diagnostics; merge ops documents with backup, never runtime."""
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, '.')
import tools
tools.__path__ = ['/tmp/successor_impulse_origin_20261010/tools', *tools.__path__]
from tools.publish_successor_context_followup_pack import sha, immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')
EXPECTED = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'

def main():
    native = ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    if sha(native) != EXPECTED:
        raise ValueError('native_drift')
    names = ('tools/diagnose_successor_level_entry_pair.py',
        'tools/test_successor_level_entry_pair.py',
        'tools/analyze_successor_selection_paths.py',
        'tools/analyze_successor_native_geometry_paths.py',
        'tools/test_successor_native_geometry_paths.py',
        'successor_level_entry_pair_contract_20261011.md',
        'successor_level_entry_pair_review_20261011.md',
        'successor_level_entry_pair_20261011_v2.json')
    hashes = {name: sha(STAGE/name) for name in names}
    result = json.loads((STAGE/names[-1]).read_text())
    if hashes[names[-1]] != '900badc53e761925c4f77a398f33719d2d8e5d83080c2f4e5440c587db689496':
        raise ValueError('result_drift')
    if result['implementation_sha256'] != hashes[names[0]] or result['contract_sha256'] != hashes[names[5]]:
        raise ValueError('provenance_mismatch')
    pack = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/level_entry_pair_pack_v1'
    for name in names:
        immutable_copy(STAGE/name, pack/name)
    manifest = dict(files=hashes, native_sha256=EXPECTED, runtime_authority='NONE',
        economic_cure='OPEN', input_pins={key: result[key] for key in
            ('inventory_sha256','cache_sha256','baseline_sha256')})
    payload = (json.dumps(manifest, sort_keys=True, indent=2)+'\n').encode()
    target = pack/'manifest.json'
    if target.exists():
        if target.read_bytes() != payload:
            raise ValueError('manifest_collision')
    else:
        with target.open('xb') as output:
            output.write(payload)
    for name in names:
        if sha(pack/name) != hashes[name]:
            raise ValueError('packet_mismatch')
    for name in names[5:]:
        immutable_copy(pack/name, ROOT/'research_lab/reports'/name)
    if sha(native) != EXPECTED:
        raise ValueError('native_changed')
    for source,destination in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                              ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target = Path('/tmp/successor_full_docs')/destination
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE/source,target)
    sys.argv = ['publish_ops','--ops-only']
    publish_docs()
    print('verified_cold_packet='+str(pack))

if __name__ == '__main__':
    main()
