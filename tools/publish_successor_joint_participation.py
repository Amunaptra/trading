"""Cold data/diagnostic packet; financial/native invariants remain unchanged."""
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
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=native:raise ValueError('native_drift')
    result='successor_joint_participation_20261012_v1.json';proof='successor_joint_participation_local_proof_20261012_v1.json'
    p=json.loads((STAGE/proof).read_bytes())
    if sha(STAGE/result)!='cbe77c71645337b08822ce2aa9551560f9d9c686bed6646f99678036037330c2':raise ValueError('result_pin')
    if not p['all_rows_exact'] or p['all_original_controls']!=2286 or p['statistical_float_deltas'] or p['tests']!=4:
        raise ValueError('complete_replay')
    if p['input_hashes']['result']!=sha(STAGE/result):raise ValueError('proof_identity')
    names=[result,proof,'successor_context_gaps_20261012_v1.json',
        'successor_current_loss_delta_20261012T1834_v1.json','successor_current_cash_refresh_20261012T1834_v1.json',
        'successor_joint_participation_contract_20261012.md','successor_joint_participation_review_20261012.md',
        *['tools/'+n for n in ('analyze_successor_joint_participation.py','capture_successor_joint_participation.py',
          'test_successor_joint_participation.py','verify_successor_joint_participation.py',
          'audit_successor_context_gaps.py','run_successor_context_gap_child.py','run_successor_joint_participation_child.py',
          'publish_successor_joint_participation.py')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/joint_participation_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,economic_cure='OPEN',runtime_authority='NONE'),
        sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names[:7]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        path=Path('/tmp/successor_full_docs')/dest;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,path)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
