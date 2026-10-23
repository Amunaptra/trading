"""Seal original-control OI analysis, no model/source/financial promotion."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py';pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=pin:raise ValueError('native_drift')
    result='successor_positioning_controls_20261012_v1.json';proof='successor_positioning_controls_local_proof_20261012_v1.json'
    if sha(STAGE/result)!='44a610191795959e2ae37485be60f54b7562e1bc1a0f03fb3937ad636a5891ad':raise ValueError('result_pin')
    r=json.loads((STAGE/result).read_bytes());p=json.loads((STAGE/proof).read_bytes())
    if r['denominator']!=2286 or p['all_controls']!=2286 or p['result_sha256']!=sha(STAGE/result):raise ValueError('scope')
    if not p['all_saved_oi_measurements_equal'] or not p['all_groups_equal'] or not p['correlations_equal_within_absolute_1e_12_relative_1e_12']:
        raise ValueError('local_replay')
    if r['actual_oi_reader_sha256']!=sha(STAGE/'tools/audit_successor_positioning_availability.py'):raise ValueError('reader_provenance')
    names=[result,proof,'successor_positioning_controls_contract_20261012.md','successor_positioning_controls_review_20261012.md',
        'tools/analyze_successor_positioning_controls.py','tools/test_successor_positioning_controls.py',
        'tools/run_successor_positioning_controls_stage.py','tools/verify_successor_positioning_controls.py',
        'tools/audit_successor_positioning_availability.py','tools/test_successor_positioning_availability.py',
        'tools/publish_successor_positioning_controls.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/positioning_controls_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=pin,runtime_authority='NONE',economic_cure='OPEN',
        price_source_sha256=r['source_sha256'],oi_prefixes=r['proof']['files']),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n,h in hashes.items():
        if sha(pack/n)!=h:raise ValueError('packet_verify')
    for n in (result,proof,'successor_positioning_controls_contract_20261012.md','successor_positioning_controls_review_20261012.md'):
        immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
