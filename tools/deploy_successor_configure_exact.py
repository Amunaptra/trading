"""Fresh config/no-op optimization, existing protected V4 child cutover."""
import json
from pathlib import Path
import sys
from tools import deploy_management_snapshot as deployment
from tools import deploy_successor_stop_moves as protected


def main():
    deployment.LABEL='successor_configure_exact'
    deployment.STAGE=Path('/tmp/successor_configure_exact_stage')
    deployment.EXPECTED_STAGE=291
    deployment.EXPECTED_INSTALLED=74
    deployment.FILES=['execution_layer_v4/successor_demo_gateway_v2.py',
        'execution_layer_v4/tests/test_successor_configure_exact_v2.py']
    parents=sorted((deployment.ROOT/'backups').glob('successor_entry_preflight_20*/staging-proof.json'))
    rules=sorted((deployment.ROOT/'backups').glob('successor_shared_rules_20*/install.json'))
    if not parents or not rules:raise ValueError('tested_preflight_and_gateway_parents_required')
    parent=json.loads(parents[-1].read_text());gateway_parent=json.loads(rules[-1].read_text())
    if parent.get('passed') is not True or parent.get('tests')!=280 or parent.get('skips')!=0:
        raise ValueError('passing_original_preflight_stage_required')
    gateway='execution_layer_v4/successor_demo_gateway_v2.py'
    if (gateway_parent.get('passed') is not True or gateway_parent.get('installed_tests')!=34
            or gateway_parent.get('staging_tests')!=244
            or (len(sys.argv)>1 and sys.argv[1] in ('stage','install')
                and deployment.sha(deployment.ROOT/gateway)!=gateway_parent.get('hashes',{}).get(gateway))):
        raise ValueError('exact_current_gateway_parent_required')
    deployment.MODULES=list(dict.fromkeys(parent['modules']+[
        'execution_layer_v4.tests.test_successor_configure_exact_v2']))
    deployment.EXTRA_EVIDENCE=dict(fresh_exact_config_read_required=True,
        no_cross_signal_configuration_cache=True,only_changed_settings_written=True,
        post_write_readback_required=True,configuration_write_retry=False,
        operator_leverage_range_unchanged=True,entry_and_protection_logic_unchanged=True,
        predecessor_backup=str(rules[-1].parent))
    if len(sys.argv)>1 and sys.argv[1]=='stage':deployment.main()
    else:
        deployment.MODULES=['execution_layer_v4.tests.test_successor_full_prefetch_v2',
            'execution_layer_v4.tests.test_successor_consumer_batch_v2',
            'tools.test_successor_protected_refresh_boundary',
            'execution_layer_v4.tests.test_successor_shared_rules_v2',
            'execution_layer_v4.tests.test_successor_batch_v2',
            'execution_layer_v4.tests.test_successor_consumer_parallel_v2',
            'execution_layer_v4.tests.test_successor_entry_preflight_v2',
            'execution_layer_v4.tests.test_successor_configure_exact_v2']
        protected.cutover()


if __name__=='__main__':main()
