"""Bounded scheduler hint; unchanged financial owner, no container restart."""
import os
from pathlib import Path
import sys


def main():
    from tools import deploy_closed_hot_first as d
    d.LABEL='closed_sync_wake';d.STAGE=Path('/tmp/closed_sync_wake_stage');d.EXPECTED_TESTS=52
    d.FILES=['execution_layer_v4/run_sync_once.sh','execution_layer_v4/wake_closed_sync_once.py',
             'execution_layer_v4/tests/test_closed_sync_wake.py','execution_layer_v4/tests/test_closed_hot_first.py']
    d.MODULES+=['execution_layer_v4.tests.test_closed_telemetry_isolation',
                'execution_layer_v4.tests.test_closed_sync_wake']
    d.EXTRA_EVIDENCE=dict(single_financial_writer=True,financial_sync_lock_unchanged=True,
        hint_only_no_financial_truth=True,watch_window_seconds=30,
        no_recursive_event_watch=True,watcher_financial_fd_closed=True,
        watcher_exchange_calls=0,outer_cadence_unchanged=True,financial_history_untouched=True)
    if len(sys.argv)>1 and sys.argv[1]=='stage':
        os.environ['TEST_CLOSED_WAKE_SCRIPT']=str(d.STAGE/'wake_closed_sync_once.py')
    d.main()


if __name__=='__main__':main()
