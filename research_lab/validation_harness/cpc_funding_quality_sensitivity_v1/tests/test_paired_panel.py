from __future__ import annotations

import ast
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from research_lab.validation_harness.cpc_funding_quality_sensitivity_v1.paired_panel import (
    annotate_symbol_frame_with_funding_quality,
    build_funding_quality_observations,
    select_paired_panel,
)
from research_lab.validation_harness.cpc_funding_quality_sensitivity_v1.run_paired_replay import (
    _assert_safe_output,
)


def _load_exact_v1_selectors():
    source = (
        Path(__file__).resolve().parents[2]
        / "generic_runner/strategies/coordinated_participation_plugin.py"
    )
    tree = ast.parse(source.read_text(encoding="utf-8"))
    names = {"_source_continuity", "_eligible_panel", "_top1_then_cooldown"}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    namespace = {"pd": pd, "np": np, "COOLDOWN_MS": 24 * 3_600_000, "Any": object}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
    return namespace["_eligible_panel"], namespace["_top1_then_cooldown"]


V1_ELIGIBLE, V1_TOP1 = _load_exact_v1_selectors()


def row(symbol: str, decision_time: int, score: float, *, quality: str = "OK") -> dict:
    value = np.nan if quality == "NO_VARIATION" else 0.0
    return {
        "symbol": symbol,
        "decision_time": decision_time,
        "multi_horizon_momentum_rank": score,
        "relative_btc_12_rank": score,
        "relative_universe_12_rank": score,
        "taker_imbalance_rank": score,
        "taker_imbalance_change_rank": score,
        "quote_volume_log_rank": score,
        "quote_volume_z48_rank": score,
        "trade_count_z48_rank": score,
        "oi_change_6h": 0.1,
        "oi_change_6h_z30_rank": score,
        "funding_z30": value,
        "funding_quality": quality,
        "funding_decision_signal": 0.0 if quality == "NO_VARIATION" else value,
        "funding_absolute_rate": 0.01 if quality == "NO_VARIATION" else 0.00005,
        "atr14": 1.0,
        "regular_25": True,
        "btc_regular_13": True,
        "btc_exact_bar": True,
        "regular_49": True,
        "regular_5": True,
        "oi_regular_6h": True,
        "quote_volume": 100.0,
        "oi_asof_age_ms": 0,
        "funding_asof_age_ms": 0,
    }


class PairedPanelTests(unittest.TestCase):
    def select(self, panel: pd.DataFrame) -> dict:
        return select_paired_panel(
            panel,
            eligible_selector=V1_ELIGIBLE,
            top1_selector=V1_TOP1,
        )

    def test_baseline_is_exact_v1_and_treatment_displaces_only_for_no_variation(self) -> None:
        panel = pd.DataFrame([
            row("AAAUSDT", 1, 0.80),
            row("BBBUSDT", 1, 0.90, quality="NO_VARIATION"),
        ])
        before = panel.copy(deep=True)
        result = self.select(panel)
        self.assertEqual(result["baseline_selected"]["symbol"].tolist(), ["AAAUSDT"])
        self.assertEqual(result["treatment_selected"]["symbol"].tolist(), ["BBBUSDT"])
        self.assertEqual(result["lineage"]["counts"]["DISPLACED"], 1)
        self.assertTrue(panel.equals(before))

    def test_lineage_reports_unchanged_added_removed_and_cooldown_cascade(self) -> None:
        hour = 3_600_000
        panel = pd.DataFrame([
            row("KEEPUSDT", 0, 0.90),
            row("ADDUSDT", 30 * hour, 0.90, quality="NO_VARIATION"),
            row("CHAINUSDT", 60 * hour, 0.90, quality="NO_VARIATION"),
            row("CHAINUSDT", 61 * hour, 0.90),
        ])
        result = self.select(panel)
        self.assertEqual(result["lineage"]["counts"], {
            "UNCHANGED": 1,
            "ADDED": 2,
            "DISPLACED": 0,
            "REMOVED": 1,
        })

    def test_missing_quality_never_becomes_neutral(self) -> None:
        panel = pd.DataFrame([row("MISSUSDT", 1, 0.90, quality="NO_VARIATION")])
        panel.loc[0, "funding_quality"] = "MISSING"
        panel.loc[0, "funding_decision_signal"] = np.nan
        result = self.select(panel)
        self.assertTrue(result["baseline_selected"].empty)
        self.assertTrue(result["treatment_selected"].empty)

    def test_invalid_no_variation_signal_is_rejected(self) -> None:
        panel = pd.DataFrame([row("BADUSDT", 1, 0.90, quality="NO_VARIATION")])
        panel.loc[0, "funding_decision_signal"] = 1.0
        with self.assertRaisesRegex(ValueError, "must carry"):
            self.select(panel)

    def test_quality_observations_are_strictly_prior_and_absolute_is_telemetry(self) -> None:
        funding = pd.DataFrame({
            "timestamp": list(range(31)),
            "funding_rate": [0.01] * 31,
        })
        quality = build_funding_quality_observations(funding)
        self.assertEqual(quality.iloc[19]["funding_quality"], "INSUFFICIENT_HISTORY")
        self.assertEqual(quality.iloc[20]["funding_quality"], "NO_VARIATION")
        self.assertEqual(quality.iloc[20]["funding_decision_signal"], 0.0)
        self.assertEqual(quality.iloc[20]["funding_absolute_rate"], 0.01)

    def test_annotation_uses_the_exact_v1_asof_timestamp(self) -> None:
        funding = pd.DataFrame({
            "timestamp": list(range(31)),
            "funding_rate": [0.00005] * 31,
        })
        frame = pd.DataFrame({
            "funding_asof_timestamp": [19.0, 20.0, np.nan],
            "funding_z30": [np.nan, np.nan, np.nan],
        })
        result = annotate_symbol_frame_with_funding_quality(frame, funding)
        self.assertEqual(result["funding_quality"].tolist(), [
            "INSUFFICIENT_HISTORY", "NO_VARIATION", "MISSING"
        ])

    def test_output_path_must_be_new_and_inside_experiment_namespace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            allowed = (
                root / "research_lab/validation_harness/"
                "cpc_funding_quality_sensitivity_v1/outputs/run_1"
            )
            _assert_safe_output(root, allowed)
            allowed.mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError, "already exists"):
                _assert_safe_output(root, allowed)
            with self.assertRaisesRegex(RuntimeError, "experiment outputs"):
                _assert_safe_output(root, root / "elsewhere/run_1")


if __name__ == "__main__":
    unittest.main()
