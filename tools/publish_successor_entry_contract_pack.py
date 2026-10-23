"""Immutable cold publication and backed-up documentation merge; no live code."""
import json
from pathlib import Path
import shutil

from tools.publish_successor_context_followup_pack import sha, immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')


def main():
    native = ROOT / 'research_lab/cpc_successor_v1/entry_window_v2.py'
    expected = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native) != expected:
        raise ValueError('native_drift')
    files = {
        'research_lab/cpc_successor_v1/entry_window_contract_v3.py':
            'f18735cb7f1efcef5615887a12c751265974adbb0489d76819bdc88bfd06aa08',
        'research_lab/cpc_successor_v1/entry_displacement_v3.py':
            '7f12aa9785c26bb1ac25420b58b30dc8f686caf6ad254c436d1bdd237149b4d4',
        'tools/test_successor_entry_window_contract_v3.py':
            '3164ba834474d79046d2751aba448a7a646b4d34b6ee454eb00f799f10345883',
        'successor_classic_source_resolution_20261011.md': None,
        'successor_entry_contract_migration_review_20261011.md': None,
    }
    hashes = {name: sha(STAGE/name) for name in files}
    for name, pinned in files.items():
        if pinned and hashes[name] != pinned:
            raise ValueError('staged_code_drift:' + name)
    pack = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/entry_contract_migration_pack_v1'
    for name in files:
        immutable_copy(STAGE/name, pack/name)
    content = (json.dumps(dict(files=hashes, native_sha256=expected,
        runtime_authority='NONE', policy_replacement=False, economic_cure='OPEN'),
        sort_keys=True, indent=2)+'\n').encode()
    manifest = pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes() != content:
            raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as output:
            output.write(content)
    for name, expected_sha in hashes.items():
        if sha(pack/name) != expected_sha:
            raise ValueError('packet_mismatch:' + name)
    for name in files:
        if name.startswith('successor_'):
            immutable_copy(pack/name, ROOT/'research_lab/reports'/name)
    if sha(native) != expected:
        raise ValueError('native_changed')
    for source_name, target_name in (
        ('CHANGELOG_AFTER_FULL_BACKUP.md', 'CHANGELOG_AFTER_FULL_BACKUP.md'),
        ('CURRENT_PROJECT_HANDOFF.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md'),
    ):
        target = Path('/tmp/successor_full_docs')/target_name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE/source_name, target)
    print('verified_cold_packet=' + str(pack), flush=True)
    publish_docs()


if __name__ == '__main__':
    main()
