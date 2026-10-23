"""Exact preflight child of batch generation; existing protected cutover."""
import json
from pathlib import Path
import sys
from tools import deploy_management_snapshot as deployment
from tools import deploy_successor_stop_moves as protected


def main():
    deployment.LABEL='successor_entry_preflight'
    deployment.STAGE=Path('/tmp/successor_entry_preflight_stage')
    deployment.EXPECTED_STAGE=280
    deployment.EXPECTED_INSTALLED=63
    deployment.FILES=['execution_layer_v4/src/successor_dispatch_v2.py',
        'execution_layer_v4/successor_demo_consumer_v2.py',
        'execution_layer_v4/tests/test_successor_entry_preflight_v2.py']
    parents=sorted((deployment.ROOT/'backups').glob('successor_parallel_batch_20*/staging-proof.json'))
    if not parents:raise ValueError('tested_parallel_batch_predecessor_required')
    parent=json.loads(parents[-1].read_text())
    if parent.get('passed') is not True or parent.get('tests')!=263 or parent.get('skips')!=0:
        raise ValueError('passing_original_batch_stage_required')
    deployment.MODULES=list(dict.fromkeys(parent['modules']+[
        'execution_layer_v4.tests.test_successor_entry_preflight_v2']))
    deployment.EXTRA_EVIDENCE=dict(exact_identity_get_outside_admission=True,
        fresh_quote_and_reservation_inside_admission=True, preflight_bound_to_symbol_and_client_id=True,
        original_signal_ttl_ms=15000,original_quote_age_cap_ms=2000, single_entry_post_preserved=True,
        preflight_read_failure_is_candidate_local=True, predecessor_backup=str(parents[-1].parent))
    if len(sys.argv)>1 and sys.argv[1]=='stage':
        deployment.main()
    else:
        deployment.MODULES=['execution_layer_v4.tests.test_successor_full_prefetch_v2',
            'execution_layer_v4.tests.test_successor_consumer_batch_v2',
            'tools.test_successor_protected_refresh_boundary',
            'execution_layer_v4.tests.test_successor_shared_rules_v2',
            'execution_layer_v4.tests.test_successor_batch_v2',
            'execution_layer_v4.tests.test_successor_consumer_parallel_v2',
            'execution_layer_v4.tests.test_successor_entry_preflight_v2']
        protected.cutover()


if __name__=='__main__':main()
