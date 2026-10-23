"""Seal actual-exit evidence and fee repair proof; merge only ops sections."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def main():
    names=['successor_current_loss_delta_20261014T0100_v1.json','successor_current_loss_delta_20261014T0100_v2.json',
        'successor_current_loss_delta_20261014_post_fee_v1.json','successor_latest_cash_execution_20261014_local_v1.json',
        'successor_latest_cash_execution_20261014_v1.json','successor_overnight_cash_execution_20261014_local_v1.json',
        'successor_overnight_cash_execution_20261014_v1.json','successor_realized_exit_economics_20261014_local_v2.json',
        'successor_realized_exit_economics_20261014_v2.json','successor_exit_policy_before_fee_fix_20261014_v1.json',
        'successor_exit_rule_scale_20261014_local_v1.json','successor_exit_rule_scale_20261014_v1.json',
        'successor_funding_cost_case_20261014_v1.json','successor_owned_excursions_20261014_v1.json',
        'successor_owned_excursions_20261014_v2.json','profit_lock_fee_profile_live_proof_20261014_v1.json',
        'successor_actual_exit_contract_review_20261014.md','profit_lock_fee_profile_test_receipt_20261014.json']
    for a,b in ((3,4),(5,6),(10,11)):
        if json.loads((STAGE/names[a]).read_bytes())!=json.loads((STAGE/names[b]).read_bytes()):raise ValueError('paired_evidence_parity')
    economic=[json.loads((STAGE/names[i]).read_bytes()) for i in (7,8)]
    if any(economic[0][k]!=economic[1][k] for k in economic[0] if k!='review_sha256'):raise ValueError('economic_semantic_parity')
    proof=json.loads((STAGE/names[15]).read_bytes());deployment=proof['deployment']
    if (not deployment['applied'] or deployment['restarted'] or proof['private_read_errors']
            or not all(r['fee_buffer_usdt']=='0.08' for r in proof['rows'])):raise ValueError('natural_live_fee_proof')
    live=ROOT/'execution_layer_v4/profit_lock_mirror_once.py'
    if sha(live)!=deployment['new_sha256']:raise ValueError('new_management_drift')
    for name,pin in deployment['unchanged_pins'].items():
        if sha(ROOT/name)!=pin:raise ValueError('other_runtime_drift')
    backup=ROOT/Path(deployment['backup']).relative_to('/srv/ai-server/trading')
    if sha(backup/'execution_layer_v4/profit_lock_mirror_once.py')!=deployment['old_sha256']:raise ValueError('backup_hash')
    tested=json.loads((STAGE/names[17]).read_bytes())
    if tested['tests']!=37 or tested['skipped'] or tested['tested_module_sha256']!=deployment['new_sha256']:
        raise ValueError('production_image_tests')
    names+=['tools/'+n for n in ('capture_successor_current_loss_delta.py','analyze_successor_latest_cash_execution.py',
        'analyze_successor_current_loss_delta.py','successor_entry_cash_identity.py','analyze_successor_realized_exit_economics.py',
        'test_successor_realized_exit_economics.py','test_successor_latest_cash_execution.py','test_successor_entry_cash_identity.py',
        'capture_successor_exit_policy.py','probe_successor_exit_rule_scale.py','capture_successor_funding_cost_case.py',
        'capture_successor_owned_excursions.py','verify_profit_lock_fee_profile.py','run_successor_latest_cash_stage.py',
        'deploy_profit_lock_fee_profile.py','run_profit_lock_fee_profile_tests.py','publish_successor_exit_contract_pack.py')]
    names+=['execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/tests/test_profit_lock_fee_profile.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/actual_exit_contract_pack_v1'
    sources={n:STAGE/n for n in names}
    sources['backup_original/profit_lock_mirror_once.py']=backup/'execution_layer_v4/profit_lock_mirror_once.py'
    sources['deployment.json']=backup/'deployment.json'
    hashes={n:sha(p) for n,p in sources.items()}
    for name,path in sources.items():immutable_copy(path,pack/name)
    payload=(json.dumps(dict(files=hashes,economic_cure='OPEN',live_fee_lookup_repaired=True,
        new_entry_source_promoted=False,tests_cash_each_host=23,tests_live_image=37),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    immutable_copy(pack/names[16],ROOT/'research_lab/reports'/names[16])
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
