from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from research_lab.validation_harness.funding_extreme_mean_reversion_v1.run_validation import (
    _write_jsonl,
)
from research_lab.validation_harness.oi_positioning_fade_v1.dataset_manifest import (
    VALIDATION_START_MS,
)
from research_lab.validation_harness.oi_positioning_fade_v1.oi_signal import (
    MAX_ASOF_AGE_MS,
    THETA_FROZEN,
    compute_oi_features,
    frozen_fade_side,
    frozen_theta_from_train,
    select_fixed_24h_nonoverlap,
)
from research_lab.validation_harness.oi_positioning_fade_v1.run_validation import (
    _apply_coverage_then_fixed_nonoverlap,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.candidate_replay import (
    ONE_HOUR_MS,
    _replay_outcome,
)


def _bars(count: int, start: int = VALIDATION_START_MS - 2400 * ONE_HOUR_MS) -> pd.DataFrame:
    open_time = start + np.arange(count, dtype="int64") * ONE_HOUR_MS
    base = 100.0 + np.arange(count, dtype="float64") * 0.01
    return pd.DataFrame(
        {
            "open_time": open_time,
            "close_time": open_time + ONE_HOUR_MS - 1,
            "open": base,
            "high": base + 0.5,
            "low": base - 0.5,
            "close": base + 0.1,
            "volume": np.full(count, 1000.0),
            "symbol": "TESTUSDT",
            "timeframe": "1h",
        }
    )


def _hourly_oi(bars: pd.DataFrame) -> pd.DataFrame:
    index = np.arange(len(bars), dtype="float64")
    log_oi = 10.0 + 0.0002 * index + 0.001 * np.sin(index / 3.0)
    return pd.DataFrame(
        {
            "timestamp": bars["close_time"].to_numpy(dtype="int64") - 899_999,
            "open_interest": np.exp(log_oi),
            "symbol": "TESTUSDT",
        }
    )


class OIGoldenAndLeakageTests(unittest.TestCase):
    def test_asof_uses_latest_period_end_not_future(self) -> None:
        bars = _bars(50)
        oi = _hourly_oi(bars)
        baseline = compute_oi_features(bars, oi)
        target = 40
        future = pd.DataFrame(
            {
                "timestamp": [
                    int(bars.iloc[target]["close_time"]) + 1,
                    int(bars.iloc[target]["close_time"]) + 900_000,
                ],
                "open_interest": [1e99, 1e-99],
                "symbol": ["TESTUSDT", "TESTUSDT"],
            }
        )
        mutated = compute_oi_features(bars, pd.concat([oi, future], ignore_index=True))
        self.assertEqual(
            float(baseline.iloc[target]["oi"]),
            float(mutated.iloc[target]["oi"]),
        )
        self.assertEqual(
            float(baseline.iloc[target]["oi_zscore"]),
            float(mutated.iloc[target]["oi_zscore"]),
        )

    def test_asof_30m_boundary_is_inclusive(self) -> None:
        bars = _bars(2)
        decision = int(bars.iloc[0]["close_time"])
        oi = pd.DataFrame(
            {
                "timestamp": [decision - MAX_ASOF_AGE_MS],
                "open_interest": [1000.0],
                "symbol": ["TESTUSDT"],
            }
        )
        at_boundary = compute_oi_features(bars.iloc[:1], oi)
        self.assertTrue(bool(at_boundary.iloc[0]["oi_covered"]))
        stale = oi.copy()
        stale.loc[0, "timestamp"] -= 1
        beyond = compute_oi_features(bars.iloc[:1], stale)
        self.assertFalse(bool(beyond.iloc[0]["oi_covered"]))

    def test_ddof0_prior_only_zscore(self) -> None:
        bars = _bars(80)
        oi = _hourly_oi(bars)
        features = compute_oi_features(bars, oi)
        index = 50
        doi = features["doi"].iloc[index - 30 : index].to_numpy(dtype="float64")
        expected = (
            float(features.iloc[index]["doi"]) - float(np.mean(doi))
        ) / float(np.std(doi, ddof=0))
        self.assertAlmostEqual(float(features.iloc[index]["oi_zscore"]), expected)

    def test_pooled_global_theta_golden(self) -> None:
        self.assertEqual(THETA_FROZEN, 2.6848500828)
        values = [0.0] * 95 + [THETA_FROZEN]
        self.assertNotEqual(frozen_theta_from_train(values), THETA_FROZEN)
        synthetic = np.linspace(0.0, 10.0, 101).tolist()
        expected = round(
            float(np.quantile(synthetic, 0.95, method="linear")), 10
        )
        self.assertEqual(frozen_theta_from_train(synthetic), expected)

    def test_direction_is_frozen_price_sign_fade(self) -> None:
        self.assertEqual(frozen_fade_side(0.01), "short")
        self.assertEqual(frozen_fade_side(-0.01), "long")
        self.assertIsNone(frozen_fade_side(0.0))

    def test_fixed24h_nonoverlap_is_per_symbol_worker_and_split(self) -> None:
        rows = [
            {
                "opportunity_id": "a",
                "symbol": "TESTUSDT",
                "side": "short",
                "split": "validation",
                "decision_time": 0,
                "oi_zscore": 3.0,
            },
            {
                "opportunity_id": "b",
                "symbol": "TESTUSDT",
                "side": "short",
                "split": "validation",
                "decision_time": 23 * ONE_HOUR_MS,
                "oi_zscore": 4.0,
            },
            {
                "opportunity_id": "c",
                "symbol": "TESTUSDT",
                "side": "long",
                "split": "validation",
                "decision_time": 24 * ONE_HOUR_MS,
                "oi_zscore": -3.0,
            },
        ]
        selected, excluded = select_fixed_24h_nonoverlap(rows)
        self.assertEqual([row["opportunity_id"] for row in selected], ["a", "c"])
        self.assertEqual([row["opportunity_id"] for row in excluded], ["b"])

    def test_uncovered_first_event_does_not_consume_window(self) -> None:
        rows = [
            {
                "opportunity_id": "uncovered",
                "symbol": "TESTUSDT",
                "side": "short",
                "split": "validation",
                "decision_time": 0,
                "entry_time": ONE_HOUR_MS,
                "oi_zscore": 3.0,
            },
            {
                "opportunity_id": "eligible",
                "symbol": "TESTUSDT",
                "side": "short",
                "split": "validation",
                "decision_time": 8 * ONE_HOUR_MS,
                "entry_time": 9 * ONE_HOUR_MS,
                "oi_zscore": 3.1,
            },
        ]

        def fake_cost(replay, _funding, _one_hour):
            if replay["opportunity_id"] == "uncovered":
                return None, {**replay, "reason": "funding_uncovered"}
            return {**replay, "cost": {}}, None

        selected, costed, exclusions = _apply_coverage_then_fixed_nonoverlap(
            rows,
            pd.DataFrame(),
            pd.DataFrame(),
            cost_fn=fake_cost,
        )
        self.assertEqual([row["opportunity_id"] for row in selected], ["eligible"])
        self.assertEqual([row["opportunity_id"] for row in costed], ["eligible"])
        self.assertEqual([row["reason"] for row in exclusions], ["funding_uncovered"])

    def test_same_bar_stop_precedes_target(self) -> None:
        bars = _bars(24)
        bars.loc[0, "low"] = 98.0
        bars.loc[0, "high"] = 103.0
        result, error = _replay_outcome(bars, 0, "long", 100.0, 99.0, 1.0)
        self.assertIsNone(error)
        self.assertEqual((result or {})["exit_reason"], "stop")

    def test_jsonl_rows_are_not_promotion_eligible(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.jsonl"
            _write_jsonl(path, [{"value": 1}, {"value": 2}])
            rows = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
            ]
        self.assertTrue(rows)
        self.assertTrue(
            all(row["stamp"] == "NOT_PROMOTION_ELIGIBLE" for row in rows)
        )


if __name__ == "__main__":
    unittest.main()
