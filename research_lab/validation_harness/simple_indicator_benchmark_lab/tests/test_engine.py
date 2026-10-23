from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.validation_harness.simple_indicator_benchmark_lab.engine import (
    FAST_SPAN,
    SLOW_SPAN,
    WARMUP_BARS,
    _tp_stop_prices,
    compute_ema_cross_side,
    replay_campaign,
    replay_side_series,
)

BASE_TIME = 1_700_000_000_000
BAR_MS = 3_600_000


def make_bars(closes: list[float], opens: list[float] | None = None, highs: list[float] | None = None, lows: list[float] | None = None) -> pd.DataFrame:
    n = len(closes)
    opens = opens if opens is not None else list(closes)
    highs = highs if highs is not None else list(closes)
    lows = lows if lows is not None else list(closes)
    open_time = [BASE_TIME + i * BAR_MS for i in range(n)]
    return pd.DataFrame({
        "open_time": open_time,
        "close_time": [t + BAR_MS - 1 for t in open_time],
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
    })


class CausalCrossoverTest(unittest.TestCase):
    def test_crossover_matches_independent_ema_recomputation_and_respects_warmup(self):
        n = 400
        jump_index = 250
        closes = [100.0] * jump_index + [130.0] * (n - jump_index)
        close = pd.Series(closes, dtype="float64")

        side = compute_ema_cross_side(close)

        # Independent recomputation using the same well-defined, documented formula.
        ema_fast = close.ewm(span=FAST_SPAN, adjust=False).mean()
        ema_slow = close.ewm(span=SLOW_SPAN, adjust=False).mean()
        prev_fast, prev_slow = ema_fast.shift(1), ema_slow.shift(1)
        raw_long_cross = (prev_fast <= prev_slow) & (ema_fast > ema_slow)
        raw_cross_indices = list(np.flatnonzero(raw_long_cross.fillna(False).to_numpy()))
        self.assertTrue(raw_cross_indices, "fixture must contain at least one raw crossover")

        # Every accepted signal must be one of the raw crossover bars.
        accepted_indices = list(np.flatnonzero((side != 0).to_numpy()))
        self.assertTrue(accepted_indices)
        for idx in accepted_indices:
            self.assertIn(idx, raw_cross_indices)

        # Warmup must suppress any signal before WARMUP_BARS - 1, even though
        # this fixture's jump lands after warmup already (sanity: nothing accepted early).
        for idx in accepted_indices:
            self.assertGreaterEqual(idx, WARMUP_BARS - 1)

    def test_signal_before_warmup_is_suppressed_even_if_raw_cross_exists(self):
        n = WARMUP_BARS + 50
        jump_index = 10  # forces a raw crossover well before warmup completes
        closes = [100.0] * jump_index + [130.0] * (n - jump_index)
        close = pd.Series(closes, dtype="float64")
        side = compute_ema_cross_side(close)

        ema_fast = close.ewm(span=FAST_SPAN, adjust=False).mean()
        ema_slow = close.ewm(span=SLOW_SPAN, adjust=False).mean()
        prev_fast, prev_slow = ema_fast.shift(1), ema_slow.shift(1)
        raw_long_cross = (prev_fast <= prev_slow) & (ema_fast > ema_slow)
        raw_cross_indices = list(np.flatnonzero(raw_long_cross.fillna(False).to_numpy()))
        self.assertTrue(any(idx < WARMUP_BARS - 1 for idx in raw_cross_indices), "fixture must raw-cross before warmup")

        for idx in raw_cross_indices:
            if idx < WARMUP_BARS - 1:
                self.assertEqual(int(side.iloc[idx]), 0)

    def test_future_bar_perturbation_does_not_change_earlier_signal(self):
        n = 400
        jump_index = 250
        closes = [100.0] * jump_index + [130.0] * (n - jump_index)
        close = pd.Series(closes, dtype="float64")
        side_before = compute_ema_cross_side(close)

        decision_index = int(np.flatnonzero((side_before != 0).to_numpy())[0])
        perturbed = closes.copy()
        for i in range(decision_index + 1, n):
            perturbed[i] += 500.0  # large future perturbation
        side_after = compute_ema_cross_side(pd.Series(perturbed, dtype="float64"))
        self.assertEqual(int(side_before.iloc[decision_index]), int(side_after.iloc[decision_index]))
        for i in range(decision_index + 1):
            self.assertEqual(int(side_before.iloc[i]), int(side_after.iloc[i]))

    def test_entry_uses_next_bar_open_never_signal_bar_close(self):
        n = 400
        jump_index = 250
        closes = [100.0] * jump_index + [130.0] * (n - jump_index)
        close = pd.Series(closes, dtype="float64")
        side = compute_ema_cross_side(close)
        decision_index = int(np.flatnonzero((side != 0).to_numpy())[0])

        opens = list(closes)
        opens[decision_index + 1] = 999.0  # distinct, unmistakable entry-bar open
        bars = make_bars(closes, opens=opens)
        campaign = replay_campaign(bars, decision_index + 1, 1, int(bars.iloc[decision_index]["close_time"]))
        self.assertEqual(campaign["entry_price"], 999.0)
        self.assertNotEqual(campaign["entry_price"], float(bars.iloc[decision_index]["close"]))
        self.assertEqual(campaign["entry_index"], decision_index + 1)


