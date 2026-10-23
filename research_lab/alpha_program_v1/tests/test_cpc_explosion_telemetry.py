from __future__ import annotations

import copy
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.cpc_explosion_telemetry import (
    OBSERVATION_SCHEMA,
    OUTCOME_SCHEMA,
    plan_fetch_makespan_seconds,
    build_observation,
    compute_forward_outcome,
    load_config,
    observation_id,
    latest_closed_boundary,
)

CONFIG_PATH = Path(__file__).parents[2] / "config" / "cpc_explosion_telemetry_v1.json"
FIVE = 300_000
BOUNDARY = 1_790_000_100_000            # multiple of 5m
DECISION = BOUNDARY - 1
HOUR_MS = 3_600_000
HOURLY_DECISION = (BOUNDARY // HOUR_MS) * HOUR_MS - 1   # last closed-1h decision_time


def _bar(index: int, *, count: int = 48, o=1.0, h=1.001, l=0.999, c=1.0,
         q=100_000.0, tb=0.5, trades=100) -> dict:
    open_time = BOUNDARY - (count - index) * FIVE
    return {"open_time": open_time, "close_time": open_time + FIVE - 1,
            "open": o, "high": h, "low": l, "close": c, "volume": q,
            "quote_volume": q, "taker_buy_quote": q * tb, "trades": trades,
            "closed": True}


def flat_bars(count: int = 48) -> list[dict]:
    return [_bar(i, count=count) for i in range(count)]


def impulse_bars(*, closes, quote=600_000.0, taker=0.6125) -> list[dict]:
    """Flat market, then three impulse bars closing at ``closes``."""
    bars = flat_bars()
    previous = 1.0
    for offset, close in zip((-3, -2, -1), closes):
        index = 48 + offset
        bars[index] = _bar(index, o=previous, h=close, l=previous - 0.0005, c=close,
                           q=quote, tb=taker)
        previous = close
    return bars


def oi_flat(latest_jump: float = 0.0, *, count: int = 40) -> dict:
    latest = (DECISION // FIVE) * FIVE
    samples = {latest - i * FIVE: 1000.0 for i in range(count)}
    samples[latest] = 1000.0 * (1.0 + latest_jump)
    return {"samples": samples, "receipts": {ms: ms + 60_000 for ms in samples},
            "error": None}


HOURLY_OK = {
    "snapshot": {"snapshot_id": "snap", "decision_time": HOURLY_DECISION,
                 "as_of_ms": HOURLY_DECISION + 15_000},
    "row": {"liquidity_eligible": True, "liquidity_median_daily_quote_30d": 50_000_000.0,
            "liquidity_coverage_7d": 1.0, "liquidity_history_continuous_30d": True,
            "quote_volume": 5_000_000.0},
    "error": None,
}
EXCHANGE_OK = {"state": "TRADEABLE", "source_ref": "exchange_info.json"}
BOOK_OK = {"state": "OK", "bid": 0.9999, "ask": 1.0001, "received_at_ms": DECISION + 20_000}


def observe(bars, *, oi=None, hourly=HOURLY_OK, exchange=EXCHANGE_OK, book=BOOK_OK,
            symbol="TESTUSDT", as_of_ms=DECISION + 25_000, bars_error=None, config=None,
            demo_compat=None):
    return build_observation(
        symbol=symbol, decision_time=DECISION, as_of_ms=as_of_ms, bars=bars,
        bars_error=bars_error, oi=oi if oi is not None else oi_flat(),
        hourly=hourly, exchange=exchange, book=book, demo_compat=demo_compat,
        config=config or load_config(CONFIG_PATH))


class ConfigTests(unittest.TestCase):
    def test_config_is_experimental_zero_authority_and_hashed(self) -> None:
        config = load_config(CONFIG_PATH)
        self.assertEqual("EXPERIMENTAL_OBSERVATION_ONLY", config["status"])
        self.assertEqual("NONE", config["runtime_authority"])
        self.assertEqual("NONE", config["execution_authority"])
        self.assertAlmostEqual(1.0, sum(config["weights"].values()))
        self.assertEqual(0.70, config["trigger_threshold"])
        self.assertEqual(64, len(config["config_sha256"]))

    def test_invalid_config_is_rejected(self) -> None:
        import json
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        raw["weights"]["price_impulse"] = 0.9
        with self.assertRaises(ValueError):
            load_config(raw)
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        raw["execution_authority"] = "FULL"
        with self.assertRaises(ValueError):
            load_config(raw)

    def test_boundary_is_latest_closed_5m(self) -> None:
        self.assertEqual(BOUNDARY, latest_closed_boundary(BOUNDARY + 17_000))
        self.assertEqual(BOUNDARY, latest_closed_boundary(BOUNDARY))
        self.assertEqual(BOUNDARY - FIVE, latest_closed_boundary(BOUNDARY - 1))


class ScoreMathTests(unittest.TestCase):
    def test_midpoint_inputs_give_exact_half_component_scores(self) -> None:
        # volume ratio 3 = geometric midpoint of [1.5, 6]; impulse 2.5 ATR;
        # taker accel .225; OI z 3; compression/breakout fully satisfied.
        closes = (1.0 + 0.005 / 3, 1.0 + 0.010 / 3, 1.005)
        bars = impulse_bars(closes=closes, quote=300_000.0, taker=0.6125)
        obs = observe(bars, oi=oi_flat(0.003))
        c = obs["components"]
        self.assertEqual(OBSERVATION_SCHEMA, obs["schema_version"])
        self.assertAlmostEqual(3.0, c["volume_acceleration"]["raw"]["ratio"])
        self.assertAlmostEqual(0.5, c["volume_acceleration"]["score"])
        self.assertAlmostEqual(2.5, c["price_impulse"]["raw"]["impulse_atr"])
        self.assertAlmostEqual(0.5, c["price_impulse"]["score"])
        self.assertAlmostEqual(0.225, c["taker_flow_acceleration"]["raw"]["accel"])
        self.assertAlmostEqual(0.5, c["taker_flow_acceleration"]["score"])
        self.assertAlmostEqual(3.0, c["oi_acceleration"]["raw"]["z"], places=6)
        self.assertAlmostEqual(0.5, c["oi_acceleration"]["score"], places=6)
        self.assertAlmostEqual(1.0, c["compression_breakout"]["score"])
        expected = 0.30 * 0.5 + 0.25 * 0.5 + 0.20 * 0.5 + 0.15 * 0.5 + 0.10 * 1.0
        self.assertAlmostEqual(0.55, expected)
        self.assertAlmostEqual(expected, obs["total_score"], places=6)
        self.assertAlmostEqual(0.15, c["volume_acceleration"]["contribution"])
        self.assertEqual("long", obs["direction"])
        self.assertEqual("NOT_TRIGGERED", obs["trigger_status"])
        self.assertIn("score_below_threshold", obs["rejection_reasons"])

    def test_full_explosion_triggers_and_stays_zero_authority(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)
        obs = observe(bars, oi=oi_flat(0.03))
        self.assertAlmostEqual(1.0, obs["total_score"], places=6)
        self.assertEqual("TRIGGERED", obs["trigger_status"])
        self.assertEqual("ELIGIBLE", obs["eligibility"]["state"])
        for key in ("runtime_authority", "execution_authority"):
            self.assertEqual("NONE", obs[key])
        self.assertIs(False, obs["eligible_for_execution"])
        self.assertEqual("NONE", obs["chase_permission"])
        self.assertEqual("NONE", obs["economic_validation"])
        self.assertEqual("EXPERIMENTAL_UNVALIDATED_OBSERVATION_HYPOTHESIS", obs["hypothesis_label"])

    def test_short_direction_is_symmetric(self) -> None:
        bars = impulse_bars(closes=(0.996, 0.992, 0.988), quote=600_000.0, taker=0.25)
        for i in (45, 46, 47):  # short impulse bars: high at open, low at close
            b = bars[i]
            b["high"], b["low"] = b["open"] + 0.0005, b["close"]
        obs = observe(bars, oi=oi_flat(0.03))
        self.assertEqual("short", obs["direction"])
        self.assertAlmostEqual(1.0, obs["components"]["taker_flow_acceleration"]["score"])
        self.assertAlmostEqual(1.0, obs["components"]["compression_breakout"]["score"])

    def test_missing_component_is_explicit_never_imputed(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)
        obs = observe(bars, oi={"samples": {}, "receipts": {}, "error": "oi_log_unavailable"})
        oi = obs["components"]["oi_acceleration"]
        self.assertEqual("MISSING", oi["state"])
        self.assertIsNone(oi["score"])
        self.assertIsNone(oi["contribution"])
        self.assertEqual(["oi_acceleration"], obs["missing_components"])
        self.assertAlmostEqual(0.85, obs["total_score"], places=6)  # 1.00 - 0.15 weight
        self.assertAlmostEqual(0.85, obs["available_weight"])
        self.assertAlmostEqual(0.15, obs["missing_weight"])
        self.assertAlmostEqual(1.0, obs["score_upper_bound"], places=6)
        self.assertEqual("MISSING", obs["data_quality"]["oi"])
        self.assertEqual("TRIGGERED", obs["trigger_status"])  # not a brittle hard AND

    def test_stale_oi_sample_is_missing_not_used(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)
        oi = oi_flat(0.03)
        shifted = {ms - 4 * FIVE: v for ms, v in oi["samples"].items()}  # 20m old
        obs = observe(bars, oi={"samples": shifted,
                                "receipts": {ms: ms + 60_000 for ms in shifted}, "error": None})
        self.assertEqual("MISSING", obs["components"]["oi_acceleration"]["state"])
        self.assertEqual("STALE", obs["data_quality"]["oi"])

    def test_missing_quote_fields_mark_volume_and_taker_missing(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012))
        for bar in bars:
            bar.pop("quote_volume"); bar.pop("taker_buy_quote")
        obs = observe(bars)
        self.assertEqual("MISSING", obs["components"]["volume_acceleration"]["state"])
        self.assertEqual("MISSING", obs["components"]["taker_flow_acceleration"]["state"])
        self.assertEqual("NOT_TRIGGERED", obs["trigger_status"])

    def test_zero_baseline_volume_uses_documented_floor(self) -> None:
        bars = flat_bars()
        for bar in bars[:45]:
            bar["quote_volume"] = 0.0; bar["taker_buy_quote"] = 0.0
        for i in (45, 46, 47):
            bars[i]["quote_volume"] = 300_000.0; bars[i]["taker_buy_quote"] = 150_000.0
        obs = observe(bars)
        raw = obs["components"]["volume_acceleration"]["raw"]
        self.assertTrue(raw["baseline_floored"])
        self.assertAlmostEqual(1.0, obs["components"]["volume_acceleration"]["score"])

    def test_insufficient_or_gapped_bars_are_unavailable(self) -> None:
        obs = observe(flat_bars(38))
        self.assertEqual("UNAVAILABLE", obs["trigger_status"])
        self.assertIsNone(obs["total_score"])
        self.assertIn("bars_insufficient", obs["rejection_reasons"])
        gapped = flat_bars()
        del gapped[30]
        obs = observe(gapped)
        self.assertEqual("UNAVAILABLE", obs["trigger_status"])
        self.assertIn("bars_not_contiguous", obs["rejection_reasons"])
        obs = observe(None, bars_error="http_429")
        self.assertEqual("UNAVAILABLE", obs["trigger_status"])
        self.assertIn("bars_unavailable:http_429", obs["rejection_reasons"])

    def test_last_bar_must_be_the_decision_bar(self) -> None:
        bars = flat_bars()[:-1]  # newest closed bar missing
        obs = observe(bars + [copy.deepcopy(bars[-1])] * 0)
        self.assertEqual("UNAVAILABLE", obs["trigger_status"])
        self.assertIn("bars_not_at_decision", obs["rejection_reasons"])


class CausalityTests(unittest.TestCase):
    def test_bars_after_decision_are_ignored_and_cannot_change_score(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)
        baseline = observe(bars, oi=oi_flat(0.03))
        future = _bar(48, count=47, o=1.012, h=9.0, l=1.0, c=9.0, q=9e9, tb=1.0)
        future["open_time"], future["close_time"] = BOUNDARY, BOUNDARY + FIVE - 1
        with_future = observe(bars + [future], oi=oi_flat(0.03))
        self.assertEqual(baseline["components"], with_future["components"])
        self.assertEqual(baseline["total_score"], with_future["total_score"])
        self.assertEqual(baseline["observation_id"], with_future["observation_id"])

    def test_oi_sample_after_decision_or_after_knowledge_cutoff_is_not_used(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)
        oi = oi_flat(0.0)
        latest = max(oi["samples"])
        oi["samples"][latest + FIVE] = 5000.0            # stamped after decision
        oi["receipts"][latest + FIVE] = latest + FIVE + 1
        obs = observe(bars, oi=oi)
        self.assertAlmostEqual(0.0, obs["components"]["oi_acceleration"]["raw"]["change"])
        late = oi_flat(0.03)
        late["receipts"] = {ms: DECISION + 999_000 for ms in late["samples"]}  # after as_of
        obs = observe(bars, oi=late, as_of_ms=DECISION + 25_000)
        self.assertEqual("MISSING", obs["components"]["oi_acceleration"]["state"])

    def test_knowledge_cutoff_never_precedes_decision(self) -> None:
        with self.assertRaises(ValueError):
            observe(flat_bars(), as_of_ms=DECISION - 1)
        obs = observe(flat_bars())
        self.assertGreaterEqual(obs["knowledge_cutoff_ms"], obs["decision_time"])

    def test_hourly_context_after_decision_is_rejected(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)
        hourly = copy.deepcopy(HOURLY_OK)
        hourly["snapshot"]["decision_time"] = DECISION + 1
        obs = observe(bars, hourly=hourly)
        self.assertEqual("FUTURE_CONTEXT", obs["data_quality"]["hourly_context"])
        self.assertIsNone(obs["liquidity_divergence"]["normal_30d_failed"])
        stale = copy.deepcopy(HOURLY_OK)
        stale["snapshot"]["as_of_ms"] = DECISION - 20_000_000
        obs = observe(bars, hourly=stale)
        self.assertEqual("STALE", obs["data_quality"]["hourly_context"])

    def test_observation_id_is_stable_and_config_independent(self) -> None:
        self.assertEqual(observation_id("AAAUSDT", DECISION), observation_id("AAAUSDT", DECISION))
        self.assertNotEqual(observation_id("AAAUSDT", DECISION), observation_id("BBBUSDT", DECISION))
        self.assertNotEqual(observation_id("AAAUSDT", DECISION),
                            observation_id("AAAUSDT", DECISION + FIVE))
        a = observe(impulse_bars(closes=(1.004, 1.008, 1.012)), as_of_ms=DECISION + 25_000)
        b = observe(impulse_bars(closes=(1.004, 1.008, 1.012)), as_of_ms=DECISION + 200_000)
        self.assertEqual(a["observation_id"], b["observation_id"])


class EligibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)

    def test_exchangeability_and_cost_are_the_only_hard_diagnostic_gates(self) -> None:
        obs = observe(self.bars, exchange={"state": "NOT_LISTED", "source_ref": "x"})
        self.assertEqual("TRIGGERED_INELIGIBLE", obs["trigger_status"])
        self.assertIn("not_exchangeable:NOT_LISTED", obs["eligibility"]["reasons"])
        obs = observe(self.bars, exchange={"state": "UNKNOWN", "source_ref": None})
        self.assertIn("not_exchangeable:UNKNOWN", obs["eligibility"]["reasons"])
        wide = {"state": "OK", "bid": 1.0, "ask": 1.01, "received_at_ms": DECISION + 20_000}
        obs = observe(self.bars, book=wide)
        self.assertEqual("TRIGGERED_INELIGIBLE", obs["trigger_status"])
        self.assertTrue(any(r.startswith("spread_above_ceiling") for r in obs["eligibility"]["reasons"]))
        obs = observe(self.bars, book={"state": "MISSING"})
        self.assertIn("spread_unobservable", obs["eligibility"]["reasons"])
        self.assertAlmostEqual(2.0, observe(self.bars)["cost_observability"]["spread_bps"], places=3)

    def test_spread_is_marked_as_measured_after_decision(self) -> None:
        cost = observe(self.bars)["cost_observability"]
        self.assertEqual(20_000, cost["measured_after_decision_ms"])


