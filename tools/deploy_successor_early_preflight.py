"""Overlap immutable entry-ID GET with existing configuration/account reads."""
import json
from pathlib import Path
import sys
from tools import deploy_management_snapshot as d
from tools import deploy_successor_stop_moves as protected

PREIMAGE={
    'execution_layer_v4/successor_demo_gateway_v2.py':'934f8d73334019f0d3434c8dfbd4a6ca4caef2262aeb5b2d3c067ff2475a17f9',
    'execution_layer_v4/src/successor_dispatch_v2.py':'6bdd3b5b268fdfb825b32f37623ba457101439b454b9a6e3a28cf8f4dfef6483',
    'execution_layer_v4/successor_demo_consumer_v2.py':'3e267b7b47add5cf142fa1355cf620459fd659a7dd6a4a9a0b60993458f9ce07'}


def main():
    d.LABEL='successor_early_preflight';d.STAGE=Path('/tmp/successor_early_preflight_stage')
    d.FILES=list(PREIMAGE)+['execution_layer_v4/tests/test_successor_early_preflight_v2.py']
    d.EXPECTED_STAGE=318;d.EXPECTED_INSTALLED=101
    parents=sorted((d.ROOT/'backups').glob('successor_configure_zero_20*/proof.json'))
    if not parents:raise ValueError('exact_zero_parent_required')
    parent=json.loads(parents[-1].read_text());stage=json.loads((parents[-1].parent/'staging-proof.json').read_text())
    enabled=json.loads((parents[-1].parent/'enabled.json').read_text())
    if (parent.get('passed') is not True or parent.get('tests')!=95
            or stage.get('passed') is not True or stage.get('tests')!=312
            or enabled.get('original_policy_restored_exact') is not True):
        raise ValueError('exact_enabled95_stage312_parent_required')
    if len(sys.argv)>1 and sys.argv[1] in ('stage','install'):
        if any(d.sha(d.ROOT/rel)!=h for rel,h in PREIMAGE.items()):raise ValueError('exact_early_preflight_preimage_required')
    new='execution_layer_v4.tests.test_successor_early_preflight_v2'
    d.MODULES=stage['modules']+[new]
    d.EXTRA_EVIDENCE=dict(early_entry_identity_get=True,existing_http_pool_workers=7,
        successful_path_get_count_unchanged=True,at_most_one_speculative_identity_get_per_candidate=True,
        exact_preflight_identity_required=True,
        final_account_after_configuration_unchanged=True,submit_admission_serial_unchanged=True,
        original_quote_and_ttl_checks_unchanged=True,entry_and_protection_verification_unchanged=True,
        exchange_write_retry=False,signal_ttl_ms_unchanged=15000,quote_age_cap_ms_unchanged=2000,
        predecessor_backup=str(parents[-1].parent))
    if len(sys.argv)>1 and sys.argv[1]=='stage':d.main()
    else:
        d.MODULES=['execution_layer_v4.tests.'+name for name in (
            'test_successor_full_prefetch_v2','test_successor_consumer_batch_v2',
            'test_successor_shared_rules_v2','test_successor_batch_v2','test_successor_consumer_parallel_v2',
            'test_successor_entry_preflight_v2','test_successor_configure_exact_v2',
            'test_successor_read_recovery_v2','test_successor_session_idle_v2','test_successor_transaction_queue_v2')]
        d.MODULES+=['tools.test_successor_protected_refresh_boundary',new]
        protected.cutover()


if __name__=='__main__':main()
