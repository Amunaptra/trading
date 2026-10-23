"""Normalize Demo unconfigured leverage through explicit verified configuration."""
import json
from pathlib import Path
import sys
from tools import deploy_management_snapshot as d
from tools import deploy_successor_stop_moves as protected

PREIMAGE={
    'execution_layer_v4/successor_demo_gateway_v2.py':'56c7b41beb6892173c399b943aeb91ccc9073d9ab8363efaff058f698608bebc',
    'execution_layer_v4/tests/test_successor_configure_exact_v2.py':'0af6ffd2c59e4788500b70aa35d28703fa0005940e31879f0e07d332b86f507c',
    'execution_layer_v4/src/successor_reservations_v2.py':'042fea8725966b0557de767a8e0b5f24d621c7211be19ae51be72c82c59c55e8'}


def main():
    d.LABEL='successor_configure_zero';d.STAGE=Path('/tmp/successor_configure_zero_stage')
    d.FILES=list(PREIMAGE)+['execution_layer_v4/tests/test_successor_transaction_queue_v2.py']
    d.EXPECTED_STAGE=312;d.EXPECTED_INSTALLED=95
    parents=sorted((d.ROOT/'backups').glob('successor_session_idle_20*/proof.json'))
    if not parents:raise ValueError('exact_idle_parent_required')
    parent=json.loads(parents[-1].read_text())
    stage=json.loads((parents[-1].parent/'staging-proof.json').read_text())
    enabled=json.loads((parents[-1].parent/'enabled.json').read_text())
    if (parent.get('passed') is not True or parent.get('tests')!=88
            or stage.get('passed') is not True or stage.get('tests')!=305
            or stage.get('skips')!=0 or enabled.get('original_policy_restored_exact') is not True):
        raise ValueError('exact_enabled88_stage305_parent_required')
    if len(sys.argv)>1 and sys.argv[1] in ('stage','install'):
        if any(d.sha(d.ROOT/rel)!=h for rel,h in PREIMAGE.items()):
            raise ValueError('exact_gateway_and_test_preimages_required')
    d.MODULES=stage['modules']+['execution_layer_v4.tests.test_successor_transaction_queue_v2']
    d.EXTRA_EVIDENCE=dict(unconfigured_demo_leverage_zero_requires_explicit_write=True,
        zero_readback_rejected=True,post_write_exact_positive_readback_required=True,
        configuration_write_retry=False,entry_and_protection_source_untouched=True,
        signal_ttl_ms_unchanged=15000,operator_leverage_range_unchanged=True,
        process_local_transaction_queue=True,sqlite_full_sync_preserved=True,
        cross_process_sqlite_lock_preserved=True,
        predecessor_backup=str(parents[-1].parent))
    if len(sys.argv)>1 and sys.argv[1]=='stage':d.main()
    else:
        d.MODULES=['execution_layer_v4.tests.'+name for name in (
            'test_successor_full_prefetch_v2','test_successor_consumer_batch_v2',
            'test_successor_shared_rules_v2','test_successor_batch_v2','test_successor_consumer_parallel_v2',
            'test_successor_entry_preflight_v2','test_successor_configure_exact_v2',
            'test_successor_read_recovery_v2','test_successor_session_idle_v2','test_successor_transaction_queue_v2')]
        d.MODULES+=['tools.test_successor_protected_refresh_boundary']
        protected.cutover()


if __name__=='__main__':main()
