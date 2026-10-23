from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.validation_harness.simple_indicator_benchmark_lab.engine_b3 import (
    PRIMARY_VARIANT,
    compute_rsr_event_frame,
    replay_campaign,
    replay_symbol,
)


def feature_frame(n: int = 220) -> pd.DataFrame:
    step = 3_600_000
    index = np.arange(n)
    returns = np.where(index % 2 == 0, 0.001, -0.001).astype("float64")
    return pd.DataFrame(
        {
            "open_time": index * step,
            "close_time": (index + 1) * step - 1,
            "open": np.full(n, 100.0),
            "high": np.full(n, 100.5),
            "low": np.full(n, 99.5),
            "close": np.full(n, 100.0),
            "ret.log.1h.1": returns,
            "indicator.adx.1h.14": np.full(n, 19.0),
            "vol.atr.1h.14": np.full(n, 2.0),
            "shock.return_z.1h": np.zeros(n),
            "shock.range_ratio.1h": np.zeros(n),
            "shock.state": np.zeros(n, dtype=bool),
            "data.continuous": np.ones(n, dtype=bool),
        }
    )


class B3EventTests(unittest.TestCase):
    def test_reference_sigma_excludes_current_return(self) -> None:
        first = feature_frame()
        second = first.copy()
        first.loc[169, "ret.log.1h.1"] = -0.01
        second.loc[169, "ret.log.1h.1"] = -0.02
        event_a = compute_rsr_event_frame(first).iloc[169]
        event_b = compute_rsr_event_frame(second).iloc[169]
        self.assertAlmostEqual(event_a["rsr.sigma_previous_168"], event_b["rsr.sigma_previous_168"])
        self.assertAlmostEqual(-10.0, event_a["rsr.signed_return_sigma_1h_168"], places=8)
        self.assertAlmostEqual(-20.0, event_b["rsr.signed_return_sigma_1h_168"], places=8)

    def test_primary_uses_previous_adx_not_shock_bar_adx(self) -> None:
        frame = feature_frame()
        frame.loc[169, "ret.log.1h.1"] = -0.01
        frame.loc[168, "indicator.adx.1h.14"] = 19.99
        frame.loc[169, "indicator.adx.1h.14"] = 80.0
        event = compute_rsr_event_frame(frame).iloc[169]
        self.assertTrue(event["rsr.primary_eligible"])
        self.assertEqual(1, event["rsr.side"])

    def test_future_bar_perturbation_does_not_mutate_decision(self) -> None:
        base = feature_frame()
        base.loc[169, "ret.log.1h.1"] = 0.01
        changed = base.copy()
        changed.loc[170:, ["open", "high", "low", "close"]] = 9_999.0
        changed.loc[170:, "ret.log.1h.1"] = 5.0
        before = compute_rsr_event_frame(base).iloc[169]
        after = compute_rsr_event_frame(changed).iloc[169]
        self.assertEqual(before.to_dict(), after.to_dict())

    def test_missing_continuity_fails_closed(self) -> None:
        frame = feature_frame()
        frame.loc[169, "ret.log.1h.1"] = -0.01
        frame.loc[100, "data.continuous"] = False
        self.assertFalse(compute_rsr_event_frame(frame).iloc[169]["rsr.required_valid"])


class B3CampaignTests(unittest.TestCase):
    def test_target_reached_before_entry_creates_no_campaign(self) -> None:
        frame = feature_frame(3)
        frame.loc[1, "open"] = 101.0
        self.assertIsNone(
            replay_campaign(frame, decision_index=0, side=1, decision_atr=2.0, target_price=100.0)
        )

    def test_same_bar_is_adverse_first(self) -> None:
        frame = feature_frame(3)
        frame.loc[1, ["open", "high", "low"]] = [100.0, 104.0, 96.0]
        campaign = replay_campaign(
            frame, decision_index=0, side=1, decision_atr=2.0, target_price=103.0
        )
        assert campaign is not None
        self.assertEqual("PROTECTIVE_STOP", campaign["exit_reason"])
        self.assertEqual(97.0, campaign["legs"][0]["price"])

    def test_time_exit_is_next_open_after_twelve_held_bars(self) -> None:
        frame = feature_frame(20)
        frame.loc[:, ["open", "high", "low", "close"]] = [100.0, 101.0, 99.0, 100.0]
        frame.loc[13, "open"] = 102.0
        campaign = replay_campaign(
            frame, decision_index=0, side=1, decision_atr=20.0, target_price=150.0
        )
        assert campaign is not None
        self.assertEqual("TIME_EXIT", campaign["exit_reason"])
        self.assertEqual(13, campaign["exit_index"])
        self.assertEqual(102.0, campaign["legs"][0]["price"])
        self.assertEqual(12, campaign["held_closed_bars"])

    def test_overlapping_event_is_counted_and_not_opened(self) -> None:
        frame = feature_frame()
        frame.loc[169, "ret.log.1h.1"] = -0.01
        frame.loc[170, "ret.log.1h.1"] = -0.02
        frame.loc[170:, ["open", "high", "low", "close"]] = [99.0, 99.5, 98.5, 99.0]
        frame.loc[:, "vol.atr.1h.14"] = 100.0
        result = replay_symbol("BTCUSDT", frame, variant=PRIMARY_VARIANT)
        self.assertEqual(1, len(result["campaigns"]))
        self.assertGreaterEqual(result["ignored_overlap"], 1)


if __name__ == "__main__":
    unittest.main()
