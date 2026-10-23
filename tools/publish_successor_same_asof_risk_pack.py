"""Publish fixed-owner economics to cold storage, not live decision inputs."""
import json
from pathlib import Path
import shutil

from tools.attribute_successor_same_asof_204 import PINS
from tools.publish_successor_context_followup_pack import sha, immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')


def main():
    native = ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    original = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    pins = dict(PINS, **{
        'tools/attribute_successor_same_asof_204.py':
            'ec6c89d880ac2f570dd535734e713232a0002a4fa781305366bace75aec82fd8',
        'tools/test_successor_same_asof_204.py':
            '7470c893671bc726f8604bf0c297e3423aa7d2e44957c7f00a1bd5360046fb18',
        'successor_same_asof_risk_204_20261011_v2.json':
            'c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654',
        'successor_same_asof_risk_204_review_20261011.md': None,
        'tools/attribute_successor_risk_weights.py': None,
        'tools/test_successor_risk_weights.py': None,
    })
    if sha(native) != original:
        raise ValueError('native_drift')
    hashes = {name: sha(STAGE/name) for name in pins}
    for name, pin in pins.items():
        if pin and hashes[name] != pin:
            raise ValueError('staged_evidence_drift:' + name)
    pack = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/same_asof_risk_204_pack_v1'
    for name in pins:
        immutable_copy(STAGE/name, pack/name)
    payload = (json.dumps(dict(files=hashes, native_sha256=original,
        runtime_authority='NONE', economic_cure='OPEN', population='FIXED_204'),
        sort_keys=True, indent=2)+'\n').encode()
    manifest = pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes() != payload:
            raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as output:
            output.write(payload)
    for name, pin in hashes.items():
        if sha(pack/name) != pin:
            raise ValueError('packet_mismatch:' + name)
    for name in ('successor_same_asof_risk_204_20261011_v2.json',
                 'successor_same_asof_risk_204_review_20261011.md'):
        immutable_copy(pack/name, ROOT/'research_lab/reports'/name)
    if sha(native) != original:
        raise ValueError('native_changed')
    for source, destination in (
        ('CURRENT_PROJECT_HANDOFF.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md', 'CHANGELOG_AFTER_FULL_BACKUP.md'),
    ):
        target = Path('/tmp/successor_full_docs')/destination
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE/source, target)
    print('verified_cold_packet=' + str(pack), flush=True)
    publish_docs()


if __name__ == '__main__':
    main()