class ExchangeabilitySeparationTests(unittest.TestCase):
    """Public tradeability + BBO decide eligibility; Demo compatibility is a separate field."""

    def setUp(self) -> None:
        self.bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75)

    def test_stale_demo_cache_is_unknown_and_never_blocks_public_eligibility(self) -> None:
        stale = {"state": "UNKNOWN", "reason": "exchange_info_stale", "source_ref": "cache@age_ms=950400000"}
        obs = observe(self.bars, demo_compat=stale)
        self.assertEqual("ELIGIBLE", obs["eligibility"]["state"])
        self.assertEqual("TRIGGERED", obs["trigger_status"])
        self.assertEqual("TRADEABLE", obs["exchangeability"]["public"]["state"])
        self.assertEqual("UNKNOWN", obs["exchangeability"]["demo_compat"]["state"])
        self.assertEqual("exchange_info_stale", obs["exchangeability"]["demo_compat"]["reason"])
        self.assertEqual("UNKNOWN", obs["data_quality"]["demo_compat"])
        self.assertEqual("OK", obs["data_quality"]["exchange"])
        self.assertIn("demo_compat:UNKNOWN", obs["diagnostics"])

    def test_missing_demo_input_defaults_to_unknown_never_compatible(self) -> None:
        obs = observe(self.bars)
        self.assertEqual("UNKNOWN", obs["exchangeability"]["demo_compat"]["state"])
        self.assertEqual("not_provided", obs["exchangeability"]["demo_compat"]["reason"])

    def test_invalid_demo_state_is_coerced_to_unknown(self) -> None:
        obs = observe(self.bars, demo_compat={"state": "COMPATIBLE!"})
        self.assertEqual("UNKNOWN", obs["exchangeability"]["demo_compat"]["state"])

    def test_demo_states_are_recorded_but_do_not_change_eligibility(self) -> None:
        for state in ("TRADEABLE", "NOT_TRADEABLE"):
            obs = observe(self.bars, demo_compat={"state": state, "reason": None, "source_ref": "c"})
            self.assertEqual(state, obs["exchangeability"]["demo_compat"]["state"])
            self.assertEqual("ELIGIBLE", obs["eligibility"]["state"])
        self.assertNotIn("demo_compat:TRADEABLE", observe(
            self.bars, demo_compat={"state": "TRADEABLE"})["diagnostics"])

    def test_public_not_tradeable_is_ineligible_even_if_demo_says_tradeable(self) -> None:
        obs = observe(self.bars, exchange={"state": "NOT_TRADEABLE", "source_ref": "pub"},
                      demo_compat={"state": "TRADEABLE"})
        self.assertEqual("TRIGGERED_INELIGIBLE", obs["trigger_status"])
        self.assertIn("not_exchangeable:NOT_TRADEABLE", obs["eligibility"]["reasons"])
        self.assertEqual("TRADEABLE", obs["exchangeability"]["demo_compat"]["state"])


