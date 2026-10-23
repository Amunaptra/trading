"""Isolated staging only: progressive publication with one owned DB session."""
from pathlib import Path
import sys


def configure(d):
    d.LABEL='closed_session';d.STAGE=Path('/tmp/closed_session_stage');d.EXPECTED_TESTS=93
    d.FILES=['execution_layer_v4/sync_closed_trades_once.py',
             'execution_layer_v4/tests/test_closed_progress_publication.py',
             'execution_layer_v4/materialize_closed_trades_duckdb.py',
             'execution_layer_v4/tests/test_closed_materialization_session.py']
    # Materializer must be staged before its new test is imported.
    d.MODULES+=['tools.test_closed_cadence_recovery','execution_layer_v4.tests.test_closed_parallel_reads',
        'execution_layer_v4.tests.test_closed_telemetry_isolation','execution_layer_v4.tests.test_closed_sync_wake',
        'execution_layer_v4.tests.test_closed_zero_pnl_fills','execution_layer_v4.tests.test_closed_direct_exit_v2',
        'execution_layer_v4.tests.test_closed_progress_publication',
        'execution_layer_v4.tests.test_closed_materialization_session']


def main():
    if sys.argv[1:] != ['stage']:
        raise ValueError('staging_only_no_live_install_authority')
    from tools import deploy_closed_hot_first as d
    configure(d)
    d.main()


if __name__=='__main__':main()
