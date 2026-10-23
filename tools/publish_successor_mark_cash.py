"""Cold audit-semantic repair/evidence, no live financial code deployment."""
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
    mark='successor_fresh_mark_algo_20261012_v1.json';cash='successor_current_cash_refresh_20261012_v1.json';partial='successor_partial_entry_audit_20261012_v1.json'
    pins={mark:'450adf785b50731af31ece7360977110e3e901519dff267a6d86e568d3d61599',
        cash:'8fc9b4a8ca88ea25d296c56fff7214743a25f7a388f07f7dc5fdcccaa3df89ff',
        partial:'73a3c1d237da79582416c441e26f81472b9d9b9438a13328c9fdc9a299a83718'}
    for n,h in pins.items():
        if sha(STAGE/n)!=h:raise ValueError('result_pin:'+n)
    for remote,local in ((mark,'successor_fresh_mark_algo_local_20261012_v1.json'),(cash,'successor_current_cash_refresh_local_20261012_v1.json')):
        if json.loads((STAGE/remote).read_bytes())!=json.loads((STAGE/local).read_bytes()):raise ValueError('local_replay')
    if not json.loads((STAGE/partial).read_bytes())['passed']:raise ValueError('partial_audit')
    if json.loads((STAGE/cash).read_bytes())['total_count']!=251:raise ValueError('cohort_scope')
    names=[*pins,'successor_fresh_mark_algo_local_20261012_v1.json','successor_current_cash_refresh_local_20261012_v1.json',
        'successor_fresh_demo_mark_20261012_v1.json','successor_fresh_algo_audit_20261012_v1.json',
        'successor_current_loss_delta_20261012T1625_v1.json','successor_current_owner_mismatch_20261012_v1.json',
        'successor_mark_cash_review_20261012.md','tools/successor_entry_cash_identity.py',
        'tools/test_successor_entry_cash_identity.py','tools/capture_successor_current_loss_delta.py',
        'tools/analyze_successor_current_loss_delta.py','tools/analyze_successor_current_cash_refresh.py',
        'tools/run_successor_cash_refresh_stage.py','tools/reconcile_successor_fresh_mark_algo.py',
        'tools/test_successor_fresh_mark_algo.py','tools/run_successor_fresh_mark_reconcile_stage.py',
        'tools/diagnose_successor_current_owner_mismatch.py','tools/run_successor_fresh_mark_stage.py',
        'tools/collect_successor_fresh_mark_child.py','tools/run_successor_fresh_mark_child.py',
        'tools/audit_successor_fresh_algo_child.py','tools/run_successor_fresh_algo_child.py',
        'tools/audit_successor_partial_entry_child.py','tools/run_successor_partial_entry_child.py',
        'tools/publish_successor_mark_cash.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/mark_cash_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=pin,runtime_authority='NONE',economic_cure='OPEN',
        successful_demo_gets=17,failed_host_attempts=1,exchange_writes=0,
        source_reference='fresh_context_pack_v1/successor_fresh_six_cohort_20261012_v1.json'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n,h in hashes.items():
        if sha(pack/n)!=h:raise ValueError('packet_verify')
    for n in (*pins,'successor_current_loss_delta_20261012T1625_v1.json','successor_mark_cash_review_20261012.md'):
        immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