class FetchCapacityConfigTests(unittest.TestCase):
    def test_makespan_is_bounded_by_workers_latency_and_pacing(self) -> None:
        fetch = {"workers": 16, "pacing_seconds": 0.05}
        self.assertAlmostEqual(33.0, plan_fetch_makespan_seconds(516, fetch, latency_s=1.0))   # 33 waves
        shipped = load_config(CONFIG_PATH)["fetch"]
        self.assertEqual(shipped["timeout_seconds"], shipped["assumed_latency_seconds"])       # worst case
        self.assertAlmostEqual(1.0, plan_fetch_makespan_seconds(1, fetch, latency_s=1.0))
        slow = {"workers": 4, "pacing_seconds": 0.12}
        self.assertGreater(plan_fetch_makespan_seconds(516, slow, latency_s=1.0), 100.0)
        paced = {"workers": 512, "pacing_seconds": 0.12}
        self.assertAlmostEqual(515 * 0.12 + 1.0, plan_fetch_makespan_seconds(516, paced, latency_s=1.0))

    def test_config_that_cannot_cover_the_planned_universe_is_rejected(self) -> None:
        import json
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cfg = load_config(raw)
        self.assertLessEqual(plan_fetch_makespan_seconds(
            cfg["fetch"]["planned_universe"], cfg["fetch"], latency_s=cfg["fetch"]["assumed_latency_seconds"]),
            0.8 * cfg["fetch"]["cycle_deadline_seconds"])
        self.assertGreaterEqual(cfg["fetch"]["planned_universe"], 516)
        raw["fetch"]["workers"] = 4                      # the failed live configuration
        with self.assertRaises(ValueError):
            load_config(raw)
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        raw["fetch"]["max_requests_per_cycle"] = 200      # cannot cover the universe
        with self.assertRaises(ValueError):
            load_config(raw)


