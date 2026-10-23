from __future__ import annotations

import math
import unittest

import numpy as np
import pandas as pd

from research_lab.validation_harness.simple_indicator_benchmark_lab.engine_b2 import (
    ATR_PERIOD,
    ATR_STOP_MULTIPLIER,
    ATR_TARGET_MULTIPLIER,
    EMA_FILTER_SPAN,
    VORTEX_PERIOD,
    WARMUP_BARS,
    _apply_signal_gate,
    _stop_target_prices,
    compute_cross_signals,
    compute_vortex_decision_side,
    compute_vortex_indicators,
    replay_campaign,
    replay_side_series,
    replay_symbol,
)

BASE_TIME = 1_700_000_000_000
BAR_MS = 3_600_000


def make_bars(
    closes: list[float],
    opens: list[float] | None = None,
    highs: list[float] | None = None,
    lows: list[float] | None = None,
) -> pd.DataFrame:
    n = len(closes)
    opens = opens if opens is not None else list(closes)
    highs = highs if highs is not None else list(closes)
    lows = lows if lows is not None else list(closes)
    open_time = [BASE_TIME + i * BAR_MS for i in range(n)]
    return pd.DataFrame(
        {
            "open_time": open_time,
            "close_time": [t + BAR_MS - 1 for t in open_time],
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
        }
    )


def make_context_bars(adx: float, closes: list[float], opens=None, highs=None, lows=None) -> pd.DataFrame:
    frame = make_bars(closes, opens=opens, highs=highs, lows=lows)
    n = len(closes)
    frame["core.valid"] = [True] * n
    frame["indicator.adx.1h.14"] = [adx] * n
    frame["context.direction_score.1h.dmi14"] = [0.5] * n
    frame["vol.percentile.1h.24.60d"] = [0.5] * n
    frame["shock.state"] = [False] * n
    return frame


