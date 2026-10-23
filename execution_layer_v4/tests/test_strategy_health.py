"""TDD for the missing strategy-health auto-quarantine mechanism.

This gap was flagged twice before this fix (an earlier architecture audit
output, tmp/claude_architecture_audit_output.txt, already marked it
"EKSIK"/missing; this session's independent audit confirmed it again): no
automatic mechanism anywhere reads a closed-trade record and restricts new
entries when recent realized performance leaves a pre-registered envelope.
Every existing stop mechanism (engine_controls.disabled_engines,
automatic_execution_enabled flags) is manual.

evaluate_strategy_health() is a pure, read-only function: it can only ever
report NORMAL / QUARANTINED / INSUFFICIENT_SAMPLE. It never writes anything
and never grants authority -- a caller that wants to act on QUARANTINED must
do so explicitly. Thresholds are required arguments, not defaults, because
they are calibration choices that must come from a specific engine's own
pre-registered research/promotion contract, not from this module.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location("strategy_health", ROOT / "strategy_health.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
try:
    SPEC.loader.exec_module(MODULE)
except ModuleNotFoundError:
    MODULE = None


def trade(net_r: str, closed_at_ms: int) -> dict:
    return {"net_r": net_r, "closed_at_ms": closed_at_ms}


DEFAULT_KWARGS = dict(lookback_trades=10, min_expectancy_r=Decimal("0"), max_drawdown_r=Decimal("5"), min_sample=5)


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class InsufficientSampleTest(unittest.TestCase):
    def test_empty_history_is_insufficient_sample(self):
        result = MODULE.evaluate_strategy_health([], **DEFAULT_KWARGS)
        self.assertEqual(result["state"], "INSUFFICIENT_SAMPLE")
        self.assertEqual(result["sample_n"], 0)
        self.assertIsNone(result["rolling_expectancy_r"])

    def test_below_min_sample_is_insufficient_sample(self):
        trades = [trade("0.5", i) for i in range(4)]  # min_sample is 5
        result = MODULE.evaluate_strategy_health(trades, **DEFAULT_KWARGS)
        self.assertEqual(result["state"], "INSUFFICIENT_SAMPLE")
        self.assertEqual(result["sample_n"], 4)


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class NormalStateTest(unittest.TestCase):
    def test_healthy_recent_record_is_normal(self):
        trades = [trade("0.3", i) for i in range(10)]
        result = MODULE.evaluate_strategy_health(trades, **DEFAULT_KWARGS)
        self.assertEqual(result["state"], "NORMAL")
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["rolling_expectancy_r"], Decimal("0.3"))


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class QuarantineTest(unittest.TestCase):
    def test_expectancy_below_floor_is_quarantined(self):
        trades = [trade("-0.2", i) for i in range(10)]
        result = MODULE.evaluate_strategy_health(trades, **DEFAULT_KWARGS)
        self.assertEqual(result["state"], "QUARANTINED")
        self.assertIn("expectancy_below_floor", result["reasons"])

    def test_drawdown_beyond_envelope_is_quarantined(self):
        # Cumulative R path: +1,+1,+1,+1,+1,-6,0,0,0,0 -> peak 5, trough -1 -> drawdown 6 > envelope 5.
        trades = [trade(v, i) for i, v in enumerate(
            ["1", "1", "1", "1", "1", "-6", "0", "0", "0", "0"]
        )]
        result = MODULE.evaluate_strategy_health(trades, **DEFAULT_KWARGS)
        self.assertEqual(result["state"], "QUARANTINED")
        self.assertIn("drawdown_exceeds_envelope", result["reasons"])
        self.assertEqual(result["max_drawdown_r"], Decimal("6"))

    def test_both_breaches_are_both_reported(self):
        trades = [trade("-1", i) for i in range(10)]
        result = MODULE.evaluate_strategy_health(trades, **DEFAULT_KWARGS)
        self.assertEqual(result["state"], "QUARANTINED")
        self.assertIn("expectancy_below_floor", result["reasons"])
        self.assertIn("drawdown_exceeds_envelope", result["reasons"])


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class WindowAndOrderingTest(unittest.TestCase):
    def test_lookback_window_ignores_trades_outside_it(self):
        # 20 catastrophic trades long ago, then 10 healthy ones -- only the
        # most recent `lookback_trades` (10) must be evaluated.
        old_bad = [trade("-5", i) for i in range(20)]
        recent_good = [trade("0.3", 100 + i) for i in range(10)]
        result = MODULE.evaluate_strategy_health(old_bad + recent_good, **DEFAULT_KWARGS)
        self.assertEqual(result["state"], "NORMAL")
        self.assertEqual(result["sample_n"], 10)

    def test_input_order_does_not_matter_sorted_by_closed_at_ms(self):
        trades = [trade("0.3", i) for i in range(10)]
        shuffled = list(reversed(trades))
        ordered_result = MODULE.evaluate_strategy_health(trades, **DEFAULT_KWARGS)
        shuffled_result = MODULE.evaluate_strategy_health(shuffled, **DEFAULT_KWARGS)
        self.assertEqual(ordered_result, shuffled_result)


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class InputValidationTest(unittest.TestCase):
    def test_rejects_non_positive_lookback(self):
        with self.assertRaises(ValueError):
            MODULE.evaluate_strategy_health([], **{**DEFAULT_KWARGS, "lookback_trades": 0})

    def test_rejects_non_positive_min_sample(self):
        with self.assertRaises(ValueError):
            MODULE.evaluate_strategy_health([], **{**DEFAULT_KWARGS, "min_sample": 0})

    def test_rejects_non_positive_max_drawdown(self):
        with self.assertRaises(ValueError):
            MODULE.evaluate_strategy_health([], **{**DEFAULT_KWARGS, "max_drawdown_r": Decimal("0")})


if __name__ == "__main__":
    unittest.main()
