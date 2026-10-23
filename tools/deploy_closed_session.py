"""Exact staged session deployment under the established sync-owner lock."""
import json
import sys
from tools.stage_closed_session import configure


def main():
    from tools import deploy_closed_hot_first as d
    configure(d)
    d.EXTRA_EVIDENCE=dict(verified_groups_publish_before_slow_read=True,
        calling_process_only_publishes=True,first_publication_timing_preserved=True,
        failed_publication_propagates=True,canonical_financial_enrichment_preserved=True,
        single_financial_writer=True,entry_and_protection_source_untouched=True,
        financial_history_untouched=True,one_connection_per_sync_cycle=True,
        worker_and_root_session_ownership_checked=True,normal_shutdown_checkpoint_retained=True,
        wal_durability_unchanged=True,lazy_session_open=True)
    if len(sys.argv)>1 and sys.argv[1]=='install':
        probe=json.loads((d.STAGE/'publication-proof.json').read_text())
        profile=json.loads((d.STAGE/'copy-profile-proof.json').read_text())
        sync='execution_layer_v4/sync_closed_trades_once.py'
        if (probe.get('passed') is not True or probe.get('source_sha256')!=d.sha(d.STAGE/'sync_closed_trades_once.py')
                or probe.get('single_owned_materialization_session') is not True
                or probe.get('first_database_publication_before_slow_read_finished') is not True
                or probe.get('first_publication_times_preserved') is not True
                or probe.get('live_financial_data_written') is not False
                or probe.get('exchange_calls')!=0 or probe.get('exchange_writes')!=0
                or not probe.get('financial_parity') or not all(probe['financial_parity'].values())):
            raise ValueError('exact_successful_session_publication_probe_required')
        stage=profile.get('session_stage_proof',{})
        if (stage.get('passed') is not True or stage.get('tests')!=93 or stage.get('skips')!=0
                or stage.get('hashes',{}).get(sync)!=probe['source_sha256']
                or profile.get('exchange_calls')!=0 or profile.get('live_financial_writes')!=0
                or profile.get('live_database_written') is not False
                or {c.get('name') for c in profile.get('cases',[])}!=
                    {'copied_metadata_alignment','one_payload_update','nine_payload_updates','unchanged'}
                or not all(c.get('result',{}).get('parity') and all(c['result']['parity'].values()) for c in profile['cases'])
                or len(profile.get('session_shutdown_timings',[]))!=1):
            raise ValueError('exact_isolated_changed_session_profile_required')
        for rel,expected in stage['hashes'].items():
            if d.sha(d.STAGE/rel.split('/')[-1])!=expected:raise ValueError('profile_stage_source_drift')
        d.EXTRA_EVIDENCE['isolated_publication_probe']=probe
        d.EXTRA_EVIDENCE['isolated_changed_profile']=profile
    d.main()


if __name__=='__main__':main()
