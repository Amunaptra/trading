import copy
import unittest

from research_lab.alpha_program_v1.cpc_entry_quality import (
    evaluate_continuation_entry, evaluate_directional_alignment,
)


POLICY = {
    "schema_version": "CPCEntryQualityPolicyV1", "approval_status": "APPROVED",
    "enabled": True,
    "continuation_entry": {"enabled": True, "confirmation_timeframe": "5m",
                           "max_early_extension_r": "0.25",
                           "original_invalidation_r": "1",
                           "max_resume_extension_r": "0.25"},
}
NOW = 3_600_000 + 1_800_000


def snapshot(**values):
    row = {"symbol": "TESTUSDT", "close": 100, "atr14": 4,
           "return_4": -0.01, "return_12": -0.02,
           "multi_horizon_momentum": -0.015,
           "relative_btc_12": -0.01, "relative_universe_12": -0.01}
    row.update(values)
    return {"rows": [row]}


def candidate(side="short"):
    return {"symbol": "TESTUSDT", "side": side, "decision_time": 3_600_000}


def mature_policy():
    policy = copy.deepcopy(POLICY)
    policy["continuation_entry"]["long_mature_impulse_guard"] = {
        "enabled": True, "action": "require_retest_resume",
        "min_rsi14": "80", "min_ema20_atr_extension": "2.4",
        "max_momentum_acceleration": "0.02", "min_trend_age": "8",
        "extreme_min_rsi14": "90",
        "extreme_min_ema20_atr_extension": "5.0",
    }
    return policy


def impulse_policy():
    policy = copy.deepcopy(POLICY)
    policy["continuation_entry"]["decision_impulse_guard"] = {
        "enabled": True, "action": "require_retest_resume",
        "baseline": "pre_decision_atr14",
        "min_directional_body_pre_atr": "1.5",
        "min_range_pre_atr": "1.75",
        "min_directional_close_location": "0.75",
    }
    return policy


def weak_close_policy():
    policy = copy.deepcopy(POLICY)
    policy["continuation_entry"]["long_weak_close_guard"] = {
        "enabled": True, "action": "require_retest_resume",
        "min_directional_close_location": "0.60",
        "max_return_4": "0", "max_momentum_acceleration": "0",
    }
    return policy


def pre_signal_leg_policy():
    policy = copy.deepcopy(POLICY)
    policy["continuation_entry"]["pre_signal_leg_guard"] = {
        "enabled": True, "action": "require_deep_retest_resume",
        "lookback_bars": 4, "min_directional_extension_r": "1.5",
        "min_retrace_r": "0.25",
    }
    return policy


def bar(offset, *, high, low, close):
    return {"symbol": "TESTUSDT", "timeframe": "5m", "closed": True,
            "close_time": 3_600_000 + offset, "high": high, "low": low,
            "close": close}


class DirectionalAlignmentTests(unittest.TestCase):
    def test_relative_weakness_does_not_short_positive_asset(self):
        result = evaluate_directional_alignment(
            candidate=candidate(),
            snapshot=snapshot(return_4=.01, return_12=.05,
                              multi_horizon_momentum=.03,
                              relative_btc_12=-.02, relative_universe_12=-.03),
            policy=POLICY)
        self.assertEqual("REJECTED", result["status"])
        self.assertIn("short_return_12_not_negative", result["reasons"])

    def test_bearish_asset_is_rejected_in_bullish_btc_and_universe(self):
        result = evaluate_directional_alignment(
            candidate=candidate(),
            snapshot=snapshot(return_12=-.02, relative_btc_12=-.06,
                              relative_universe_12=-.05), policy=POLICY)
        self.assertEqual("REJECTED", result["status"])
        self.assertIn("short_btc_regime_not_bearish", result["reasons"])
        self.assertIn("short_universe_regime_not_bearish", result["reasons"])

    def test_absolute_bearish_short_passes(self):
        result = evaluate_directional_alignment(
            candidate=candidate(), snapshot=snapshot(), policy=POLICY)
        self.assertEqual("PASSED", result["status"])

    def test_long_is_unchanged_in_short_only_phase(self):
        result = evaluate_directional_alignment(
            candidate=candidate("long"), snapshot=snapshot(), policy=POLICY)
        self.assertEqual("PASSED", result["status"])


