"""Publish semantic local replay proof separately from immutable original pack."""
import json
from pathlib import Path
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    names=['successor_minute_timing_summary_local_20261012_v1.json',
        'successor_minute_timing_verified_local_20261012_v1.json',
        'successor_minute_timing_local_replay_20261012_v1.md']
    original=STAGE/'successor_minute_timing_summary_20261012_v1.json'
    if sha(original)!='a79cd2aada6cec4b6cf84080eaed8773ff60844b09f671e8952b19e7f4c1e1d1':raise ValueError('original_pin')
    if json.loads(original.read_bytes())!=json.loads((STAGE/names[0]).read_bytes()):raise ValueError('summary_not_equal')
    if json.loads((STAGE/'successor_minute_timing_verified_20261012_v1.json').read_bytes())!=json.loads((STAGE/names[1]).read_bytes()):raise ValueError('verifier_not_equal')
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    if sha(native)!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':raise ValueError('native_drift')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/minute_timing_local_replay_v1'
    for name in names:
        immutable_copy(STAGE/name,pack/name)
        immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    proof=dict(files={n:sha(pack/n) for n in names},summary_all_fields_equal=True,
        verifier_all_fields_equal=True,raw_archive_path_replay=False,runtime_authority='NONE',economic_cure='OPEN')
    payload=(json.dumps(proof,sort_keys=True,indent=2)+'\n').encode();target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    print(str(pack))


if __name__=='__main__':main()