class LateEntryTests(unittest.TestCase):
    def test_fresh_breakout_vs_mature_move(self) -> None:
        fresh = observe(impulse_bars(closes=(1.0005, 1.001, 1.0025), quote=600_000.0, taker=0.75))
        self.assertEqual("FRESH", fresh["extension"]["late_entry_risk"])
        mature = flat_bars()
        price = 1.0
        for i in range(36, 48):  # steady 12-bar run-up = 60 minutes
            nxt = price + 0.004
            mature[i] = _bar(i, o=price, h=nxt, l=price - 0.0005, c=nxt, q=600_000.0, tb=0.75)
            price = nxt
        obs = observe(mature, oi=oi_flat(0.03))
        self.assertEqual("MATURE", obs["extension"]["late_entry_risk"])
        self.assertGreater(obs["extension"]["run_up_60m_atr"], 8.0)
        self.assertEqual("NONE", obs["chase_permission"])
        self.assertEqual("long", obs["direction"])
        self.assertIn("breakout_level", obs["extension"])


class PhaRegressionTests(unittest.TestCase):
    """Observed 2026-09-25T18:59:59.999Z closed-1h shape (hourly numbers are
    the recorded live values; the 5m tape is a synthetic surge of that shape)."""

    def test_pha_shape_is_observed_without_touching_cpc_eligibility(self) -> None:
        hourly = {
            "snapshot": {"snapshot_id": "pha-snap", "decision_time": HOURLY_DECISION,
                         "as_of_ms": HOURLY_DECISION + 15_000},
            "row": {"liquidity_eligible": False,
                    "liquidity_median_daily_quote_30d": 3_904_449.31559,
                    "liquidity_coverage_7d": 1.0,
                    "liquidity_history_continuous_30d": True,
                    "quote_volume": 20_565_325.68606,
                    "signed_taker": 0.091262, "oi_change_6h_z30_rank": 0.110679,
                    "multi_horizon_momentum_rank": 0.990291},
            "error": None,
        }
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=2_000_000.0, taker=0.75)
        obs = observe(bars, oi=oi_flat(0.03), hourly=hourly, symbol="PHAUSDT")
        div = obs["liquidity_divergence"]
        self.assertTrue(div["normal_30d_failed"])
        self.assertAlmostEqual(3_904_449.31559, div["median_daily_quote_30d"])
        self.assertTrue(div["current_liquidity_accel_passed"])
        self.assertTrue(div["divergence"])
        self.assertGreaterEqual(div["rolling_1h_quote"], 2_000_000.0)
        self.assertEqual("TRIGGERED", obs["trigger_status"])
        self.assertEqual("OK", obs["data_quality"]["hourly_context"])
        ctx = obs["cpc_context"]
        self.assertEqual("pha-snap", ctx["snapshot_id"])
        self.assertIs(False, ctx["liquidity_eligible"])
        self.assertAlmostEqual(0.091262, ctx["signed_taker"])
        self.assertAlmostEqual(0.110679, ctx["oi_change_6h_z30_rank"])
        self.assertIs(False, obs["eligible_for_execution"])
        self.assertEqual("NONE", obs["execution_authority"])

    def test_no_divergence_when_normal_liquidity_passes(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=2_000_000.0, taker=0.75)
        obs = observe(bars, oi=oi_flat(0.03))
        self.assertFalse(obs["liquidity_divergence"]["normal_30d_failed"])
        self.assertFalse(obs["liquidity_divergence"]["divergence"])

    def test_missing_hourly_context_is_explicit(self) -> None:
        bars = impulse_bars(closes=(1.004, 1.008, 1.012), quote=2_000_000.0, taker=0.75)
        obs = observe(bars, hourly={"snapshot": None, "row": None, "error": "symbol_not_in_snapshot"})
        self.assertEqual("MISSING", obs["data_quality"]["hourly_context"])
        self.assertIsNone(obs["liquidity_divergence"]["normal_30d_failed"])
        self.assertEqual("TRIGGERED", obs["trigger_status"])