class SymmetryTest(unittest.TestCase):
    def test_tp_and_stop_prices_are_exact_mirror(self):
        entry = 100.0
        long_tp, long_stop = _tp_stop_prices(1, entry)
        short_tp, short_stop = _tp_stop_prices(-1, entry)
        for lt, st in zip(long_tp, short_tp):
            self.assertAlmostEqual(lt + st, 2 * entry, places=9)
        self.assertAlmostEqual(long_stop + short_stop, 2 * entry, places=9)

    def test_full_replay_long_and_short_are_mirror_symmetric(self):
        entry = 100.0
        # LONG: all three TPs fill in the entry bar, stop never touched.
        long_bars = make_bars(
            closes=[entry, 101.5],
            opens=[entry, entry],
            highs=[entry, 101.5],
            lows=[entry, 99.5],
        )
        long_campaign = replay_campaign(long_bars, 1, 1, int(long_bars.iloc[0]["close_time"]))

        # SHORT mirror: same fractions, sign-mirrored prices.
        short_bars = make_bars(
            closes=[entry, 98.5],
            opens=[entry, entry],
            highs=[entry, 100.5],
            lows=[entry, 98.5],
        )
        short_campaign = replay_campaign(short_bars, 1, -1, int(short_bars.iloc[0]["close_time"]))

        self.assertAlmostEqual(long_campaign["gross_return_fraction"], short_campaign["gross_return_fraction"], places=9)
        self.assertEqual(long_campaign["tp_fills"], 3)
        self.assertEqual(short_campaign["tp_fills"], 3)
        for l_leg, s_leg in zip(long_campaign["legs"], short_campaign["legs"]):
            self.assertEqual(l_leg["exit_reason"], s_leg["exit_reason"])
            self.assertAlmostEqual(l_leg["fraction"], s_leg["fraction"], places=9)
            self.assertAlmostEqual(l_leg["price"] + s_leg["price"], 2 * entry, places=6)


class PartialTakeProfitTest(unittest.TestCase):
    def test_three_tp_tiers_fill_with_documented_fractions_and_sum_to_one(self):
        entry = 100.0
        bars = make_bars(
            closes=[entry, 101.5],
            opens=[entry, entry],
            highs=[entry, 101.5],  # reaches TP1 (100.5), TP2 (101.0), TP3 (101.5) in one bar
            lows=[entry, 99.9],  # above stop (99.0)
        )
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]))
        legs = campaign["legs"]
        self.assertEqual([leg["exit_reason"] for leg in legs], ["TAKE_PROFIT_1", "TAKE_PROFIT_2", "TAKE_PROFIT_3"])
        self.assertAlmostEqual(legs[0]["fraction"], 0.60, places=9)
        self.assertAlmostEqual(legs[1]["fraction"], 0.30, places=9)
        self.assertAlmostEqual(legs[2]["fraction"], 0.10, places=9)
        self.assertAlmostEqual(sum(leg["fraction"] for leg in legs), 1.0, places=9)
        expected_gross = 0.60 * 0.005 + 0.30 * 0.01 + 0.10 * 0.015
        self.assertAlmostEqual(campaign["gross_return_fraction"], expected_gross, places=9)


