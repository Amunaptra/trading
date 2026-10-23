from __future__ import annotations

import pandas as pd
import unittest

from research_lab.validation_harness.magnitude_feasibility_v1.path_replay import (
    _barrier_reference_price,
    _fill_net,
    replay_side,
)


BAR_MS = 900_000


def _path(highs, lows, closes=None):
    closes = closes or [100.0] * 4
    return pd.DataFrame(
        {
            "open_time": [1, 1 + BAR_MS, 1 + 2 * BAR_MS, 1 + 3 * BAR_MS],
            "close_time": [
                BAR_MS,
                2 * BAR_MS,
                3 * BAR_MS,
                4 * BAR_MS,
            ],
            "open": [100.0] * 4,
            "high": highs,
            "low": lows,
            "close": closes,
        }
    )


def _funding():
    timestamps = list(range(-20 * 8 * 3_600_000, 1, 8 * 3_600_000))
    return pd.DataFrame(
        {"timestamp": timestamps, "funding_rate": [0.0] * len(timestamps)}
    )


def _one_hour():
    return pd.DataFrame(
        {"close_time": [-1, 0, 3_600_000], "close": [100.0, 100.0, 100.0]}
    )


class PathReplayTests(unittest.TestCase):
  def test_cost_bound_requires_more_than_half_percent_raw_move(self):
    self.assertLess(_fill_net(100.0, 100.5, "long", 0.0)["net_usdt"], 1.0)
    self.assertGreater(_fill_net(100.0, 100.8, "long", 0.0)["net_usdt"], 1.0)

  def test_barrier_solver_is_exact_for_both_sides(self):
    for side in ("long", "short"):
      for target in (-1.0, 1.0):
        reference = _barrier_reference_price(100.0, side, target, -0.03)
        result = _fill_net(100.0, reference, side, -0.03)
        self.assertAlmostEqual(result["net_usdt"], target, places=12)

  def test_target_before_loss_and_strict_next_bar_entry(self):
    result, error = replay_side(
        symbol="BTCUSDT",
        side="long",
        decision_time=0,
        path=_path([100.9, 100.0, 100.0, 100.0], [99.9] * 4),
        funding=_funding(),
        one_hour=_one_hour(),
        bar_ms=BAR_MS,
    )
    self.assertIsNone(error)
    self.assertEqual(result["entry_time"], 1)
    self.assertEqual(result["outcome"], "target_first")
    self.assertEqual(result["exit_bar"], 1)


  def test_same_bar_is_loss_first(self):
    result, error = replay_side(
        symbol="BTCUSDT",
        side="long",
        decision_time=0,
        path=_path([101.0] * 4, [99.0] * 4),
        funding=_funding(),
        one_hour=_one_hour(),
        bar_ms=BAR_MS,
    )
    self.assertIsNone(error)
    self.assertEqual(result["outcome"], "loss_first")
    self.assertLessEqual(result["mfe_net_usdt"], 0.0)
    self.assertAlmostEqual(result["mae_net_usdt"], -1.0)


  def test_gap_fails_closed(self):
    path = _path([101.0] * 4, [99.0] * 4)
    path.loc[2, "open_time"] += 1
    result, error = replay_side(
        symbol="BTCUSDT",
        side="long",
        decision_time=0,
        path=path,
        funding=_funding(),
        one_hour=_one_hour(),
        bar_ms=BAR_MS,
    )
    self.assertIsNone(result)
    self.assertEqual(error, "path_gap_or_invalid")


  def test_timeout_has_no_post_exit_extrema(self):
    path = _path([100.2, 100.2, 100.2, 100.2], [99.8, 99.8, 99.8, 99.8])
    result, error = replay_side(
        symbol="BTCUSDT",
        side="long",
        decision_time=0,
        path=path,
        funding=_funding(),
        one_hour=_one_hour(),
        bar_ms=BAR_MS,
    )
    self.assertIsNone(error)
    self.assertEqual(result["outcome"], "timeout")
    self.assertEqual(result["exit_bar"], 4)

  def test_future_append_does_not_change_prior_result(self):
    funding = _funding()
    base, error = replay_side(
        symbol="BTCUSDT",
        side="long",
        decision_time=0,
        path=_path([100.9, 100.0, 100.0, 100.0], [99.9] * 4),
        funding=funding,
        one_hour=_one_hour(),
        bar_ms=BAR_MS,
    )
    future = pd.concat(
        [
            funding,
            pd.DataFrame(
                {"timestamp": [100 * 3_600_000], "funding_rate": [0.25]}
            ),
        ],
        ignore_index=True,
    )
    appended, appended_error = replay_side(
        symbol="BTCUSDT",
        side="long",
        decision_time=0,
        path=_path([100.9, 100.0, 100.0, 100.0], [99.9] * 4),
        funding=future,
        one_hour=_one_hour(),
        bar_ms=BAR_MS,
    )
    self.assertIsNone(error)
    self.assertIsNone(appended_error)
    self.assertEqual(base["outcome"], appended["outcome"])
    self.assertAlmostEqual(
        base["cost"]["net_usdt"], appended["cost"]["net_usdt"], places=12
    )


  def test_unknown_funding_cadence_excludes(self):
    result, error = replay_side(
        symbol="BTCUSDT",
        side="long",
        decision_time=0,
        path=_path([101.0] * 4, [99.0] * 4),
        funding=pd.DataFrame({"timestamp": [], "funding_rate": []}),
        one_hour=_one_hour(),
        bar_ms=BAR_MS,
    )
    self.assertIsNone(result)
    self.assertEqual(error, "funding_cadence_unknown")


  def test_invalid_side_rejected(self):
    with self.assertRaises(ValueError):
        replay_side(
            symbol="BTCUSDT",
            side="flat",
            decision_time=0,
            path=_path([101.0] * 4, [99.0] * 4),
            funding=_funding(),
            one_hour=_one_hour(),
            bar_ms=BAR_MS,
        )


if __name__ == "__main__":
    unittest.main()