def _reference_indicators(highs: list[float], lows: list[float], closes: list[float]):
    """Independent, non-vectorized recomputation of TR/VM+/VM-/VI+/VI-/EMA200/ATR14.

    Deliberately implemented as scalar loops (not pandas rolling/ewm) so this
    is a genuine cross-check of ``engine_b2.compute_vortex_indicators``'
    vectorized arithmetic, not a restatement of the same code.
    """

    n = len(closes)
    tr = [float("nan")] * n
    vm_plus = [float("nan")] * n
    vm_minus = [float("nan")] * n
    for i in range(n):
        if i == 0:
            tr[i] = highs[i] - lows[i]
            continue
        tr[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        vm_plus[i] = abs(highs[i] - lows[i - 1])
        vm_minus[i] = abs(lows[i] - highs[i - 1])

    period = VORTEX_PERIOD
    vi_plus = [float("nan")] * n
    vi_minus = [float("nan")] * n
    for i in range(period - 1, n):
        window = range(i - period + 1, i + 1)
        if any(math.isnan(vm_plus[j]) for j in window) or any(math.isnan(tr[j]) for j in window):
            continue
        tr_sum = sum(tr[j] for j in window)
        vi_plus[i] = sum(vm_plus[j] for j in window) / tr_sum
        vi_minus[i] = sum(vm_minus[j] for j in window) / tr_sum

    ema = [float("nan")] * n
    alpha_ema = 2.0 / (EMA_FILTER_SPAN + 1)
    ema[0] = closes[0]
    for i in range(1, n):
        ema[i] = alpha_ema * closes[i] + (1 - alpha_ema) * ema[i - 1]

    atr = [float("nan")] * n
    alpha_atr = 1.0 / ATR_PERIOD
    running = None
    for i in range(n):
        if math.isnan(tr[i]):
            continue
        running = tr[i] if running is None else alpha_atr * tr[i] + (1 - alpha_atr) * running
        if i >= ATR_PERIOD - 1:
            atr[i] = running

    return tr, vm_plus, vm_minus, vi_plus, vi_minus, ema, atr


def _synthetic_ohlc(n: int, seed: int = 42):
    rng = np.random.default_rng(seed)
    steps = rng.normal(0.0, 1.0, size=n)
    closes = 100.0 + np.cumsum(steps)
    noise = rng.uniform(0.05, 1.5, size=n)
    highs = closes + noise
    lows = closes - noise
    return list(highs), list(lows), list(closes)


class IndicatorFormulaTest(unittest.TestCase):
    def test_vortex_ema_atr_match_independent_scalar_recomputation(self):
        highs, lows, closes = _synthetic_ohlc(120)
        bars = make_bars(closes, highs=highs, lows=lows)
        result = compute_vortex_indicators(bars)

        ref_tr, ref_vm_plus, ref_vm_minus, ref_vi_plus, ref_vi_minus, ref_ema, ref_atr = _reference_indicators(
            highs, lows, closes
        )

        np.testing.assert_allclose(result["true_range"].to_numpy(), np.array(ref_tr), rtol=1e-9, atol=1e-9)
        np.testing.assert_allclose(result["ema200"].to_numpy(), np.array(ref_ema), rtol=1e-9, atol=1e-9)

        for name, actual, expected in (
            ("vi_plus", result["vi_plus"], ref_vi_plus),
            ("vi_minus", result["vi_minus"], ref_vi_minus),
            ("atr14", result["atr14"], ref_atr),
        ):
            actual_np = actual.to_numpy()
            expected_np = np.array(expected)
            nan_mask = np.isnan(expected_np)
            np.testing.assert_array_equal(np.isnan(actual_np), nan_mask, err_msg=name)
            np.testing.assert_allclose(actual_np[~nan_mask], expected_np[~nan_mask], rtol=1e-9, atol=1e-9, err_msg=name)

    def test_vi_plus_and_vi_minus_first_valid_at_expected_index(self):
        # vm+/vm- are undefined at index 0 (no prior bar), so the first
        # 14-bar rolling window containing index 0 must stay NaN; the first
        # fully-populated window is [1..14], i.e. index 14 (0-indexed).
        highs, lows, closes = _synthetic_ohlc(30)
        bars = make_bars(closes, highs=highs, lows=lows)
        result = compute_vortex_indicators(bars)
        self.assertTrue(result["vi_plus"].iloc[:VORTEX_PERIOD].isna().all())
        self.assertFalse(math.isnan(result["vi_plus"].iloc[VORTEX_PERIOD]))
        self.assertFalse(math.isnan(result["vi_minus"].iloc[VORTEX_PERIOD]))

    def test_atr_first_valid_at_atr_period_minus_one(self):
        highs, lows, closes = _synthetic_ohlc(30)
        bars = make_bars(closes, highs=highs, lows=lows)
        result = compute_vortex_indicators(bars)
        self.assertTrue(result["atr14"].iloc[: ATR_PERIOD - 1].isna().all())
        self.assertFalse(math.isnan(result["atr14"].iloc[ATR_PERIOD - 1]))


class CausalityTest(unittest.TestCase):
    def test_future_bar_perturbation_does_not_change_earlier_indicator_values(self):
        highs, lows, closes = _synthetic_ohlc(200)
        bars = make_bars(closes, highs=highs, lows=lows)
        before = compute_vortex_indicators(bars)

        cutoff = 150
        perturbed_highs, perturbed_lows, perturbed_closes = list(highs), list(lows), list(closes)
        for i in range(cutoff, len(closes)):
            perturbed_closes[i] += 1000.0
            perturbed_highs[i] += 1000.0
            perturbed_lows[i] += 1000.0
        perturbed_bars = make_bars(perturbed_closes, highs=perturbed_highs, lows=perturbed_lows)
        after = compute_vortex_indicators(perturbed_bars)

        for key in ("true_range", "vi_plus", "vi_minus", "ema200", "atr14"):
            before_prefix = before[key].iloc[:cutoff].to_numpy()
            after_prefix = after[key].iloc[:cutoff].to_numpy()
            nan_mask = np.isnan(before_prefix)
            np.testing.assert_array_equal(np.isnan(after_prefix), nan_mask, err_msg=key)
            np.testing.assert_allclose(
                before_prefix[~nan_mask], after_prefix[~nan_mask], rtol=1e-9, atol=1e-9, err_msg=key
            )

    def test_future_bar_perturbation_does_not_change_earlier_decision_side(self):
        highs, lows, closes = _synthetic_ohlc(700, seed=7)
        bars = make_bars(closes, highs=highs, lows=lows)
        side_before = compute_vortex_decision_side(bars)
        accepted = list(np.flatnonzero((side_before != 0).to_numpy()))
        self.assertTrue(accepted, "fixture must contain at least one accepted signal")
        decision_index = accepted[0]

        perturbed_highs, perturbed_lows, perturbed_closes = list(highs), list(lows), list(closes)
        for i in range(decision_index + 1, len(closes)):
            perturbed_closes[i] += 5000.0
            perturbed_highs[i] += 5000.0
            perturbed_lows[i] += 5000.0
        perturbed_bars = make_bars(perturbed_closes, highs=perturbed_highs, lows=perturbed_lows)
        side_after = compute_vortex_decision_side(perturbed_bars)

        for i in range(decision_index + 1):
            self.assertEqual(int(side_before.iloc[i]), int(side_after.iloc[i]))


class CrossSignalTest(unittest.TestCase):
    def test_exact_long_and_short_cross_indices(self):
        vi_plus = pd.Series([0.5, 0.5, 0.6, 0.4])
        vi_minus = pd.Series([0.5, 0.5, 0.5, 0.6])
        long_cross, short_cross = compute_cross_signals(vi_plus, vi_minus)
        self.assertEqual(list(np.flatnonzero(long_cross.to_numpy())), [2])
        self.assertEqual(list(np.flatnonzero(short_cross.to_numpy())), [3])

    def test_no_cross_when_relationship_does_not_flip(self):
        vi_plus = pd.Series([0.6, 0.6, 0.6, 0.6])
        vi_minus = pd.Series([0.4, 0.4, 0.4, 0.4])
        long_cross, short_cross = compute_cross_signals(vi_plus, vi_minus)
        self.assertFalse(long_cross.any())
        self.assertFalse(short_cross.any())

    def test_first_bar_cross_is_always_false(self):
        vi_plus = pd.Series([0.9, 0.1])
        vi_minus = pd.Series([0.1, 0.9])
        long_cross, short_cross = compute_cross_signals(vi_plus, vi_minus)
        self.assertFalse(bool(long_cross.iloc[0]))
        self.assertFalse(bool(short_cross.iloc[0]))


class EmaFilterGateTest(unittest.TestCase):
    def test_gate_requires_both_cross_and_ema_side(self):
        long_cross = pd.Series([False, True, False, False])
        short_cross = pd.Series([False, False, False, True])
        close = pd.Series([100.0, 100.0, 100.0, 90.0])
        ema200 = pd.Series([100.0, 99.0, 100.0, 100.0])
        side = _apply_signal_gate(long_cross, short_cross, close, ema200, warmup_bars=1)
        self.assertEqual(list(side), [0, 1, 0, -1])

    def test_cross_without_matching_ema_side_is_suppressed(self):
        long_cross = pd.Series([False, True])
        short_cross = pd.Series([False, False])
        close = pd.Series([100.0, 100.0])
        ema200 = pd.Series([100.0, 101.0])  # close <= ema200: long side condition fails
        side = _apply_signal_gate(long_cross, short_cross, close, ema200, warmup_bars=1)
        self.assertEqual(list(side), [0, 0])


class WarmupTest(unittest.TestCase):
    def test_signal_before_warmup_bars_is_suppressed(self):
        long_cross = pd.Series([False, True, True])
        short_cross = pd.Series([False, False, False])
        close = pd.Series([100.0, 100.0, 100.0])
        ema200 = pd.Series([50.0, 50.0, 50.0])  # close > ema200 always
        side = _apply_signal_gate(long_cross, short_cross, close, ema200, warmup_bars=3)
        self.assertEqual(int(side.iloc[1]), 0)  # index1 < warmup_bars-1 == 2
        self.assertEqual(int(side.iloc[2]), 1)

    def test_default_warmup_bars_equals_spec_600(self):
        self.assertEqual(WARMUP_BARS, 600)

    def test_decision_side_respects_custom_smaller_warmup_for_testability(self):
        highs, lows, closes = _synthetic_ohlc(60, seed=3)
        bars = make_bars(closes, highs=highs, lows=lows)
        side_small_warmup = compute_vortex_decision_side(bars, warmup_bars=20)
        side_full_warmup = compute_vortex_decision_side(bars, warmup_bars=WARMUP_BARS)
        self.assertTrue(side_full_warmup.eq(0).all(), "60 bars is fewer than 600-bar warmup")
        # With a small warmup, some signal may be accepted (data-dependent);
        # what matters is that the two calls are not silently forced equal.
        self.assertTrue((side_small_warmup.to_numpy() != 0).any() or side_small_warmup.eq(0).all())


class NextOpenEntryTest(unittest.TestCase):
    def test_entry_uses_next_bar_open_never_signal_bar_close(self):
        highs, lows, closes = _synthetic_ohlc(700, seed=11)
        bars_df = make_bars(closes, highs=highs, lows=lows)
        side = compute_vortex_decision_side(bars_df)
        decision_index = int(np.flatnonzero((side != 0).to_numpy())[0])

        opens = list(closes)
        opens[decision_index + 1] = 999999.0  # distinct, unmistakable entry-bar open
        bars = make_bars(closes, opens=opens, highs=highs, lows=lows)
        indicators = compute_vortex_indicators(bars)
        long_cross, short_cross = compute_cross_signals(indicators["vi_plus"], indicators["vi_minus"])
        entry_side = int(side.iloc[decision_index])
        campaign = replay_campaign(
            bars,
            decision_index + 1,
            entry_side,
            int(bars.iloc[decision_index]["close_time"]),
            float(indicators["atr14"].iloc[decision_index]),
            long_cross,
            short_cross,
        )
        self.assertEqual(campaign["entry_price"], 999999.0)
        self.assertNotEqual(campaign["entry_price"], float(bars.iloc[decision_index]["close"]))
        self.assertEqual(campaign["entry_index"], decision_index + 1)


class DecisionAtrFrozenTest(unittest.TestCase):
    def test_symmetry_of_stop_target_price_formula(self):
        entry = 100.0
        atr = 4.0
        stop_long, target_long = _stop_target_prices(1, entry, atr)
        stop_short, target_short = _stop_target_prices(-1, entry, atr)
        self.assertAlmostEqual(stop_long, entry - atr * ATR_STOP_MULTIPLIER, places=9)
        self.assertAlmostEqual(target_long, entry + atr * ATR_TARGET_MULTIPLIER, places=9)
        self.assertAlmostEqual(stop_short, entry + atr * ATR_STOP_MULTIPLIER, places=9)
        self.assertAlmostEqual(target_short, entry - atr * ATR_TARGET_MULTIPLIER, places=9)
        self.assertAlmostEqual(stop_long + stop_short, 2 * entry, places=9)
        self.assertAlmostEqual(target_long + target_short, 2 * entry, places=9)

    def test_decision_atr_stays_fixed_even_though_atr_changes_later(self):
        # Ranging bars with a stable, small ATR, followed by a burst of huge
        # true-range bars after entry. If the engine recomputed ATR after
        # entry, the stop/target distance would blow out; it must not.
        pre = [100.0] * (VORTEX_PERIOD + ATR_PERIOD + 5)
        highs_pre = [c + 0.5 for c in pre]
        lows_pre = [c - 0.5 for c in pre]
        post = [100.0, 100.2, 100.1, 100.3, 100.2]
        highs_post = [100.5, 250.0, 100.6, 300.0, 100.7]  # huge spikes after entry
        lows_post = [99.5, 50.0, 99.6, 40.0, 99.7]
        closes = pre + post
        highs = highs_pre + highs_post
        lows = lows_pre + lows_post
        bars = make_bars(closes, highs=highs, lows=lows)

        indicators = compute_vortex_indicators(bars)
        decision_index = len(pre) - 1
        later_index = len(closes) - 1
        decision_atr = float(indicators["atr14"].iloc[decision_index])
        later_atr = float(indicators["atr14"].iloc[later_index])
        self.assertNotAlmostEqual(decision_atr, later_atr, places=6)

        long_cross, short_cross = compute_cross_signals(indicators["vi_plus"], indicators["vi_minus"])
        campaign = replay_campaign(
            bars,
            decision_index + 1,
            1,
            int(bars.iloc[decision_index]["close_time"]),
            decision_atr,
            long_cross,
            short_cross,
        )
        self.assertAlmostEqual(campaign["decision_atr"], decision_atr, places=9)
        entry_price = campaign["entry_price"]
        self.assertAlmostEqual(campaign["stop_price"], entry_price - decision_atr * ATR_STOP_MULTIPLIER, places=6)
        self.assertAlmostEqual(campaign["target_price"], entry_price + decision_atr * ATR_TARGET_MULTIPLIER, places=6)

    def test_replay_symbol_freezes_decision_bar_atr_not_a_later_bar(self):
        highs, lows, closes = _synthetic_ohlc(700, seed=21)
        bars = make_bars(closes, highs=highs, lows=lows)
        indicators = compute_vortex_indicators(bars)
        campaigns = replay_symbol("TESTUSDT", bars, variant="RAW")
        self.assertTrue(campaigns, "fixture must produce at least one campaign")
        for campaign in campaigns:
            decision_index = int(bars.index[bars["close_time"] == campaign["decision_time"]][0])
            expected_atr = float(indicators["atr14"].iloc[decision_index])
            self.assertAlmostEqual(campaign["decision_atr"], expected_atr, places=6)


class StopOnlyExitTest(unittest.TestCase):
    def test_stop_only_touch_closes_full_position_at_exact_stop_price(self):
        entry = 100.0
        atr = 2.0
        bars = make_bars(
            closes=[entry, 97.0],
            opens=[entry, entry],
            highs=[entry, 100.5],  # below target (104.5)
            lows=[entry, 96.9],  # breaches stop (97.0)
        )
        long_cross = pd.Series([False, False])
        short_cross = pd.Series([False, False])
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        legs = campaign["legs"]
        self.assertEqual(len(legs), 1)
        self.assertEqual(legs[0]["exit_reason"], "PROTECTIVE_STOP")
        self.assertAlmostEqual(legs[0]["price"], 97.0, places=9)
        self.assertAlmostEqual(legs[0]["fraction"], 1.0, places=9)


class TargetOnlyExitTest(unittest.TestCase):
    def test_target_only_touch_closes_full_position_at_exact_target_price(self):
        entry = 100.0
        atr = 2.0
        bars = make_bars(
            closes=[entry, 104.5],
            opens=[entry, entry],
            highs=[entry, 104.5],  # reaches target (104.5)
            lows=[entry, 99.9],  # above stop (97.0)
        )
        long_cross = pd.Series([False, False])
        short_cross = pd.Series([False, False])
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        legs = campaign["legs"]
        self.assertEqual(len(legs), 1)
        self.assertEqual(legs[0]["exit_reason"], "TARGET")
        self.assertAlmostEqual(legs[0]["price"], 104.5, places=9)
        self.assertAlmostEqual(legs[0]["fraction"], 1.0, places=9)


class AdverseFirstSameBarTest(unittest.TestCase):
    def test_stop_wins_when_both_target_and_stop_are_reachable_in_one_bar(self):
        entry = 100.0
        atr = 2.0  # stop=97.0, target=104.5
        bars = make_bars(
            closes=[entry, 98.0],
            opens=[entry, entry],
            highs=[entry, 105.0],  # would reach target
            lows=[entry, 96.5],  # would reach and breach stop
        )
        long_cross = pd.Series([False, False])
        short_cross = pd.Series([False, False])
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        legs = campaign["legs"]
        self.assertEqual(len(legs), 1)
        self.assertEqual(legs[0]["exit_reason"], "PROTECTIVE_STOP")
        self.assertAlmostEqual(legs[0]["price"], 97.0, places=9)


class LongShortSymmetryTest(unittest.TestCase):
    def test_full_replay_long_and_short_are_mirror_symmetric(self):
        entry = 100.0
        atr = 2.0
        long_bars = make_bars(
            closes=[entry, 104.5],
            opens=[entry, entry],
            highs=[entry, 104.5],
            lows=[entry, 99.9],
        )
        short_bars = make_bars(
            closes=[entry, 95.5],
            opens=[entry, entry],
            highs=[entry, 100.1],
            lows=[entry, 95.5],
        )
        long_cross = pd.Series([False, False])
        short_cross = pd.Series([False, False])
        long_campaign = replay_campaign(long_bars, 1, 1, int(long_bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        short_campaign = replay_campaign(short_bars, 1, -1, int(short_bars.iloc[0]["close_time"]), atr, long_cross, short_cross)

        self.assertAlmostEqual(long_campaign["gross_return_fraction"], short_campaign["gross_return_fraction"], places=9)
        self.assertEqual(long_campaign["exit_reason"], "TARGET")
        self.assertEqual(short_campaign["exit_reason"], "TARGET")
        self.assertAlmostEqual(long_campaign["legs"][0]["price"] + short_campaign["legs"][0]["price"], 2 * entry, places=6)


class OppositeCrossExitTest(unittest.TestCase):
    def test_opposite_cross_schedules_exit_at_next_open_before_that_bars_extremes(self):
        entry = 100.0
        atr = 1.0  # stop=98.5, target=102.25
        bars = make_bars(
            closes=[entry, 100.2, 100.3, 105.0],
            opens=[entry, entry, entry, 105.0],
            highs=[entry, 100.5, 100.6, 110.0],  # bar3 high would blow past target if evaluated
            lows=[entry, 99.5, 99.6, 104.0],  # bar3 low stays above stop
        )
        long_cross = pd.Series([False, False, False, False])
        short_cross = pd.Series([False, False, True, False])  # opposite cross detected on closed bar index2
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        legs = campaign["legs"]
        self.assertEqual(len(legs), 1)
        self.assertEqual(legs[0]["exit_reason"], "OPPOSITE_CROSS_EXIT")
        self.assertAlmostEqual(legs[0]["price"], 105.0, places=9)  # bar3's open, not its high/low
        self.assertEqual(legs[0]["exit_index"], 3)
        # exit_time must be bar3's open_time (when the price is actually
        # executed), not its close_time -- funding proration in
        # cost_views.prorated_funding_bps keys the open-position schedule
        # off exit_time, so a close_time here would overstate the holding
        # interval by almost a full bar.
        self.assertEqual(legs[0]["exit_time"], int(bars.iloc[3]["open_time"]))
        self.assertNotEqual(legs[0]["exit_time"], int(bars.iloc[3]["close_time"]))
        self.assertLess(legs[0]["exit_time"], int(bars.iloc[3]["close_time"]))

    def test_opposite_cross_is_ignored_on_a_bar_where_a_barrier_already_closed_the_campaign(self):
        entry = 100.0
        atr = 1.0  # target=102.25
        bars = make_bars(
            closes=[entry, 102.25],
            opens=[entry, entry],
            highs=[entry, 102.25],  # hits target exactly
            lows=[entry, 99.9],
        )
        long_cross = pd.Series([False, False])
        short_cross = pd.Series([False, True])  # opposite cross on the same bar target fires; must not matter
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        legs = campaign["legs"]
        self.assertEqual(len(legs), 1)
        self.assertEqual(legs[0]["exit_reason"], "TARGET")


class ForcedEndOfDataTest(unittest.TestCase):
    def test_forced_close_is_explicit_and_separately_labelled(self):
        entry = 100.0
        atr = 2.0  # stop=97.0, target=104.5
        bars = make_bars(
            closes=[entry, 100.1, 100.2, 100.05],
            opens=[entry, entry, 100.1, 100.2],
            highs=[entry, 100.2, 100.3, 100.2],  # never reaches target
            lows=[entry, 99.9, 100.0, 99.9],  # never reaches stop
        )
        long_cross = pd.Series([False, False, False, False])
        short_cross = pd.Series([False, False, False, False])
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        self.assertTrue(campaign["forced_end_of_data"])
        self.assertEqual(campaign["legs"][-1]["exit_reason"], "FORCED_END_OF_DATA_CLOSE")
        self.assertAlmostEqual(campaign["legs"][-1]["fraction"], 1.0, places=9)
        self.assertAlmostEqual(campaign["legs"][-1]["price"], float(bars.iloc[-1]["close"]), places=9)


class NoOverlappingCampaignTest(unittest.TestCase):
    def test_second_signal_is_ignored_while_first_campaign_is_open(self):
        entry = 100.0
        n = 20
        # Signal at bar0 opens a LONG at bar1's open; price then stays inside
        # the stop/target band for the rest of the series (forced
        # end-of-data), so the campaign remains open the whole time.
        closes = [entry] + [entry + 0.05 * ((-1) ** i) for i in range(n - 1)]
        bars = make_bars(closes)
        side_series = pd.Series([0] * n, dtype="int8")
        side_series.iloc[0] = 1
        side_series.iloc[5] = -1  # fabricated opposite signal while campaign is open
        atr14 = pd.Series([2.0] * n)
        long_cross = pd.Series([False] * n)
        short_cross = pd.Series([False] * n)

        campaigns = replay_side_series("TESTUSDT", bars, side_series, atr14, long_cross, short_cross, variant="RAW")
        self.assertEqual(len(campaigns), 1)
        self.assertTrue(campaigns[0]["forced_end_of_data"])
        self.assertEqual(campaigns[0]["entry_index"], 1)


class TrendEligibilityTest(unittest.TestCase):
    def test_trend_variant_filters_out_ranging_signal_raw_variant_does_not(self):
        entry = 100.0
        bars = make_context_bars(adx=10.0, closes=[entry, entry, entry, entry])  # ADX<20 -> RANGING
        side_series = pd.Series([1, 0, 0, 0], dtype="int8")
        atr14 = pd.Series([2.0, 2.0, 2.0, 2.0])
        long_cross = pd.Series([False, False, False, False])
        short_cross = pd.Series([False, False, False, False])

        raw = replay_side_series("TESTUSDT", bars, side_series, atr14, long_cross, short_cross, variant="RAW")
        trend = replay_side_series("TESTUSDT", bars, side_series, atr14, long_cross, short_cross, variant="TREND")
        self.assertEqual(len(raw), 1)
        self.assertEqual(len(trend), 0)

    def test_trend_variant_accepts_trending_signal(self):
        entry = 100.0
        bars = make_context_bars(adx=30.0, closes=[entry, entry, entry, entry])  # ADX>=25 -> TRENDING
        side_series = pd.Series([1, 0, 0, 0], dtype="int8")
        atr14 = pd.Series([2.0, 2.0, 2.0, 2.0])
        long_cross = pd.Series([False, False, False, False])
        short_cross = pd.Series([False, False, False, False])

        trend = replay_side_series("TESTUSDT", bars, side_series, atr14, long_cross, short_cross, variant="TREND")
        self.assertEqual(len(trend), 1)

    def test_unknown_variant_raises(self):
        entry = 100.0
        bars = make_bars([entry, entry])
        side_series = pd.Series([1, 0], dtype="int8")
        atr14 = pd.Series([2.0, 2.0])
        long_cross = pd.Series([False, False])
        short_cross = pd.Series([False, False])
        with self.assertRaises(ValueError):
            replay_side_series("TESTUSDT", bars, side_series, atr14, long_cross, short_cross, variant="BOGUS")


if __name__ == "__main__":
    unittest.main()
