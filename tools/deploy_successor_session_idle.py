"""Bounded idle HTTP retirement, existing protected cutover and code rollback."""
import json
from pathlib import Path
import sys
from tools import deploy_management_snapshot as d
from tools import deploy_successor_stop_moves as protected
PREIMAGE='43ed5358e7592bf81c0fd92eae312d9e432e98c36bfca6c170aa1352e1e0ffad'


def main():
    d.LABEL='successor_session_idle'
    d.STAGE=Path('/tmp/successor_session_idle_stage')
    d.EXPECTED_INSTALLED=88
    transport='execution_layer_v4/src/successor_demo_transport_v2.py'
    d.FILES=[transport,'execution_layer_v4/tests/test_successor_session_idle_v2.py']
    parents=sorted((d.ROOT/'backups').glob('successor_configure_exact_20*/staging-proof.json'))
    if not parents:raise ValueError('configured_gateway_parent_required')
    parent=json.loads(parents[-1].read_text())
    original=json.loads((d.ROOT/'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
    if (parent.get('passed') is not True or parent.get('tests')!=291 or parent.get('skips')!=0
            or original.get('passed') is not True or original.get('tests')!=146):
        raise ValueError('exact_tested_parent_required')
    if len(sys.argv)>1 and sys.argv[1] in ('stage','install'):
        if d.sha(d.ROOT/transport)!=PREIMAGE:
            raise ValueError('original_transport_preimage_required')
    recovery='execution_layer_v4.tests.test_successor_read_recovery_v2'
    d.EXPECTED_STAGE=291+7+(0 if recovery in parent['modules'] else 7)
    d.MODULES=list(dict.fromkeys(parent['modules']+[recovery,
        'execution_layer_v4.tests.test_successor_session_idle_v2']))
    d.EXTRA_EVIDENCE=dict(idle_connection_retired_before_request=True,
        default_max_idle_seconds=60,idle_setting_bounds=[5,300],
        session_age_monotonic_and_thread_local=True,exchange_write_retry=False,
        signal_ttl_ms_unchanged=15000,quote_age_cap_ms_unchanged=2000,
        entry_and_protection_source_untouched=True,predecessor_backup=str(parents[-1].parent))
    if len(sys.argv)>1 and sys.argv[1]=='stage':d.main()
    else:
        d.MODULES=['execution_layer_v4.tests.test_successor_full_prefetch_v2',
            'execution_layer_v4.tests.test_successor_consumer_batch_v2',
            'tools.test_successor_protected_refresh_boundary',
            'execution_layer_v4.tests.test_successor_shared_rules_v2',
            'execution_layer_v4.tests.test_successor_batch_v2',
            'execution_layer_v4.tests.test_successor_consumer_parallel_v2',
            'execution_layer_v4.tests.test_successor_entry_preflight_v2',
            'execution_layer_v4.tests.test_successor_configure_exact_v2',
            'execution_layer_v4.tests.test_successor_read_recovery_v2',
            'execution_layer_v4.tests.test_successor_session_idle_v2']
        protected.cutover()


if __name__=='__main__':main()
