"""Isolate due-cache I/O from hot closes; same sync lock, no restart."""
from pathlib import Path


def main():
    from tools import deploy_closed_hot_first as deployment
    deployment.LABEL='closed_cadence_io'
    deployment.STAGE=Path('/tmp/closed_cadence_io_stage')
    deployment.EXPECTED_TESTS=43
    deployment.FILES=['execution_layer_v4/sync_closed_trades_once.py',
                      'execution_layer_v4/tests/test_closed_hot_first.py']
    deployment.MODULES+=['tools.test_closed_cadence_recovery']
    deployment.EXTRA_EVIDENCE=dict(due_attempt_io_isolated=True,cache_failure_is_hot_only=True,
        cache_failure_is_degraded=True,financial_history_untouched=True)
    deployment.main()


if __name__=='__main__':main()
