"""Cold-only publication of a failed, predeclared source-value hypothesis."""
import json
from pathlib import Path
import shutil
from tools.publish_successor_context_followup_pack import sha, immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')


def main():
    native = ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    expected = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    files = (
        'tools/diagnose_successor_conditional_flow_value.py',
        'tools/test_successor_conditional_flow_value.py',
        'tools/analyze_successor_flow_tail_join.py', 'tools/test_successor_flow_tail_join.py',
        'successor_historical_aggressor_flow_20261011_v1.json',
        'successor_uncapped_tail_20261011_v1.json',
        'successor_conditional_flow_value_contract_20261011.md',
        'successor_conditional_flow_value_review_20261011.md',
        'successor_conditional_flow_value_20261011_v2.json',
    )
    pins = {
        files[0]: 'a35209674eabb59bcf55e8bbcc0d0080940ddad711dd18746b2ba48c4f134479',
        files[4]: '3e269fc086d381b531876ec231ad27379630f88dec2110704de112dc8e5c1eba',
        files[5]: '3f55a0f37cb438040d6ddb57cf9dc90798499d548bd6ca5f9052a2f08990b879',
        files[8]: 'ed24a8988411dd9ff91c4adadb76c7b095548da80653bc8f97cf2146ae4d8a03',
    }
    if sha(native) != expected:
        raise ValueError('native_drift')
    hashes = {name: sha(STAGE/name) for name in files}
    if any(hashes[name] != pin for name,pin in pins.items()):
        raise ValueError('pinned_evidence_drift')
    pack = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/conditional_flow_value_pack_v1'
    for name in files:
        immutable_copy(STAGE/name, pack/name)
    content = (json.dumps(dict(files=hashes, native_sha256=expected,
        runtime_authority='NONE', model_promoted=False, economic_cure='OPEN'),
        sort_keys=True, indent=2)+'\n').encode()
    manifest = pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes() != content:
            raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as output:
            output.write(content)
    for name,pin in hashes.items():
        if sha(pack/name) != pin:
            raise ValueError('packet_mismatch:' + name)
    for name in files[6:]:
        immutable_copy(pack/name, ROOT/'research_lab/reports'/name)
    if sha(native) != expected:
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