def _tracked_observation(direction: str = "long") -> dict:
    return {"observation_id": "obs-1", "symbol": "TESTUSDT", "decision_time": DECISION,
            "direction": direction, "reference_price": 1.0,
            "extension": {"atr_prior": 0.01, "breakout_level": 0.99}}


def _forward(bars_spec) -> list[dict]:
    rows = []
    for i, (o, h, l, c) in enumerate(bars_spec):
        open_time = BOUNDARY + i * FIVE
        rows.append({"open_time": open_time, "close_time": open_time + FIVE - 1,
                     "open": o, "high": h, "low": l, "close": c, "closed": True})
    return rows


class ForwardOutcomeTests(unittest.TestCase):
    def test_mfe_mae_and_return_for_long_over_15m(self) -> None:
        bars = _forward([(1.0, 1.02, 0.995, 1.01), (1.01, 1.03, 1.0, 1.02),
                         (1.02, 1.025, 0.99, 1.005)])
        out = compute_forward_outcome(_tracked_observation(), bars, horizon_ms=900_000,
                                      known_at_ms=BOUNDARY + 900_000 + 10_000,
                                      retest_tolerance_atr=0.25)
        self.assertEqual(OUTCOME_SCHEMA, out["schema_version"])
        self.assertEqual("MATURED", out["state"])
        self.assertEqual(3, out["bars_used"])
        self.assertAlmostEqual(0.005, out["forward_return"])
        self.assertAlmostEqual(0.03, out["mfe"])
        self.assertAlmostEqual(-0.01, out["mae"])
        self.assertAlmostEqual(3.0, out["mfe_atr"])
        self.assertAlmostEqual(-1.0, out["mae_atr"])
        self.assertEqual("NONE", out["execution_authority"])

    def test_short_direction_flips_excursions(self) -> None:
        bars = _forward([(1.0, 1.02, 0.97, 0.98)])
        out = compute_forward_outcome(_tracked_observation("short"), bars, horizon_ms=FIVE,
                                      known_at_ms=BOUNDARY + FIVE + 5_000, retest_tolerance_atr=0.25)
        self.assertAlmostEqual(0.02, out["forward_return"])
        self.assertAlmostEqual(0.03, out["mfe"])
        self.assertAlmostEqual(-0.02, out["mae"])

    def test_incomplete_window_is_not_matured_and_future_bars_are_excluded(self) -> None:
        bars = _forward([(1.0, 1.02, 0.995, 1.01), (1.01, 1.03, 1.0, 1.02)])
        self.assertIsNone(compute_forward_outcome(
            _tracked_observation(), bars, horizon_ms=900_000,
            known_at_ms=BOUNDARY + 900_000 + 10_000, retest_tolerance_atr=0.25))
        three = _forward([(1.0, 1.02, 0.995, 1.01), (1.01, 1.03, 1.0, 1.02),
                          (1.02, 1.025, 0.99, 1.005), (1.005, 9.0, 0.1, 5.0)])
        out = compute_forward_outcome(_tracked_observation(), three, horizon_ms=900_000,
                                      known_at_ms=BOUNDARY + 900_000 + 10_000,
                                      retest_tolerance_atr=0.25)
        self.assertEqual(3, out["bars_used"])
        self.assertAlmostEqual(0.03, out["mfe"])
        # a bar whose close is after knowledge is never counted
        self.assertIsNone(compute_forward_outcome(
            _tracked_observation(), _forward([(1.0, 1.02, 0.995, 1.01)]), horizon_ms=FIVE,
            known_at_ms=BOUNDARY + 10, retest_tolerance_atr=0.25))

    def test_retest_then_resume_is_detected_on_closed_bars(self) -> None:
        # level 0.99, ATR .01, tolerance .25 ATR -> retest when low <= 0.9925
        bars = _forward([(1.0, 1.02, 0.999, 1.015), (1.015, 1.016, 0.991, 1.0),
                         (1.0, 1.03, 0.998, 1.025)])
        out = compute_forward_outcome(_tracked_observation(), bars, horizon_ms=900_000,
                                      known_at_ms=BOUNDARY + 900_000 + 10_000,
                                      retest_tolerance_atr=0.25)
        self.assertTrue(out["retest_observed"])
        self.assertEqual(BOUNDARY + FIVE, out["retest_bar_open_time"])
        self.assertTrue(out["resume_observed"])
        self.assertEqual(BOUNDARY + 2 * FIVE, out["resume_bar_open_time"])

    def test_no_retest_when_price_never_returns_to_level(self) -> None:
        bars = _forward([(1.0, 1.02, 0.999, 1.015)] * 3)
        out = compute_forward_outcome(_tracked_observation(), bars, horizon_ms=900_000,
                                      known_at_ms=BOUNDARY + 900_000 + 10_000,
                                      retest_tolerance_atr=0.25)
        self.assertFalse(out["retest_observed"])
        self.assertFalse(out["resume_observed"])
        self.assertIsNone(out["retest_bar_open_time"])


if __name__ == "__main__":
    unittest.main()
