"""Existing protected cutover for pre-write configuration GET isolation."""
import json
from pathlib import Path
import sys
from tools import deploy_management_snapshot as d
from tools import deploy_successor_stop_moves as protected

PREIMAGE={
    'execution_layer_v4/successor_demo_gateway_v2.py':'486eeb6d92f9539448afc22e36bf7ec133e5593fb75be5e6b2496666af74b892',
    'execution_layer_v4/successor_demo_consumer_v2.py':'ec6f39f7a2847110cc9bbd072395198625720d7d0acbcda73def90a22b6c3ccf',
    'execution_layer_v4/tests/test_successor_consumer_parallel_v2.py':'96d77721d30b80361a6c67d347a11d3c6acf734ab94d09b94ac459dd609024d4'}
NEW='execution_layer_v4/tests/test_successor_config_read_isolation_v2.py'
PARENT=d.ROOT/'backups/successor_protection_lot_20261008T083955Z'


def main():
    parent=json.loads((PARENT/'proof.json').read_text())
    if parent.get('passed') is not True or parent.get('tests')!=111:
        raise ValueError('exact111_parent_required')
    if sys.argv[1]=='install' and any(d.sha(d.ROOT/r)!=h for r,h in PREIMAGE.items()):
        raise ValueError('exact_configuration_read_preimage_required')
    d.STAGE=Path('/tmp/successor_config_read_isolation_stage');d.LABEL='successor_config_read_isolation'
    d.FILES=list(PREIMAGE)+[NEW];d.EXPECTED_STAGE=338;d.EXPECTED_INSTALLED=117
    d.MODULES=['execution_layer_v4.tests.'+n for n in (
        'test_successor_full_prefetch_v2','test_successor_consumer_batch_v2','test_successor_shared_rules_v2',
        'test_successor_batch_v2','test_successor_consumer_parallel_v2','test_successor_entry_preflight_v2',
        'test_successor_configure_exact_v2','test_successor_read_recovery_v2','test_successor_session_idle_v2',
        'test_successor_transaction_queue_v2','test_successor_early_preflight_v2','test_successor_protection_lot_v2',
        'test_successor_config_read_isolation_v2')]+['tools.test_successor_protected_refresh_boundary']
    d.EXTRA_EVIDENCE=dict(predecessor_backup=str(PARENT),initial_config_get_failure_isolated=True,
        initial_config_get_scoped_to_original_deadline=True,configuration_write_retry=False,
        unknown_configuration_write_still_aborts=True,fixed_geometry_unchanged=True,
        original_deadline_unchanged=True,operator_limits_unchanged=True)
    protected.cutover()


if __name__=='__main__':main()
