"""Preserve authenticated zero-PnL exit fills; existing single sync owner."""
from pathlib import Path


def main():
    from tools import deploy_closed_hot_first as d
    d.LABEL='closed_zero_pnl_fills';d.STAGE=Path('/tmp/closed_zero_pnl_fills_stage');d.EXPECTED_TESTS=75
    d.FILES=['execution_layer_v4/sync_closed_trades_once.py',
             'execution_layer_v4/tests/test_closed_zero_pnl_fills.py']
    d.MODULES+=['tools.test_closed_cadence_recovery','execution_layer_v4.tests.test_closed_parallel_reads',
        'execution_layer_v4.tests.test_closed_telemetry_isolation','execution_layer_v4.tests.test_closed_sync_wake',
        'execution_layer_v4.tests.test_closed_zero_pnl_fills']
    d.EXTRA_EVIDENCE=dict(zero_pnl_exit_quantity_preserved=True,zero_pnl_exit_commission_preserved=True,
        partial_exit_not_published=True,full_attribution_bounds_preserved=True,
        single_financial_writer=True,entry_and_protection_source_untouched=True,
        financial_history_untouched=True)
    d.main()


if __name__=='__main__':main()
