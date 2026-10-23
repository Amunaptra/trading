"""Exact normal-exit history-read optimization; existing sync owner only."""
from pathlib import Path


def main():
    from tools import deploy_closed_hot_first as d
    d.LABEL='closed_direct_exit';d.STAGE=Path('/tmp/closed_direct_exit_stage');d.EXPECTED_TESTS=81
    d.FILES=['execution_layer_v4/sync_closed_trades_once.py',
             'execution_layer_v4/tests/test_closed_direct_exit_v2.py']
    d.MODULES+=['tools.test_closed_cadence_recovery','execution_layer_v4.tests.test_closed_parallel_reads',
        'execution_layer_v4.tests.test_closed_telemetry_isolation','execution_layer_v4.tests.test_closed_sync_wake',
        'execution_layer_v4.tests.test_closed_zero_pnl_fills','execution_layer_v4.tests.test_closed_direct_exit_v2']
    d.EXTRA_EVIDENCE=dict(exact_persisted_direct_exit_hint=True,fresh_authenticated_exit_required=True,
        algo_exit_fallback_preserved=True,full_attribution_bounds_preserved=True,
        single_financial_writer=True,entry_and_protection_source_untouched=True,
        financial_history_untouched=True)
    d.main()


if __name__=='__main__':main()
