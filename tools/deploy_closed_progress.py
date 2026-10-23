"""Verified close publication from the existing sync process during read tails."""
from pathlib import Path
import json
import sys


def main():
    from tools import deploy_closed_hot_first as d
    d.LABEL='closed_progress';d.STAGE=Path('/tmp/closed_progress_stage');d.EXPECTED_TESTS=89
    d.FILES=['execution_layer_v4/sync_closed_trades_once.py',
             'execution_layer_v4/tests/test_closed_progress_publication.py']
    d.MODULES+=['tools.test_closed_cadence_recovery','execution_layer_v4.tests.test_closed_parallel_reads',
        'execution_layer_v4.tests.test_closed_telemetry_isolation','execution_layer_v4.tests.test_closed_sync_wake',
        'execution_layer_v4.tests.test_closed_zero_pnl_fills','execution_layer_v4.tests.test_closed_direct_exit_v2',
        'execution_layer_v4.tests.test_closed_progress_publication']
    d.EXTRA_EVIDENCE=dict(verified_groups_publish_before_slow_read=True,calling_process_only_publishes=True,
        first_publication_timing_preserved=True,failed_publication_propagates=True,
        canonical_financial_enrichment_preserved=True,single_financial_writer=True,
        entry_and_protection_source_untouched=True,financial_history_untouched=True)
    if len(sys.argv)>1 and sys.argv[1]=='install':
        probe=json.loads((d.STAGE/'publication-proof.json').read_text())
        if (probe.get('passed') is not True or probe.get('source_sha256')!=d.sha(d.STAGE/'sync_closed_trades_once.py')
                or probe.get('first_database_publication_before_slow_read_finished') is not True
                or probe.get('first_publication_times_preserved') is not True
                or probe.get('live_financial_data_written') is not False
                or probe.get('exchange_calls')!=0 or probe.get('exchange_writes')!=0
                or not probe.get('financial_parity') or not all(probe['financial_parity'].values())):
            raise ValueError('exact_successful_isolated_publication_probe_required')
        d.EXTRA_EVIDENCE['isolated_publication_probe']=probe
    d.main()


if __name__=='__main__':main()
