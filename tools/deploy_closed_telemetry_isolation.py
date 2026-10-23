"""Separate ancillary scheduling; same financial sync lock, no App restart."""
from pathlib import Path


def main():
    from tools import deploy_closed_hot_first as d
    d.LABEL='closed_telemetry_isolation'
    d.STAGE=Path('/tmp/closed_telemetry_isolation_stage')
    # Current inherited suite:14 cadence/order,7 projection,2 CPC,9 DB,8 UI.
    # Plus4 actual Linux process/lock/failure tests, not historical29 count.
    d.EXPECTED_TESTS=44
    d.FILES=['execution_layer_v4/run_sync_once.sh',
        'execution_layer_v4/run_sync_telemetry_once.sh',
        'execution_layer_v4/tests/test_closed_hot_first.py',
        'execution_layer_v4/tests/test_closed_telemetry_isolation.py']
    d.MODULES+=['execution_layer_v4.tests.test_closed_telemetry_isolation']
    d.EXTRA_EVIDENCE=dict(single_financial_writer=True,financial_sync_lock_unchanged=True,
        background_financial_lock_fd_closed=True,bounded_telemetry_single_flight=True,
        outer_cadence_unchanged=True,financial_history_untouched=True,
        entry_and_protection_source_untouched=True)
    import os,sys
    if len(sys.argv)>1 and sys.argv[1]=='stage':
        os.environ['TEST_TELEMETRY_SYNC_SCRIPT']=str(d.STAGE/'run_sync_telemetry_once.sh')
    d.main()


if __name__=='__main__':main()
