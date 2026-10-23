from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from research_lab.validation_harness.trend_continuation_pullback_v1.candidate_replay import (
    _replay_outcome,
    prepare_1h,
    prepare_direction_4h,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.cost_model import (
    apply_cost_model,
    funding_coverage,
    last_closed_price,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.regime_labeler import (
    apply_regime_labels,
    compute_regime_features,
    fit_train_thresholds,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.run_validation import (
    _write_jsonl,
)


HOUR = 3_600_000


def _bars(count: int, step: int, start: int = 0, base: float = 100.0) -> pd.DataFrame:
    rows = []
    for index in range(count):
        open_time = start + index * step
        close = base + index * 0.1
        rows.append(
            {
                "open_time": open_time,
                "close_time": open_time + step - 1,
                "open": close - 0.02,
                "high": close + 0.20,
                "low": close - 0.20,
                "close": close,
                "volume": 1000.0,
                "symbol": "TESTUSDT",
                "timeframe": "1h" if step == HOUR else "4h",
            }
        )
    return pd.DataFrame(rows)


class GoldenAndLeakageTests(unittest.TestCase):
    def test_same_bar_stop_is_first(self) -> None:
        bars = _bars(24, HOUR, base=100.0)
        bars.loc[0, "low"] = 98.0
        bars.loc[0, "high"] = 103.0
        result, error = _replay_outcome(
            bars,
            0,
            "long",
            entry_price=100.0,
            stop_price=99.0,
            risk_r=1.0,
        )
        self.assertIsNone(error)
        self.assertEqual(result["exit_reason"], "stop")

    def test_mfe_mae_stop_at_trade_exit(self) -> None:
        bars = _bars(24, HOUR, base=100.0)
        bars.loc[0, ["low", "high"]] = [98.0, 100.5]
        bars.loc[1:, "high"] = 150.0
        result, error = _replay_outcome(
            bars,
            0,
            "long",
            100.0,
            99.0,
            1.0,
        )
        self.assertIsNone(error)
        self.assertEqual(result["exit_reason"], "stop")
        self.assertEqual(result["exit_bar_offset"], 1)
        self.assertAlmostEqual(result["mfe_r"], 0.0)
        self.assertAlmostEqual(result["mae_r"], -1.0)
        self.assertAlmostEqual(result["mfe_giveback_r"], 1.0)
        self.assertEqual(result["exit_bar_offset"], 1)

    def test_mark_proxy_uses_last_closed_bar(self) -> None:
        bars = _bars(4, HOUR, start=0)
        event_time = 2 * HOUR
        selected = last_closed_price(bars, event_time)
        self.assertEqual(selected, float(bars.iloc[1]["close"]))

    def test_pit_cadence_detects_missing_4h_event(self) -> None:
        timestamps = np.arange(0, 30 * 4 * HOUR, 4 * HOUR, dtype="int64")
        entry = int(timestamps[20])
        future_missing = int(timestamps[22])
        kept = timestamps[timestamps != future_missing]
        funding = pd.DataFrame(
            {"timestamp": kept, "funding_rate": np.full(len(kept), 0.0001), "symbol": "TESTUSDT"}
        )
        coverage = funding_coverage(funding, entry)
        self.assertEqual(coverage["cadence_hours"], 4)
        self.assertFalse(coverage["covered"])
        self.assertIn(future_missing, coverage["missing_timestamps"])

    def test_cost_model_golden_long(self) -> None:
        start = 100 * HOUR
        bars = _bars(48, HOUR, start=start, base=100.0)
        entry_time = start + 8 * HOUR
        exit_time = start + 20 * HOUR - 1
        history = np.arange(-80 * HOUR, 160 * HOUR, 8 * HOUR, dtype="int64")
        funding = pd.DataFrame(
            {"timestamp": history, "funding_rate": np.full(len(history), 0.0001), "symbol": "TESTUSDT"}
        )
        replay = {
            "opportunity_id": "golden",
            "strategy_id": "trend_continuation_pullback_v1",
            "symbol": "TESTUSDT",
            "side": "long",
            "split": "validation",
            "decision_time": entry_time - 1,
            "entry_time": entry_time,
            "entry_ref_price": 100.0,
            "exit_ref_price": 102.0,
            "exit_time": exit_time,
            "exit_reason": "target_2R",
            "market_regime": "up_normal",
            "mfe_r": 2.0,
            "mae_r": -0.5,
            "mfe_giveback_r": 0.0,
            "first_passage_bar": {"0.5": 1, "1.0": 2, "2.0": 3, "3.0": None},
        }
        result, exclusion = apply_cost_model(replay, funding, bars)
        self.assertIsNone(exclusion)
        self.assertIsNotNone(result)
        self.assertLess(result["cost"]["entry_fill"], 100.1)
        self.assertLess(result["cost"]["exit_fill"], 102.0)
        self.assertLess(result["cost_stress_1_5x"]["net_usdt"], result["cost"]["net_usdt"])

    def test_feature_prefix_does_not_change_when_future_changes(self) -> None:
        one_hour = _bars(120, HOUR)
        base = prepare_1h(one_hour)
        changed = one_hour.copy()
        changed.loc[100:, ["open", "high", "low", "close"]] *= 10.0
        second = prepare_1h(changed)
        pd.testing.assert_series_equal(base.loc[:99, "atr14"], second.loc[:99, "atr14"])

        four_hour = _bars(120, 4 * HOUR)
        first_context = prepare_direction_4h(four_hour)
        changed_context = four_hour.copy()
        changed_context.loc[100:, ["open", "high", "low", "close"]] *= 10.0
        second_context = prepare_direction_4h(changed_context)
        pd.testing.assert_series_equal(
            first_context.loc[:99, "ema_slope_6"],
            second_context.loc[:99, "ema_slope_6"],
        )

    def test_jsonl_outputs_are_not_promotion_eligible(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rows.jsonl"
            _write_jsonl(path, [{"symbol": "TESTUSDT"}])
            row = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(row["stamp"], "NOT_PROMOTION_ELIGIBLE")

    def test_regime_thresholds_are_train_only(self) -> None:
        start = 1_770_768_000_000  # 2026-02-11T00:00:00Z
        frame = _bars(900, 4 * HOUR, start=start, base=100.0)
        frame["close"] += np.sin(np.arange(len(frame)) / 5.0)
        features = compute_regime_features(frame)
        first = fit_train_thresholds(features, "code", "commit")
        changed = frame.copy()
        train_end = 1_779_235_200_000  # 2026-05-20T00:00:00Z
        changed.loc[changed["close_time"] >= train_end, "close"] *= 20.0
        second = fit_train_thresholds(compute_regime_features(changed), "code", "commit")
        for key in ("theta_up", "theta_down", "train_tercile_33", "train_tercile_67"):
            self.assertEqual(first[key], second[key])
        labels = apply_regime_labels(features, first)
        self.assertTrue((labels.loc[:54, "regime_label"] == "warmup_undefined").all())


if __name__ == "__main__":
    unittest.main()
