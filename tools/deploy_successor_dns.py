"""Exact staged DNS transport cutover; retain the existing protected refresh."""
import json
from pathlib import Path
import sys
from tools import deploy_management_snapshot as d
from tools import deploy_successor_stop_moves as protected
from tools.stage_successor_dns import FILES, PREIMAGE, PARENT


def main():
    d.STAGE=Path('/tmp/successor_dns_stage');d.LABEL='successor_dns'
    d.FILES=list(FILES);d.EXPECTED_STAGE=354;d.EXPECTED_INSTALLED=133
    if len(sys.argv)>1 and sys.argv[1]=='install':
        if d.sha(d.ROOT/FILES[0])!=PREIMAGE:raise ValueError('exact_transport_preimage_required')
    d.MODULES=['execution_layer_v4.tests.'+name for name in (
        'test_successor_full_prefetch_v2','test_successor_consumer_batch_v2','test_successor_shared_rules_v2',
        'test_successor_batch_v2','test_successor_consumer_parallel_v2','test_successor_entry_preflight_v2',
        'test_successor_configure_exact_v2','test_successor_read_recovery_v2','test_successor_session_idle_v2',
        'test_successor_transaction_queue_v2','test_successor_early_preflight_v2','test_successor_protection_lot_v2',
        'test_successor_config_read_isolation_v2','test_successor_demo_dns_v2')]+[
        'tools.test_successor_protected_refresh_boundary']
    d.EXTRA_EVIDENCE=dict(predecessor_backup=str(d.ROOT/'backups'/PARENT),
        bounded_single_flight_dns=True,original_tls_hostname_preserved=True,
        no_process_global_socket_patch=True,expired_dns_answers_rejected=True,
        dns_cache_ttl_seconds=30,connect_budget_seconds=1.5,read_attempt_total_seconds=3.7,
        exchange_write_retry=False,signal_ttl_ms_unchanged=15000,quote_age_cap_ms_unchanged=2000,
        entry_and_protection_source_untouched=True)
    # Exact staged GET evidence is mandatory, but it never grants order authority.
    path=d.STAGE/'network-proof.json'
    if len(sys.argv)>1 and sys.argv[1]=='install':
        stage_path=Path(sys.argv[sys.argv.index('--proof')+1]);stage=json.loads(stage_path.read_text())
        probe=json.loads(path.read_text());rows=probe.get('results',[])
        if (probe.get('staged_evidence',{}).get('hashes')!=stage.get('hashes')
                or probe.get('staged_evidence',{}).get('tests')!=354
                or probe.get('exchange_writes')!=0 or probe.get('live_policy_changed') is not False
                or probe.get('runtime_authority')!='NONE' or len(rows)!=10
                or len({row.get('symbol') for row in rows})!=10
                or any(row.get('status')!='VALIDATED_INITIAL_READS' for row in rows)):
            raise ValueError('exact_staged_ten_get_probe_required')
        d.EXTRA_EVIDENCE['staged_read_probe']=probe
    protected.cutover()


if __name__=='__main__':main()
