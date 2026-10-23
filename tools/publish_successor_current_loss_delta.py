"""Cold evidence publication; never deploy analyzer into the live execution path."""
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, '.')
import tools
tools.__path__ = ['/tmp/successor_impulse_origin_20261010/tools', *tools.__path__]
from tools.publish_successor_context_followup_pack import sha, immutable_copy
from tools.publish_successor_full_docs import main as publish_docs
from tools.analyze_successor_current_loss_delta import analyze, NATIVE

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')


def main():
    native = ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    if sha(native) != NATIVE: raise ValueError('native_drift')
    result_name = 'successor_current_loss_delta_review_20261011_v1.json'
    snapshot_name = 'successor_current_loss_delta_20261011T2010_v2.json'
    baseline_name = 'successor_same_asof_risk_204_20261011_v2.json'
    result = json.loads((STAGE/result_name).read_bytes())
    computed = analyze(json.loads((STAGE/snapshot_name).read_bytes()),
                       json.loads((STAGE/baseline_name).read_bytes()))
    if any(result[k] != v for k, v in computed.items()): raise ValueError('replay_difference')
    for name, pin in result['input_pins'].items():
        if sha(STAGE/name) != pin: raise ValueError('input_drift')
    if sha(STAGE/'tools/analyze_successor_current_loss_delta.py') != result['implementation_sha256']:
        raise ValueError('implementation_drift')
    report = 'successor_current_loss_delta_review_20261011.md'
    names = (snapshot_name, baseline_name, result_name, report,
             'tools/capture_successor_current_loss_delta.py',
             'tools/analyze_successor_current_loss_delta.py',
             'tools/test_successor_current_loss_delta.py')
    pack = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/current_loss_delta_pack_v1'
    hashes = {n: sha(STAGE/n) for n in names}
    for name in names: immutable_copy(STAGE/name, pack/name)
    payload = (json.dumps(dict(files=hashes, native_sha256=NATIVE, runtime_authority='NONE',
        economic_cure='OPEN'), sort_keys=True, indent=2)+'\n').encode()
    manifest = pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes() != payload: raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as out: out.write(payload)
    for name in names:
        if sha(pack/name) != hashes[name]: raise ValueError('packet_mismatch')
    for name in (snapshot_name, result_name, report):
        immutable_copy(pack/name, ROOT/'research_lab/reports'/name)
    if sha(native) != NATIVE: raise ValueError('native_changed')
    for src, dest in (('CURRENT_PROJECT_HANDOFF.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                      ('CHANGELOG_AFTER_FULL_BACKUP.md', 'CHANGELOG_AFTER_FULL_BACKUP.md')):
        target = Path('/tmp/successor_full_docs')/dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE/src, target)
    sys.argv = ['ops', '--ops-only']
    publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__ == '__main__': main()
