import tempfile
import unittest
from pathlib import Path

from research_lab.validation_harness.generic_runner.run_backtest import (
    _verify_strategy_operator_seal,
    run_backtest,
)
from research_lab.validation_harness.generic_runner.strategies.trend_continuation_plugin import (
    TrendContinuationPullbackStrategy,
)


class AlwaysAbstain:
    strategy_id = "always_abstain_v1"
    seal_id = "missing"
    def generate_candidates(self, symbol, bars_by_tf, regimes):
        return []


class TestRunnerSmoke(unittest.TestCase):
    def test_unknown_strategy_cannot_borrow_another_seal(self):
        root = Path("/srv/ai-server/trading")
        with self.assertRaisesRegex(RuntimeError, "no frozen operator-seal binding"):
            _verify_strategy_operator_seal(AlwaysAbstain(), root)

    def test_registered_strategy_seal_and_output(self):
        root = Path("/srv/ai-server/trading")
        with tempfile.TemporaryDirectory() as td:
            rep = run_backtest(
                TrendContinuationPullbackStrategy(), root=root,
                data_root=root / "data_lake/parquet/binance_um",
                output_dir=Path(td), max_symbols=1,
            )
            self.assertEqual(rep["operator_seal"]["status"], "PASS")
            self.assertEqual(
                rep["operator_seal"]["strategy_binding"]["strategy_id"],
                "trend_continuation_pullback_v1",
            )
            self.assertEqual(rep["promotion_eligibility"], "NOT_PROMOTION_ELIGIBLE")
            self.assertTrue((Path(td) / "validation_report.json").exists())


if __name__ == "__main__":
    unittest.main()