class BreakEvenAfterTp1Test(unittest.TestCase):
    def test_be_stop_does_not_fire_retroactively_in_the_same_bar_tp1_filled(self):
        entry = 100.0
        bars = make_bars(
            closes=[entry, 100.5, 100.2],
            opens=[entry, entry, 100.5],
            highs=[entry, 100.5, 100.5],
            # bar1 (the entry bar) is where TP1 fills. Its own low dips under
            # the future break-even level (100.0) but stays above the still
            # -active initial stop (99.0): TP1 must still fill, and BE must
            # not retroactively trigger inside this same bar. bar2's low stays
            # above BE too, so if BE had (incorrectly) fired retroactively in
            # bar1 there would be a second leg; there must not be one.
            lows=[entry, 99.5, 100.1],
        )
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]))
        legs = campaign["legs"]
        self.assertEqual(legs[0]["exit_reason"], "TAKE_PROFIT_1")
        self.assertAlmostEqual(legs[0]["fraction"], 0.60, places=9)
        # bar1's own 99.5 low (below the future BE of 100.0) must not
        # retroactively close the position in the same bar TP1 filled: the
        # remaining 40% survives to a forced end-of-data close at bar2's
        # close (100.2), not a BREAK_EVEN_STOP at 100.0 inside bar1.
        self.assertEqual(len(legs), 2)
        self.assertEqual(legs[1]["exit_reason"], "FORCED_END_OF_DATA_CLOSE")
        self.assertAlmostEqual(legs[1]["price"], 100.2, places=9)
        self.assertAlmostEqual(legs[1]["fraction"], 0.40, places=9)

    def test_be_stop_fires_on_the_bar_after_tp1_fills(self):
        entry = 100.0
        bars = make_bars(
            closes=[entry, 100.5, 99.5],
            opens=[entry, entry, 100.5],
            highs=[entry, 100.5, 100.5],
            lows=[entry, 99.9, 99.5],  # bar2 low breaches BE stop (100.0)
        )
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]))
        legs = campaign["legs"]
        self.assertEqual(legs[0]["exit_reason"], "TAKE_PROFIT_1")
        self.assertEqual(legs[1]["exit_reason"], "BREAK_EVEN_STOP")
        self.assertAlmostEqual(legs[1]["price"], entry, places=9)
        self.assertAlmostEqual(legs[1]["fraction"], 0.40, places=9)
        self.assertAlmostEqual(sum(leg["fraction"] for leg in legs), 1.0, places=9)


class AdverseFirstSameBarTest(unittest.TestCase):
    def test_stop_wins_when_both_tp_and_stop_are_reachable_in_one_bar(self):
        entry = 100.0
        bars = make_bars(
            closes=[entry, 99.0],
            opens=[entry, entry],
            highs=[entry, 100.6],  # would reach TP1 (100.5)
            lows=[entry, 98.5],  # would reach and breach initial stop (99.0)
        )
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]))
        legs = campaign["legs"]
        self.assertEqual(len(legs), 1)
        self.assertEqual(legs[0]["exit_reason"], "PROTECTIVE_STOP")
        self.assertAlmostEqual(legs[0]["price"], 99.0, places=9)
        self.assertAlmostEqual(legs[0]["fraction"], 1.0, places=9)
        self.assertEqual(campaign["tp_fills"], 0)


class ForcedEndOfDataTest(unittest.TestCase):
    def test_forced_close_is_explicit_and_separately_labelled(self):
        entry = 100.0
        bars = make_bars(
            closes=[entry, 100.1, 100.2, 100.05],
            opens=[entry, entry, 100.1, 100.2],
            highs=[entry, 100.2, 100.3, 100.2],  # never reaches TP1 (100.5)
            lows=[entry, 99.9, 100.0, 99.9],  # never reaches stop (99.0)
        )
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]))
        self.assertTrue(campaign["forced_end_of_data"])
        self.assertEqual(campaign["legs"][-1]["exit_reason"], "FORCED_END_OF_DATA_CLOSE")
        self.assertAlmostEqual(campaign["legs"][-1]["fraction"], 1.0, places=9)
        self.assertAlmostEqual(campaign["legs"][-1]["price"], float(bars.iloc[-1]["close"]), places=9)


class NoOverlappingCampaignTest(unittest.TestCase):
    def test_second_signal_is_ignored_while_first_campaign_is_open(self):
        entry = 100.0
        n = 20
        # Signal at bar0 opens a LONG at bar1's open; price then stays inside
        # the TP1/stop band for the rest of the series (forced end-of-data),
        # so the campaign remains open the whole time.
        closes = [entry] + [entry + 0.05 * ((-1) ** i) for i in range(n - 1)]
        bars = make_bars(closes)
        side_series = pd.Series([0] * n, dtype="int8")
        side_series.iloc[0] = 1
        side_series.iloc[5] = -1  # fabricated opposite signal while campaign is open

        campaigns = replay_side_series("TESTUSDT", bars, side_series, variant="RAW")
        self.assertEqual(len(campaigns), 1)
        self.assertTrue(campaigns[0]["forced_end_of_data"])
        self.assertEqual(campaigns[0]["entry_index"], 1)


if __name__ == "__main__":
    unittest.main()
