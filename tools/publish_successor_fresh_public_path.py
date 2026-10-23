"""Cold public-path envelope packet; no live financial behavior change."""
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
    result='successor_fresh_public_path_20261012_v3.json';local='successor_fresh_public_path_local_proof_20261012_v1.json'
    if sha(STAGE/result)!='7c65ce4e02a304c6079ed952a4574487f48225acb83cd726a3042e174df1fed6':raise ValueError('result_pin')
    r=json.loads((STAGE/result).read_bytes());p=json.loads((STAGE/local).read_bytes())
    if len(r['rows'])!=6 or any(x['state']!='MEASURED' for x in r['rows']) or p['full_saved_bar_replay']!='PASS' or p['result_sha256']!=sha(STAGE/result):raise ValueError('scope')
    names=[result,local,'successor_fresh_public_path_20261012_v1.json','successor_fresh_public_path_20261012_v2.json',
        'successor_fresh_public_path_review_20261012.md','tools/read_successor_certified_spans.py',
        'tools/analyze_successor_fresh_public_path.py','tools/test_successor_fresh_public_path.py',
        'tools/run_successor_fresh_public_path_stage.py','tools/verify_successor_fresh_public_path.py',
        'tools/publish_successor_fresh_public_path.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/fresh_public_path_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=pin,runtime_authority='NONE',economic_cure='OPEN',
        source_reference='fresh_context_pack_v1/successor_fresh_six_contexts_20261012_v1.json',source_sha256=r['source_sha256']),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n,h in hashes.items():
        if sha(pack/n)!=h:raise ValueError('packet_verify')
    for n in (result,'successor_fresh_public_path_review_20261012.md',local):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
