from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.cost_horizon_adapter import (
    apply_cost_model,
    funding_coverage,
    verify_frozen_cost_contract,
)
from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    load_open_interest,
)
from research_lab.validation_harness.alpha_discovery_v1.feature_panel import (
    RANK_FEATURES,
    build_cross_section_panel,
    build_symbol_features,
)
from research_lab.validation_harness.alpha_discovery_v1.independence_grid import (
    is_on_independence_grid,
    thin_to_independence_grid,
)
from research_lab.validation_harness.alpha_discovery_v1.label_panel import (
    _path_diagnostics,
    generate_raw_replays,
)
from research_lab.validation_harness.alpha_discovery_v1.metrics_core import (
    benjamini_hochberg,
    concentration,
    economic_metrics,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.cost_model import (
    apply_cost_model as apply_frozen_cost_model,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import (
    _concentration as frozen_concentration,
    _metrics as frozen_metrics,
)


HOUR = 3_600_000


def bars(
    count: int,
    step_ms: int,
    *,
    start_ms: int = 0,
    symbol: str = "TESTUSDT",
) -> pd.DataFrame:
    index = np.arange(count, dtype="float64")
    open_time = start_ms + np.arange(count, dtype="int64") * step_ms
    base = 100.0 + index * 0.1 + np.sin(index / 4.0)
    return pd.DataFrame(
        {
            "open_time": open_time,
            "open": base,
            "high": base + 1.0,
            "low": base - 1.0,
            "close": base + 0.2,
            "volume": 1000.0 + index,
            "close_time": open_time + step_ms - 1,
            "quote_volume": (1000.0 + index) * base,
            "trade_count": 100.0 + index,
            "taker_buy_quote": (1000.0 + index) * base * 0.55,
            "symbol": symbol,
            "timeframe": "1h",
        }
    )


def funding_frame() -> pd.DataFrame:
    timestamps = np.arange(0, 72 * HOUR, 8 * HOUR, dtype="int64")
    return pd.DataFrame(
        {
            "timestamp": timestamps,
            "funding_rate": np.full(len(timestamps), 0.0001),
            "symbol": "TESTUSDT",
        }
    )


class Stage0GoldenAndLeakageTests(unittest.TestCase):
    def test_explicit_bounds_reject_forward_reserve(self) -> None:
        with self.assertRaises(ValueError):
            ExplicitBounds(0, 1_900_000_000_000)

    def test_oi_dedupe_is_deterministic_keep_last(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = (
                root
                / "open_interest"
                / "symbol=TESTUSDT"
                / "year=1970"
                / "month=01"
            )
            path.mkdir(parents=True)
            pd.DataFrame(
                {
                    "timestamp": [1000, 1000, 2000],
                    "open_interest": [10.0, 11.0, 12.0],
                    "symbol": ["TESTUSDT"] * 3,
                }
            ).to_parquet(path / "data.parquet", index=False)
            loaded = load_open_interest(
                root,
                "TESTUSDT",
                ExplicitBounds(0, 3000),
            )
            self.assertEqual(loaded.duplicate_rows, 1)
            self.assertEqual(len(loaded.frame), 2)
            self.assertEqual(float(loaded.frame.iloc[0]["open_interest"]), 11.0)

    def test_label_entry_and_four_bar_exit_are_strict(self) -> None:
        frame = bars(40, HOUR)
        replays, exclusions = generate_raw_replays(
            "TESTUSDT",
            "1h",
            frame,
            membership_start_ms=0,
        )
        self.assertFalse(exclusions)
        first = replays[0]
        self.assertGreater(first["entry_time"], first["decision_time"])
        self.assertEqual(first["holding_bars"], 4)
        self.assertEqual(first["exit_time"] - first["entry_time"], 4 * HOUR - 1)

    def test_stop_first_diagnostic_ignores_post_stop_mfe(self) -> None:
        path = pd.DataFrame(
            {
                "high": [101.0, 120.0, 130.0, 140.0],
                "low": [98.0, 99.0, 99.0, 99.0],
                "close": [99.0, 115.0, 125.0, 135.0],
            }
        )
        result = _path_diagnostics(
            path,
            "long",
            entry_price=100.0,
            stop_price=99.0,
            risk_price=1.0,
        )
        self.assertTrue(result["overlay_stop_hit"])
        self.assertEqual(result["overlay_stop_bar"], 1)
        self.assertEqual(result["mfe_r"], 0.0)
        self.assertIsNone(result["first_passage_bar"]["0.5"])

    def test_appending_future_bars_cannot_change_prior_features(self) -> None:
        original = bars(100, HOUR)
        extended = bars(110, HOUR)
        before = build_symbol_features(
            "TESTUSDT",
            "1h",
            original,
            original,
            pd.DataFrame(),
            pd.DataFrame(),
            0,
        )
        after = build_symbol_features(
            "TESTUSDT",
            "1h",
            extended,
            extended,
            pd.DataFrame(),
            pd.DataFrame(),
            0,
        )
        columns = [
            "decision_time",
            "return_24",
            "quote_volume_z48",
            "taker_imbalance_change",
            "btc_beta60",
        ]
        pd.testing.assert_frame_equal(
            before[columns].reset_index(drop=True),
            after.iloc[: len(before)][columns].reset_index(drop=True),
        )

    def test_appending_future_oi_and_funding_cannot_change_prior_features(self) -> None:
        frame = bars(100, HOUR)
        old_oi_times = np.arange(0, 100 * HOUR, 15 * 60 * 1000, dtype="int64")
        old_oi = pd.DataFrame(
            {
                "timestamp": old_oi_times,
                "open_interest": 1000.0 + np.arange(len(old_oi_times)),
                "symbol": "TESTUSDT",
            }
        )
        future_oi_times = np.arange(
            100 * HOUR,
            110 * HOUR,
            15 * 60 * 1000,
            dtype="int64",
        )
        future_oi = pd.concat(
            [
                old_oi,
                pd.DataFrame(
                    {
                        "timestamp": future_oi_times,
                        "open_interest": 2000.0 + np.arange(len(future_oi_times)),
                        "symbol": "TESTUSDT",
                    }
                ),
            ],
            ignore_index=True,
        )
        old_funding = funding_frame()
        future_funding = pd.concat(
            [
                old_funding,
                pd.DataFrame(
                    {
                        "timestamp": [80 * HOUR, 88 * HOUR, 96 * HOUR, 104 * HOUR],
                        "funding_rate": [0.01, 0.02, 0.03, 0.04],
                        "symbol": "TESTUSDT",
                    }
                ),
            ],
            ignore_index=True,
        )
        before = build_symbol_features(
            "TESTUSDT",
            "1h",
            frame,
            frame,
            old_oi,
            old_funding,
            0,
        )
        after = build_symbol_features(
            "TESTUSDT",
            "1h",
            frame,
            frame,
            future_oi,
            future_funding,
            0,
        )
        cutoff = int(old_funding["timestamp"].max())
        columns = ["decision_time", "oi_change_6h_z30", "funding_z30"]
        pd.testing.assert_frame_equal(
            before.loc[before["decision_time"] <= cutoff, columns].reset_index(
                drop=True
            ),
            after.loc[after["decision_time"] <= cutoff, columns].reset_index(
                drop=True
            ),
        )

    def test_cross_section_requires_fifty_symbols(self) -> None:
        template = {
            "decision_time": 1000,
            "membership_eligible": True,
            "regular_24": True,
            "return_12": 0.1,
            "log_return_1": 0.01,
            "distance_ema50": 0.02,
            "quote_volume": 1000.0,
            "new_high_24": False,
            "new_low_24": False,
        }
        frames = {}
        for index in range(49):
            row = {
                **template,
                "symbol": f"S{index}USDT",
                **{feature: float(index) for feature in RANK_FEATURES},
            }
            frames[str(index)] = pd.DataFrame([row])
        panel, _, exclusions = build_cross_section_panel(frames)
        self.assertTrue(panel.empty)
        self.assertEqual(exclusions[0]["reason"], "universe_capacity_insufficient")
        row = {
            **template,
            "symbol": "S49USDT",
            **{feature: 49.0 for feature in RANK_FEATURES},
        }
        frames["49"] = pd.DataFrame([row])
        panel, breadth, exclusions = build_cross_section_panel(frames)
        self.assertEqual(panel["symbol"].nunique(), 50)
        self.assertEqual(int(breadth.iloc[0]["symbols"]), 50)
        self.assertFalse(exclusions)

    def test_horizon_coverage_ignores_events_after_exit(self) -> None:
        funding = funding_frame()
        short = funding_coverage(funding, 36 * HOUR, 38 * HOUR)
        self.assertTrue(short["covered"])
        self.assertEqual(short["expected_timestamps"], [])
        covered = funding_coverage(funding, 36 * HOUR, 44 * HOUR)
        self.assertTrue(covered["covered"])
        self.assertEqual(covered["expected_timestamps"], [40 * HOUR])

    def test_cost_adapter_matches_frozen_model_at_24h(self) -> None:
        funding = funding_frame()
        one_hour = bars(72, HOUR)
        replay = {
            "opportunity_id": "golden",
            "symbol": "TESTUSDT",
            "side": "long",
            "timeframe": "1h",
            "split": "validation",
            "decision_time": 35 * HOUR + HOUR - 1,
            "entry_time": 36 * HOUR,
            "exit_time": 60 * HOUR,
            "entry_ref_price": 100.0,
            "exit_ref_price": 103.0,
        }
        adapted, adapted_error = apply_cost_model(replay, funding, one_hour)
        frozen, frozen_error = apply_frozen_cost_model(replay, funding, one_hour)
        self.assertIsNone(adapted_error)
        self.assertIsNone(frozen_error)
        assert adapted is not None and frozen is not None
        for key in (
            "directional_pnl_usdt",
            "fee_total_usdt",
            "funding_usdt",
            "net_usdt",
        ):
            self.assertAlmostEqual(adapted["cost"][key], frozen["cost"][key])

    def test_cost_adapter_short_and_stress_match_frozen_model(self) -> None:
        funding = funding_frame()
        one_hour = bars(72, HOUR)
        replay = {
            "opportunity_id": "golden-short",
            "symbol": "TESTUSDT",
            "side": "short",
            "timeframe": "1h",
            "split": "validation",
            "decision_time": 35 * HOUR + HOUR - 1,
            "entry_time": 36 * HOUR,
            "exit_time": 60 * HOUR,
            "entry_ref_price": 100.0,
            "exit_ref_price": 97.0,
        }
        adapted, adapted_error = apply_cost_model(replay, funding, one_hour)
        frozen, frozen_error = apply_frozen_cost_model(replay, funding, one_hour)
        self.assertIsNone(adapted_error)
        self.assertIsNone(frozen_error)
        assert adapted is not None and frozen is not None
        for result_key in ("cost", "cost_stress_1_5x"):
            for key in (
                "directional_pnl_usdt",
                "fee_total_usdt",
                "funding_usdt",
                "net_usdt",
            ):
                self.assertAlmostEqual(
                    adapted[result_key][key],
                    frozen[result_key][key],
                )

    def test_outcome_gap_is_explicit(self) -> None:
        frame = bars(40, HOUR).drop(index=20).reset_index(drop=True)
        _, exclusions = generate_raw_replays(
            "TESTUSDT",
            "1h",
            frame,
            membership_start_ms=0,
        )
        self.assertIn(
            "outcome_path_gap",
            {item["reason"] for item in exclusions},
        )

    def test_independence_grid_uses_holding_interval(self) -> None:
        self.assertTrue(is_on_independence_grid(4 * HOUR - 1, "1h"))
        self.assertFalse(is_on_independence_grid(5 * HOUR - 1, "1h"))
        rows = [
            {"decision_time": 4 * HOUR - 1},
            {"decision_time": 5 * HOUR - 1},
            {"decision_time": 8 * HOUR - 1},
        ]
        self.assertEqual(len(thin_to_independence_grid(rows, "1h")), 2)

    def test_metrics_match_frozen_primitives(self) -> None:
        records = []
        for index, net in enumerate((0.1, -0.05, 0.2, -0.1)):
            records.append(
                {
                    "symbol": f"S{index % 2}",
                    "decision_time": index * 86_400_000,
                    "entry_time": index * 86_400_000,
                    "market_regime": "up_normal",
                    "exit_reason": "horizon",
                    "utc_day": str(index),
                    "utc_week": "w1",
                    "cost": {
                        "net_usdt": net,
                        "directional_pnl_usdt": net + 0.01,
                        "fee_total_usdt": 0.01,
                        "funding_usdt": 0.0,
                    },
                    "cost_stress_1_5x": {"net_usdt": net - 0.005},
                }
            )
        current = economic_metrics(records)
        frozen = frozen_metrics(records)
        for key in (
            "n",
            "net_sum_normalized_usdt",
            "net_expectancy_per_1usdt_notional",
            "gross_sum_normalized_usdt",
            "fee_sum_normalized_usdt",
            "funding_sum_normalized_usdt",
            "profit_factor",
            "cost_stress_1_5x_expectancy",
            "win_rate",
        ):
            self.assertEqual(current[key], frozen[key])
        current_concentration = concentration(records)["symbol"]
        reference_concentration = frozen_concentration(records)["symbol"]
        self.assertEqual(set(current_concentration), set(reference_concentration))
        for symbol in current_concentration:
            self.assertAlmostEqual(
                current_concentration[symbol],
                reference_concentration[symbol],
            )

    def test_bh_adjustment_is_monotonic(self) -> None:
        adjusted = benjamini_hochberg(
            {"a": 0.001, "b": 0.02, "c": 0.04, "d": 0.5}
        )
        self.assertLessEqual(adjusted["a"], adjusted["b"])
        self.assertLessEqual(adjusted["b"], adjusted["c"])
        self.assertLessEqual(adjusted["c"], adjusted["d"])
        self.assertTrue(all(0 <= value <= 1 for value in adjusted.values()))

    def test_frozen_cost_contract_hash(self) -> None:
        root = Path(__file__).resolve().parents[4]
        result = verify_frozen_cost_contract(root)
        self.assertEqual(result["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
