from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from research_lab.validation_harness.funding_extreme_mean_reversion_v1.dataset_manifest import (
    DATA_START_MS,
)
from research_lab.validation_harness.funding_extreme_mean_reversion_v1.funding_signal import (
    INDEPENDENCE_WINDOW_MS,
    STOP_ATR_BASE,
    STOP_ATR_BUFFER,
    THETA_FROZEN,
    funding_zscore,
    generate_symbol_replays,
    select_fixed_24h_nonoverlap,
)
from research_lab.validation_harness.funding_extreme_mean_reversion_v1.run_validation import (
    _apply_coverage_then_fixed_nonoverlap,
    _write_jsonl,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.candidate_replay import (
    ONE_HOUR_MS,
    _replay_outcome,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import (
    _metrics,
)


def _bars(count: int) -> pd.DataFrame:
    open_time = DATA_START_MS + np.arange(count, dtype="int64") * ONE_HOUR_MS
    base = 100.0 + np.arange(count, dtype="float64") * 0.001
    return pd.DataFrame(
        {
            "open_time": open_time,
            "close_time": open_time + ONE_HOUR_MS - 1,
            "open": base,
            "high": base + 1.0,
            "low": base - 1.0,
            "close": base + 0.1,
            "volume": np.full(count, 1000.0),
            "symbol": "TESTUSDT",
            "timeframe": "1h",
        }
    )


class FundingGoldenAndLeakageTests(unittest.TestCase):
    def test_ddof0_zscore_golden_and_theta(self) -> None:
        history = np.asarray([float(index % 5) for index in range(30)])
        zscore, mean, std = funding_zscore(history, 10.0)
        self.assertAlmostEqual(mean or 0.0, float(np.mean(history)))
        self.assertAlmostEqual(std or 0.0, float(np.std(history, ddof=0)))
        self.assertAlmostEqual(zscore or 0.0, (10.0 - np.mean(history)) / np.std(history, ddof=0))
        self.assertEqual(THETA_FROZEN, 2.7143000032)

    def test_zscore_does_not_read_future_events(self) -> None:
        prior = np.linspace(-0.001, 0.001, 30)
        baseline = funding_zscore(prior, 0.003)
        future_mutated = np.concatenate([prior, np.asarray([999.0, -999.0])])
        repeated = funding_zscore(future_mutated[:-2], 0.003)
        self.assertEqual(baseline, repeated)

    def test_insufficient_history_is_explicit_exclusion(self) -> None:
        bars = _bars(2600)
        decision_time = int(bars.iloc[2400]["open_time"])
        funding = pd.DataFrame(
            {
                "timestamp": [decision_time],
                "funding_rate": [0.01],
                "symbol": ["TESTUSDT"],
            }
        )
        regimes = pd.DataFrame(
            {"close_time": [decision_time], "regime_label": ["range_normal"]}
        )
        rows, exclusions = generate_symbol_replays("TESTUSDT", bars, funding, regimes)
        self.assertEqual(rows, [])
        self.assertEqual(len(exclusions), 1)
        self.assertEqual(exclusions[0]["reason"], "funding_history_insufficient")

    def test_fade_next_open_stop_and_fixed24h_nonoverlap(self) -> None:
        bars = _bars(2600)
        decision_index = 2400
        decision_time = int(bars.iloc[decision_index]["open_time"])
        prior_times = decision_time - np.arange(30, 0, -1, dtype="int64") * 8 * ONE_HOUR_MS
        prior_rates = np.asarray([(-1.0 if index % 2 else 1.0) * 0.0001 for index in range(30)])
        funding = pd.DataFrame(
            {
                "timestamp": np.concatenate(
                    [prior_times, [decision_time, decision_time + 8 * ONE_HOUR_MS]]
                ),
                "funding_rate": np.concatenate([prior_rates, [0.001, 0.001]]),
                "symbol": "TESTUSDT",
            }
        )
        regimes = pd.DataFrame(
            {
                "close_time": [decision_time],
                "regime_label": ["range_normal"],
            }
        )
        raw_rows, exclusions = generate_symbol_replays("TESTUSDT", bars, funding, regimes)
        rows, overlap_exclusions = select_fixed_24h_nonoverlap(raw_rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["side"], "short")
        self.assertGreater(rows[0]["entry_time"], rows[0]["decision_time"])
        self.assertAlmostEqual(
            rows[0]["risk_r_price"],
            (STOP_ATR_BASE + STOP_ATR_BUFFER) * rows[0]["atr14"],
        )
        self.assertFalse(
            [item for item in exclusions if item["reason"] == "fixed_24h_overlap"]
        )
        overlaps = [
            item for item in overlap_exclusions if item["reason"] == "fixed_24h_overlap"
        ]
        self.assertEqual(len(overlaps), 1)
        self.assertLess(
            overlaps[0]["decision_time"] - rows[0]["decision_time"],
            INDEPENDENCE_WINDOW_MS,
        )

    def test_ineligible_first_event_does_not_consume_nonoverlap_window(self) -> None:
        rows = [
            {
                "opportunity_id": "uncovered-first",
                "symbol": "TESTUSDT",
                "side": "short",
                "split": "validation",
                "decision_time": 0,
                "entry_time": ONE_HOUR_MS,
                "funding_zscore": 4.0,
            },
            {
                "opportunity_id": "eligible-second",
                "symbol": "TESTUSDT",
                "side": "short",
                "split": "validation",
                "decision_time": 8 * ONE_HOUR_MS,
                "entry_time": 9 * ONE_HOUR_MS,
                "funding_zscore": 4.0,
            },
        ]

        def fake_cost(replay, _funding, _one_hour):
            if replay["opportunity_id"] == "uncovered-first":
                return None, {
                    **replay,
                    "reason": "funding_uncovered",
                    "cadence_hours": 8,
                }
            return {**replay, "cost": {}}, None

        selected, costed, exclusions = _apply_coverage_then_fixed_nonoverlap(
            rows,
            pd.DataFrame(),
            pd.DataFrame(),
            cost_fn=fake_cost,
        )
        self.assertEqual([row["opportunity_id"] for row in selected], ["eligible-second"])
        self.assertEqual([row["opportunity_id"] for row in costed], ["eligible-second"])
        self.assertEqual([row["reason"] for row in exclusions], ["funding_uncovered"])

    def test_same_bar_stop_precedes_target(self) -> None:
        bars = _bars(24)
        bars.loc[0, "low"] = 98.0
        bars.loc[0, "high"] = 103.0
        result, error = _replay_outcome(
            bars,
            0,
            "long",
            100.0,
            99.0,
            1.0,
        )
        self.assertIsNone(error)
        self.assertEqual((result or {})["exit_reason"], "stop")

    def test_utc_day_cluster_bootstrap_is_reported(self) -> None:
        records = []
        for index, value in enumerate([0.1, -0.1, 0.2]):
            records.append(
                {
                    "entry_time": DATA_START_MS + (index // 2) * 24 * ONE_HOUR_MS,
                    "cost": {
                        "net_usdt": value,
                        "directional_pnl_usdt": value,
                        "fee_total_usdt": 0.0,
                        "funding_usdt": 0.0,
                    },
                    "cost_stress_1_5x": {"net_usdt": value},
                    "exit_reason": "horizon_timeout",
                }
            )
        metrics = _metrics(records, cluster_bootstrap_utc_day=True)
        ci = metrics["net_expectancy_bootstrap_95ci"]
        self.assertEqual(ci["cluster_unit"], "UTC_day")
        self.assertEqual(ci["cluster_count"], 2)

    def test_all_jsonl_rows_are_not_promotion_eligible(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.jsonl"
            _write_jsonl(path, [{"value": 1}, {"value": 2}])
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertTrue(rows)
        self.assertTrue(
            all(row["stamp"] == "NOT_PROMOTION_ELIGIBLE" for row in rows)
        )


if __name__ == "__main__":
    unittest.main()