class ContinuationEntryTests(unittest.TestCase):
    def test_dash_like_extended_leg_requires_deep_retest(self):
        dash = snapshot(close=62.95, atr14=1.4735714285714276,
                        return_4=.05956283463972099)
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=dash, closed_5m_bars=[],
            quote={"best_ask": "63.48"}, policy=pre_signal_leg_policy(),
            now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("pre_signal_leg_extended_waiting_deep_retest",
                         result["reason"])
        self.assertGreater(
            float(result["pre_signal_leg_metrics"]["leg_extension_r"]), 1.5)

    def test_dash_like_shallow_signal_retest_is_not_enough(self):
        dash = snapshot(close=62.95, atr14=1.4735714285714276,
                        return_4=.05956283463972099)
        bars = [bar(300_000, high=63.45, low=62.90, close=63.20),
                bar(600_000, high=63.60, low=63.10, close=63.50)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=dash, closed_5m_bars=bars,
            quote={"best_ask": "63.52"}, policy=pre_signal_leg_policy(),
            now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("pre_signal_leg_extended_waiting_deep_retest",
                         result["reason"])
        self.assertLess(float(result["required_retest_level"]), 62.59)

    def test_extended_leg_deep_retest_and_resume_can_still_enter(self):
        dash = snapshot(close=62.95, atr14=1.4735714285714276,
                        return_4=.05956283463972099)
        bars = [bar(300_000, high=62.80, low=62.40, close=62.60),
                bar(600_000, high=62.95, low=62.55, close=62.90)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=dash, closed_5m_bars=bars,
            quote={"best_ask": "62.90"}, policy=pre_signal_leg_policy(),
            now_ms=NOW)
        self.assertEqual("READY", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])

    def test_normal_leg_keeps_existing_retest_contract(self):
        normal = snapshot(close=100, atr14=4, return_4=.02)
        bars = [bar(300_000, high=101, low=99.8, close=100.5),
                bar(600_000, high=101.2, low=100.4, close=101.1)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=normal, closed_5m_bars=bars,
            quote={"best_ask": "101.3"}, policy=pre_signal_leg_policy(),
            now_ms=NOW)
        self.assertEqual("READY", result["status"])

    def test_bless_like_weak_decelerating_close_requires_retest(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(return_4=.05468,
                              decision_candle_close_location=.54027,
                              momentum_acceleration_1h_vs_prior3=-.00749),
            closed_5m_bars=[], quote={"best_ask": "101.2"},
            policy=weak_close_policy(), now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])
        self.assertEqual("long_weak_close_requires_retest", result["reason"])

    def test_vtho_like_negative_4h_weak_close_requires_retest(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(return_4=-.03664,
                              decision_candle_close_location=.42105,
                              momentum_acceleration_1h_vs_prior3=.02818),
            closed_5m_bars=[], quote={"best_ask": "101.2"},
            policy=weak_close_policy(), now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("long_weak_close_requires_retest", result["reason"])

    def test_observed_winner_profiles_keep_early_route(self):
        cases = (
            (-.00750, .89171, -.01198),  # BTR: pullback but strong directional close
            (.00247, .63652, -.02115),   # ACU: deceleration but adequate close
            (.01642, .53834, .01131),    # CAKE: weak close but positive 4h and acceleration
            (.04096, .58159, .00406),    # ETC: weak close but positive 4h and acceleration
        )
        for return_4, close_location, acceleration in cases:
            with self.subTest(return_4=return_4, close_location=close_location):
                result = evaluate_continuation_entry(
                    candidate=candidate("long"),
                    snapshot=snapshot(return_4=return_4,
                                      decision_candle_close_location=close_location,
                                      momentum_acceleration_1h_vs_prior3=acceleration),
                    closed_5m_bars=[], quote={"best_ask": "101.2"},
                    policy=weak_close_policy(), now_ms=NOW)
                self.assertEqual("EARLY_CONTINUATION", result["route"])

    def test_pendle_like_finished_impulse_cannot_use_early_route(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(close=2.5711, atr14=.071157,
                              pre_decision_atr14=.056907,
                              decision_candle_open=2.4612,
                              decision_candle_high=2.5902,
                              decision_candle_low=2.4529,
                              decision_candle_close_location=.8572),
            closed_5m_bars=[], quote={"best_ask": "2.5709"},
            policy=impulse_policy(), now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])
        self.assertEqual("decision_candle_impulse_requires_retest", result["reason"])

    def test_btr_like_finished_impulse_cannot_use_early_route(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(close=.05727, atr14=.00167857,
                              pre_decision_atr14=.00248857,
                              decision_candle_open=.05309,
                              decision_candle_high=.05785,
                              decision_candle_low=.05294,
                              decision_candle_close_location=.8944),
            closed_5m_bars=[], quote={"best_ask": ".05726"},
            policy=impulse_policy(), now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("decision_candle_impulse_requires_retest", result["reason"])

    def test_normal_decision_candle_keeps_early_route(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(pre_decision_atr14=4,
                              decision_candle_open=98,
                              decision_candle_high=101,
                              decision_candle_low=97,
                              decision_candle_close_location=.75),
            closed_5m_bars=[], quote={"best_ask": "101.2"},
            policy=impulse_policy(), now_ms=NOW)
        self.assertEqual("READY", result["status"])
        self.assertEqual("EARLY_CONTINUATION", result["route"])

    def test_mature_decelerating_long_is_demoted_to_retest(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(rsi14=86, ema20_atr_extension=3.1,
                              momentum_acceleration_1h_vs_prior3=.01,
                              trend_age_up=3),
            closed_5m_bars=[], quote={"best_ask": "101.2"},
            policy=mature_policy(), now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])
        self.assertEqual("long_mature_impulse_requires_retest", result["reason"])

    def test_strong_accelerating_extended_long_keeps_early_route(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(rsi14=86, ema20_atr_extension=3.1,
                              momentum_acceleration_1h_vs_prior3=.035,
                              trend_age_up=3),
            closed_5m_bars=[], quote={"best_ask": "101.2"},
            policy=mature_policy(), now_ms=NOW)
        self.assertEqual("READY", result["status"])
        self.assertEqual("EARLY_CONTINUATION", result["route"])

    def test_parabolic_extreme_cannot_use_strong_young_exception(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(rsi14=91.55, ema20_atr_extension=5.93,
                              momentum_acceleration_1h_vs_prior3=.037,
                              trend_age_up=4),
            closed_5m_bars=[], quote={"best_ask": "101.2"},
            policy=mature_policy(), now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])
        self.assertEqual("long_parabolic_extreme_requires_retest", result["reason"])
        self.assertTrue(result["mature_impulse_metrics"]["parabolic_extreme"])

    def test_very_old_extended_long_requires_retest_even_if_accelerating(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"),
            snapshot=snapshot(rsi14=86, ema20_atr_extension=3.1,
                              momentum_acceleration_1h_vs_prior3=.035,
                              trend_age_up=8),
            closed_5m_bars=[], quote={"best_ask": "101.2"},
            policy=mature_policy(), now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])

    def test_early_continuation_is_ready_without_waiting_for_5m(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=[],
            quote={"best_ask": "101.2"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("READY", result["status"])
        self.assertEqual("EARLY_CONTINUATION", result["route"])

    def test_waits_for_retest(self):
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=[],
            quote={"best_ask": "101.3", "best_bid": "101.2"}, policy=POLICY,
            now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])

    def test_waits_for_later_resume_after_retest(self):
        bars = [bar(300_000, high=101, low=99.8, close=100.5)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "101.3"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("WATCHING_RESUME", result["status"])

    def test_early_route_expires_after_first_closed_5m_bar(self):
        bars = [bar(300_000, high=101, low=100.1, close=100.5)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "100.5"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])

    def test_long_retest_then_resume_is_ready(self):
        bars = [bar(300_000, high=101, low=99.8, close=100.5),
                bar(600_000, high=101.2, low=100.4, close=101.1)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "101.3"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("READY", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])

    def test_short_retest_then_resume_is_ready(self):
        bars = [bar(300_000, high=100.2, low=99, close=99.5),
                bar(600_000, high=99.6, low=98.8, close=98.9)]
        result = evaluate_continuation_entry(
            candidate=candidate("short"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_bid": "98.7"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("READY", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])

    def test_short_resume_must_still_hold_at_execution_touch(self):
        bars = [bar(300_000, high=100.2, low=99, close=99.5),
                bar(600_000, high=99.6, low=98.8, close=98.9)]
        result = evaluate_continuation_entry(
            candidate=candidate("short"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_bid": "99.1"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("WATCHING_RESUME", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])
        self.assertEqual("resume_breakout_not_holding_at_execution_touch",
                         result["reason"])

    def test_long_resume_must_still_hold_at_execution_touch(self):
        bars = [bar(300_000, high=101, low=99.8, close=100.5),
                bar(600_000, high=101.2, low=100.4, close=101.1)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "100.9"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("WATCHING_RESUME", result["status"])
        self.assertEqual("RETEST_RESUME", result["route"])
        self.assertEqual("resume_breakout_not_holding_at_execution_touch",
                         result["reason"])

    def test_move_beyond_quarter_r_arms_retest_instead_of_chasing(self):
        # 1R = 1.25 * ATR = 5; 0.25R = 1.25.
        bars = [bar(300_000, high=101.3, low=100.4, close=101)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "101.3"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("WATCHING_RETEST", result["status"])

    def test_original_invalidation_rejects_both_routes(self):
        bars = [bar(300_000, high=100, low=94.9, close=95.2)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "95.2"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("REJECTED_INVALIDATED", result["status"])

    def test_resume_chase_is_measured_from_retest_breakout(self):
        bars = [bar(300_000, high=101, low=99.8, close=100.5),
                bar(600_000, high=101.2, low=100.4, close=101.1)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "102.3"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("REJECTED_MISSED_MOVE", result["status"])
        self.assertEqual("resume_execution_touch_extension_exceeded", result["reason"])

    def test_stale_or_malformed_bars_fail_closed(self):
        bars = [bar(300_000, high="broken", low=99, close=100)]
        result = evaluate_continuation_entry(
            candidate=candidate("long"), snapshot=snapshot(), closed_5m_bars=bars,
            quote={"best_ask": "101.3"}, policy=POLICY, now_ms=NOW)
        self.assertEqual("UNAVAILABLE", result["status"])


if __name__ == "__main__":
    unittest.main()
