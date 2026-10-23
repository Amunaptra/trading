from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from research_lab.alpha_program_v1 import cpc_explosion_target_path as tp
from research_lab.alpha_program_v1.tests.test_cpc_explosion_telemetry import (
    DECISION, impulse_bars, observe, oi_flat,
)

CONFIG_PATH = Path(__file__).parents[2] / "config" / "cpc_explosion_target_path_v1.json"
CFG = tp.load_config(CONFIG_PATH)
RAW = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
MIN = 60_000
QUIET = CFG["episode"]["quiet_reset_ms"]
KNOWN = DECISION + 25_000
ENTRY_TIME = (KNOWN // MIN + 1) * MIN                        # minute-aligned; mid-minute is tested separately
ATR = 0.002


def cfg_with(**sections) -> dict:
    raw = copy.deepcopy(RAW)
    for section, changes in sections.items():
        raw[section].update(changes)
    return tp.load_config(raw)


def make_obs(*, symbol="AAAUSDT", direction="long", decision=DECISION, status="TRIGGERED", atr=ATR,
             known=KNOWN, risk="FRESH", oid=None) -> dict:
    return {"symbol": symbol, "direction": direction, "decision_time": decision,
            "observation_id": oid or f"{symbol}:{direction}:{decision}", "trigger_status": status,
            "total_score": 0.9, "knowledge_cutoff_ms": known, "config_sha256": "c" * 64,
            "reference_price": 1.0, "eligibility": {"state": "ELIGIBLE" if status == "TRIGGERED" else "INELIGIBLE",
                                                     "reasons": []},
            "extension": {"atr_prior": atr, "late_entry_risk": risk, "extension_atr": 0.5}}


def quote(*, bid=1.0999, ask=1.1001, requested=KNOWN + 1_000, received=None, exchange_time=None, state="OK"):
    received = requested + 400 if received is None else received
    return {"state": state, "bid": bid, "ask": ask, "requested_at_ms": requested, "received_at_ms": received,
            "exchange_time_ms": received - 300 if exchange_time is None else exchange_time, "source": "test"}


def hypothesis(direction="long", *, entry_time=None, cfg=CFG, atr=ATR, bbo=None, **obs_kw) -> dict:
    obs = make_obs(direction=direction, atr=atr, **obs_kw)
    bbo = bbo or quote(requested=(entry_time or KNOWN + 1_000) - 400, received=entry_time or KNOWN + 1_400)
    return tp.build_hypothesis(observation=obs, cohort=tp.cohort_of(obs), episode="ep1", entry_bbo=bbo,
                               frozen_at_ms=KNOWN + 2_000, cfg=cfg)


def minute_bars(hyp: dict, spec: dict[int, tuple[float, float]] | None = None, *, count=None, price=None,
                closed=True) -> list[dict]:
    """1m bars from the first post-entry bar; ``spec[i] = (high, low)`` overrides bar i."""
    spec = spec or {}
    entry = price if price is not None else hyp["entry"]["price"]
    total = (hyp["horizon_end_ms"] + 1 - hyp["first_bar_open_ms"]) // MIN if count is None else count
    bars = []
    for i in range(total):
        high, low = spec.get(i, (entry + 0.1 * ATR, entry - 0.1 * ATR))
        open_time = hyp["first_bar_open_ms"] + i * MIN
        bars.append({"open_time": open_time, "close_time": open_time + MIN - 1, "open": entry,
                     "high": high, "low": low, "close": entry, "closed": closed})
    return bars


def evaluate(hyp, bars, *, known=None, cfg=CFG):
    known = known if known is not None else hyp["horizon_end_ms"] + 10 * MIN
    return tp.evaluate_path(hyp, bars, known_at_ms=known, cfg=cfg)


class ConfigTests(unittest.TestCase):
    def test_shipped_geometry_is_explicit_config_driven_and_hashed(self) -> None:
        self.assertEqual("ATR1_STOP_2R_TARGET_4H_V1", CFG["geometry"]["version"])
        self.assertEqual((1.0, 1.0, 2.0, 4 * 3_600_000),
                         tuple(CFG["geometry"][k] for k in ("risk_atr_multiple", "stop_r", "target_r", "horizon_ms")))
        self.assertEqual(3_600_000, QUIET)
        self.assertEqual([300_000, 900_000, 3_600_000, 14_400_000], CFG["path"]["checkpoints_ms"])
        self.assertEqual(64, len(CFG["config_sha256"]))
        self.assertNotEqual(CFG["config_sha256"], cfg_with(geometry={"target_r": 3.0})["config_sha256"])
        self.assertEqual("NONE", CFG["runtime_authority"])
        self.assertEqual("NONE", CFG["execution_authority"])

    def test_config_must_be_zero_authority_experimental_and_sane(self) -> None:
        for mutate in (
            lambda r: r.update(execution_authority="LIVE"),
            lambda r: r.update(runtime_authority="V4"),
            lambda r: r.update(status="PROMOTED"),
            lambda r: r.update(schema_version="Other"),
            lambda r: r.update(enabled="yes"),
            lambda r: r["geometry"].update(target_r=0),
            lambda r: r["geometry"].update(horizon_ms=100_000),
            lambda r: r["path"].update(bar_ms=300_000),
            lambda r: r["path"].update(checkpoints_ms=[300_000, 99_000_000]),
            lambda r: r["path"].update(expire_after_ms=1),
            lambda r: r["episode"].update(quiet_reset_ms=100_000),
            lambda r: r["entry"].update(attempts=9),
        ):
            raw = copy.deepcopy(RAW)
            mutate(raw)
            with self.assertRaises(ValueError, msg=str(raw)[:80]):
                tp.load_config(raw)

    def test_capacity_contract_rejects_configs_that_cannot_poll_the_planned_set(self) -> None:
        for change in ({"workers": 1}, {"cycle_deadline_seconds": 10.0}, {"max_requests_per_cycle": 50},
                       {"max_weight_per_cycle": 100}, {"phase_start_deadline_seconds": 250.0},
                       {"watchdog_seconds": 200.0}):
            raw = copy.deepcopy(RAW)
            raw["fetch"].update(change)
            with self.assertRaises(ValueError, msg=str(change)):
                tp.load_config(raw)

    def test_shipped_capacity_numbers(self) -> None:
        fetch = CFG["fetch"]
        worst = tp.plan_fetch_makespan_seconds(fetch["max_requests_per_cycle"], fetch,
                                               latency_s=fetch["timeout_seconds"])
        self.assertLessEqual(worst, 0.8 * fetch["cycle_deadline_seconds"])       # 20 s of 45 s
        self.assertEqual(2, tp.kline_request_weight(CFG["geometry"]["horizon_ms"] // MIN))   # 240 bars
        self.assertLessEqual(fetch["max_requests_per_cycle"] * 2 + fetch["bbo_weight"],
                             fetch["max_weight_per_cycle"])
        self.assertEqual([1, 2, 5, 10], [tp.kline_request_weight(n) for n in (99, 100, 500, 1001)])


class EpisodeTests(unittest.TestCase):
    def assign(self, observations, prior=()):
        return tp.assign_episodes(observations, prior, CFG)

    @staticmethod
    def events(decisions):
        return [tp.episode_event(d) for d in decisions]

    def test_first_eligible_trigger_opens_and_later_same_direction_triggers_attach(self) -> None:
        first = self.assign([make_obs(decision=DECISION)])
        self.assertEqual(["OPEN"], [d["role"] for d in first])
        events = self.events(first)
        opened = first[0]["episode_id"]
        for step in (1, 2, 5, 11):
            later = self.assign([make_obs(decision=DECISION + step * 300_000)], events)
            self.assertEqual("ATTACH", later[0]["role"], step)
            self.assertEqual(opened, later[0]["episode_id"])
            self.assertEqual(1, len({tp.hypothesis_id(d["episode_id"]) for d in first + later}))

    def test_quiet_window_boundary_and_sliding_reset(self) -> None:
        events = self.events(self.assign([make_obs(decision=DECISION)]))
        just_inside = self.assign([make_obs(decision=DECISION + QUIET - 300_000)], events)
        self.assertEqual("ATTACH", just_inside[0]["role"])
        exactly = self.assign([make_obs(decision=DECISION + QUIET)], events)
        self.assertEqual("OPEN", exactly[0]["role"])                       # gap >= quiet window: reset
        self.assertNotEqual(events[0]["episode_id"], exactly[0]["episode_id"])
        # sliding: an attach at +55m extends the episode, so +110m (55 m after the last trigger) still attaches
        chain = events + self.events(self.assign([make_obs(decision=DECISION + 11 * 300_000)], events))
        self.assertEqual("ATTACH", self.assign([make_obs(decision=DECISION + 22 * 300_000)], chain)[0]["role"])
        self.assertEqual("OPEN", self.assign([make_obs(decision=DECISION + 23 * 300_000 + 300_000)], chain)[0]["role"])

    def test_opposite_direction_is_an_independent_episode(self) -> None:
        events = self.events(self.assign([make_obs(direction="long")]))
        short = self.assign([make_obs(direction="short", decision=DECISION + 300_000)], events)
        self.assertEqual("OPEN", short[0]["role"])
        self.assertNotEqual(events[0]["episode_id"], short[0]["episode_id"])
        again = self.assign([make_obs(direction="long", decision=DECISION + 600_000)], events + self.events(short))
        self.assertEqual(events[0]["episode_id"], again[0]["episode_id"])   # long episode unaffected by the short

    def test_ineligible_triggers_are_a_separate_cohort_never_mixed(self) -> None:
        eligible = self.assign([make_obs(status="TRIGGERED")])
        events = self.events(eligible)
        ineligible = self.assign([make_obs(status="TRIGGERED_INELIGIBLE", decision=DECISION + 300_000)], events)
        self.assertEqual("OPEN", ineligible[0]["role"])
        self.assertEqual("INELIGIBLE", ineligible[0]["cohort"])
        self.assertNotEqual(eligible[0]["episode_id"], ineligible[0]["episode_id"])
        self.assertEqual({"ELIGIBLE", "INELIGIBLE"}, {e["cohort"] for e in events + self.events(ineligible)})
        follow = self.assign([make_obs(status="TRIGGERED_INELIGIBLE", decision=DECISION + 600_000)],
                             events + self.events(ineligible))
        self.assertEqual(("ATTACH", ineligible[0]["episode_id"]), (follow[0]["role"], follow[0]["episode_id"]))

    def test_non_triggers_and_untracked_cohorts_are_ignored(self) -> None:
        skipped = [make_obs(status="NOT_TRIGGERED"), make_obs(status="UNAVAILABLE", symbol="BBBUSDT"),
                   make_obs(direction=None, symbol="CCCUSDT")]
        self.assertEqual([], self.assign(skipped))
        off = cfg_with(episode={"track_ineligible": False})
        self.assertEqual([], tp.assign_episodes([make_obs(status="TRIGGERED_INELIGIBLE")], [], off))

    def test_rerun_of_a_recorded_boundary_is_a_duplicate_not_a_second_episode(self) -> None:
        events = self.events(self.assign([make_obs()]))
        again = self.assign([make_obs()], events)
        self.assertEqual("DUPLICATE", again[0]["role"])
        self.assertEqual(events[0]["episode_id"], again[0]["episode_id"])
        older = self.assign([make_obs(decision=DECISION - 300_000)], events)      # out-of-order never reopens
        self.assertEqual("DUPLICATE", older[0]["role"])

    def test_event_and_identity_are_deterministic_and_compact(self) -> None:
        a, b = self.assign([make_obs()]), self.assign([make_obs()])
        self.assertEqual(a[0]["episode_id"], b[0]["episode_id"])
        self.assertEqual(tp.hypothesis_id(a[0]["episode_id"]), tp.hypothesis_id(b[0]["episode_id"]))
        event = tp.episode_event(a[0])
        self.assertEqual("OPENED", event["role"])
        self.assertEqual("NONE", event["execution_authority"])
        self.assertLess(len(json.dumps(event)), 600)


class HypothesisTests(unittest.TestCase):
    def test_long_uses_ask_stop_below_and_2r_target_above(self) -> None:
        hyp = hypothesis("long", entry_time=ENTRY_TIME)
        self.assertEqual("FROZEN", hyp["state"])
        self.assertEqual("ask", hyp["entry"]["side_basis"])
        self.assertAlmostEqual(1.1001, hyp["entry"]["price"])
        self.assertAlmostEqual(ATR, hyp["risk"]["r_distance"])
        self.assertAlmostEqual(1.1001 - ATR, hyp["stop_price"])
        self.assertAlmostEqual(1.1001 + 2 * ATR, hyp["target_price"])
        self.assertTrue(hyp["stop_price"] < hyp["entry"]["price"] < hyp["target_price"])

    def test_short_uses_bid_stop_above_and_2r_target_below(self) -> None:
        hyp = hypothesis("short", entry_time=ENTRY_TIME)
        self.assertEqual("bid", hyp["entry"]["side_basis"])
        self.assertAlmostEqual(1.0999, hyp["entry"]["price"])
        self.assertAlmostEqual(1.0999 + ATR, hyp["stop_price"])
        self.assertAlmostEqual(1.0999 - 2 * ATR, hyp["target_price"])

    def test_record_stamps_timestamps_quality_geometry_and_hashes(self) -> None:
        hyp = hypothesis("long", entry_time=ENTRY_TIME)
        self.assertEqual("CPCExplosionTargetHypothesisV2", hyp["schema_version"])
        self.assertEqual(CFG["geometry"]["version"], hyp["geometry_version"])
        self.assertEqual(CFG["config_sha256"], hyp["config_sha256"])
        self.assertEqual("c" * 64, hyp["observation_config_sha256"])
        self.assertEqual(KNOWN, hyp["trigger_known_at_ms"])
        self.assertEqual(ENTRY_TIME, hyp["entry"]["time_ms"])
        self.assertEqual(ENTRY_TIME + 4 * 3_600_000, hyp["horizon_end_ms"])
        bbo = hyp["entry"]["bbo"]
        self.assertEqual("OK", bbo["state"])
        self.assertEqual(300, bbo["age_ms"])
        self.assertGreaterEqual(bbo["requested_at_ms"], KNOWN)
        self.assertEqual({"atr": "OK", "bbo": "OK", "bbo_age": "OK", "timestamps": "OK", "entry_spread": "OK",
                          "geometry": "OK", "cohort_eligibility": "ELIGIBLE", "entry_delay": "IMMEDIATE",
                          "path_claim": "CONDITIONAL_ON_OBSERVED_FULL_1M_BARS"}, hyp["quality"])
        self.assertEqual("FRESH", hyp["opening_observation"]["late_entry_risk"])
        self.assertIn("not the live CPC structural stop", hyp["assumptions"])
        self.assertEqual([], hyp["unavailable_reasons"])

    def test_authority_fields_are_none_everywhere(self) -> None:
        for hyp in (hypothesis("long"), hypothesis("short", bbo={"state": "MISSING"})):
            self.assertEqual("NONE", hyp["runtime_authority"])
            self.assertEqual("NONE", hyp["execution_authority"])
            self.assertIs(False, hyp["eligible_for_execution"])
            self.assertEqual("NONE", hyp["chase_permission"])
            self.assertEqual("NONE", hyp["economic_validation"])
            self.assertIs(True, hyp["research_only"])
            self.assertIs(True, hyp["gross_only"])
            self.assertIs(False, hyp["costs_proven"])
        outcome = tp.unavailable_outcome(hypothesis("long", bbo={"state": "MISSING"}), known_at_ms=1)
        self.assertEqual(("NONE", "NONE", False), (outcome["runtime_authority"], outcome["execution_authority"],
                                                    outcome["eligible_for_execution"]))

    def test_first_bar_is_strictly_after_the_entry_time(self) -> None:
        aligned = hypothesis(entry_time=ENTRY_TIME)                          # entry exactly on a minute boundary
        self.assertEqual(ENTRY_TIME + MIN, aligned["first_bar_open_ms"])
        self.assertEqual(MIN, aligned["unobserved_prefix_ms"])
        mid = hypothesis(entry_time=ENTRY_TIME + 20_123)
        self.assertEqual(ENTRY_TIME + MIN, mid["first_bar_open_ms"])
        self.assertEqual(MIN - 20_123, mid["unobserved_prefix_ms"])

    def test_bbo_observed_before_trigger_knowledge_is_unavailable_never_used(self) -> None:
        hyp = hypothesis(bbo=quote(requested=KNOWN - 1, received=KNOWN + 500))
        self.assertEqual("UNAVAILABLE", hyp["state"])
        self.assertIn("bbo_precedes_trigger_knowledge", hyp["unavailable_reasons"])
        self.assertEqual("PRECEDES_KNOWLEDGE", hyp["quality"]["bbo"])
        self.assertEqual((None, None, None, None), (hyp["entry"]["price"], hyp["stop_price"], hyp["target_price"],
                                                    hyp["first_bar_open_ms"]))
        exactly = hypothesis(bbo=quote(requested=KNOWN, received=KNOWN + 500))
        self.assertEqual("FROZEN", exactly["state"])

    def test_missing_unproven_inputs_are_unavailable_and_nothing_is_invented(self) -> None:
        cases = {
            "atr_unavailable": hypothesis(atr=None),
            "atr_unavailable ": hypothesis(atr=0.0),
            "bbo_unavailable:missing": hypothesis(bbo={"state": "MISSING"}),
            "bbo_invalid_prices": hypothesis(bbo=quote(bid=1.1, ask=1.0)),
            "bbo_timestamps_unproven": hypothesis(bbo=quote(requested=KNOWN + 900, received=KNOWN + 100)),
            "trigger_knowledge_time_unavailable": hypothesis(known=None),
            "direction_unavailable": hypothesis(direction=None),
        }
        for reason, hyp in cases.items():
            with self.subTest(reason):
                self.assertEqual("UNAVAILABLE", hyp["state"])
                self.assertIn(reason.strip(), hyp["unavailable_reasons"])
                self.assertIsNone(hyp["entry"]["price"])
                self.assertIsNone(hyp["stop_price"])
                self.assertEqual("UNAVAILABLE", hyp["quality"]["geometry"])

    def test_stale_or_future_bbo_is_rejected_and_small_clock_skew_tolerated(self) -> None:
        stale = hypothesis(bbo=quote(exchange_time=KNOWN + 1_400 - 61_000))
        self.assertEqual("STALE", stale["quality"]["bbo"])
        self.assertEqual("UNAVAILABLE", stale["state"])
        future = hypothesis(bbo=quote(exchange_time=KNOWN + 1_400 + 6_000))
        self.assertEqual("UNAVAILABLE", future["state"])
        skew = hypothesis(bbo=quote(exchange_time=KNOWN + 1_400 + 800))
        self.assertEqual("FROZEN", skew["state"])
        self.assertEqual("CLOCK_SKEW_TOLERATED", skew["quality"]["bbo_age"])
        unknown_age = hypothesis(bbo=dict(quote(), exchange_time_ms=None))
        self.assertEqual("FROZEN", unknown_age["state"])
        self.assertEqual("UNPROVEN", unknown_age["quality"]["bbo_age"])             # recorded, not invented

    def test_geometry_that_would_go_non_positive_is_unavailable(self) -> None:
        hyp = hypothesis("long", atr=2.0, bbo=quote(bid=0.99, ask=1.0))
        self.assertEqual("UNAVAILABLE", hyp["state"])
        self.assertIn("geometry_invalid", hyp["unavailable_reasons"])

    def test_wide_entry_spread_is_flagged_but_recorded(self) -> None:
        hyp = hypothesis(bbo=quote(bid=1.0, ask=1.01))
        self.assertEqual("ABOVE_CEILING", hyp["quality"]["entry_spread"])
        self.assertEqual("FROZEN", hyp["state"])

    def test_config_geometry_flows_and_observation_is_not_mutated(self) -> None:
        cfg = cfg_with(geometry={"risk_atr_multiple": 1.5, "target_r": 3.0})
        obs = make_obs()
        before = copy.deepcopy(obs)
        hyp = tp.build_hypothesis(observation=obs, cohort="ELIGIBLE", episode="e", entry_bbo=quote(),
                                  frozen_at_ms=KNOWN + 5, cfg=cfg)
        self.assertEqual(before, obs)
        self.assertAlmostEqual(1.5 * ATR, hyp["risk"]["r_distance"])
        self.assertAlmostEqual(1.1001 + 3.0 * 1.5 * ATR, hyp["target_price"])
        self.assertAlmostEqual(1.1001 - 1.5 * ATR, hyp["stop_price"])

    def test_real_observation_feeds_the_hypothesis(self) -> None:
        obs = observe(impulse_bars(closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75),
                      oi=oi_flat(0.03))
        self.assertEqual("TRIGGERED", obs["trigger_status"])
        bbo = quote(bid=1.0121, ask=1.0123, requested=obs["knowledge_cutoff_ms"] + 200)
        hyp = tp.build_hypothesis(observation=obs, cohort=tp.cohort_of(obs), episode="e", entry_bbo=bbo,
                                  frozen_at_ms=obs["knowledge_cutoff_ms"] + 900, cfg=CFG)
        self.assertEqual("FROZEN", hyp["state"])
        self.assertAlmostEqual(obs["extension"]["atr_prior"], hyp["risk"]["r_distance"])
        self.assertEqual(obs["extension"]["late_entry_risk"], hyp["opening_observation"]["late_entry_risk"])


class PathTests(unittest.TestCase):
    def setUp(self) -> None:
        self.long = hypothesis("long", entry_time=ENTRY_TIME)
        self.short = hypothesis("short", entry_time=ENTRY_TIME)

    def hi(self, hyp, r):
        return hyp["entry"]["price"] + r * ATR

    def test_long_target_first_records_hit_times_and_gross_r(self) -> None:
        bars = minute_bars(self.long, {7: (self.hi(self.long, 2.05), self.long["entry"]["price"] - 0.2 * ATR)})
        result = evaluate(self.long, bars)
        self.assertEqual(("RESOLVED", tp.OBSERVED_TARGET_FIRST, "TARGET"),
                         (result["status"], result["state"], result["first_observed_hit_level"]))
        self.assertEqual(self.long["first_bar_open_ms"] + 7 * MIN, result["first_observed_hit_bar_open_ms"])
        self.assertEqual(9 * MIN - 1, result["observed_hit_offset_ms"]["max"])     # hit bar close - entry
        self.assertEqual(8 * MIN, result["observed_hit_offset_ms"]["min"])         # hit bar open - entry
        self.assertEqual(2.0, result["realized_r_gross"])
        self.assertGreaterEqual(result["mfe_r"], 2.0)
        self.assertGreater(result["mae_r"], -1.0)

    def test_long_stop_first(self) -> None:
        bars = minute_bars(self.long, {3: (self.long["entry"]["price"], self.long["stop_price"] - 0.0001)})
        result = evaluate(self.long, bars)
        self.assertEqual(tp.OBSERVED_STOP_FIRST, result["state"])
        self.assertEqual(-1.0, result["realized_r_gross"])
        self.assertLess(result["mae_r"], -1.0 + 1e-9)

    def test_short_target_and_stop_first(self) -> None:
        price = self.short["entry"]["price"]
        target = evaluate(self.short, minute_bars(self.short, {4: (price, self.short["target_price"] - 0.0001)}))
        self.assertEqual((tp.OBSERVED_TARGET_FIRST, 2.0), (target["state"], target["realized_r_gross"]))
        stop = evaluate(self.short, minute_bars(self.short, {2: (self.short["stop_price"] + 0.0001, price)}))
        self.assertEqual((tp.OBSERVED_STOP_FIRST, -1.0), (stop["state"], stop["realized_r_gross"]))

    def test_level_touch_is_inclusive_and_gap_through_counts(self) -> None:
        touch = evaluate(self.long, minute_bars(self.long, {1: (self.long["target_price"], self.long["entry"]["price"])}))
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, touch["state"])
        gap_bars = minute_bars(self.long)
        gap_bars[2].update(open=self.long["target_price"] + 0.01, high=self.long["target_price"] + 0.02,
                           low=self.long["target_price"] + 0.005, close=self.long["target_price"] + 0.01)
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, evaluate(self.long, gap_bars)["state"])

    def test_same_bar_touching_both_levels_is_ambiguous_never_a_win(self) -> None:
        both = {5: (self.long["target_price"] + 0.001, self.long["stop_price"] - 0.001)}
        result = evaluate(self.long, minute_bars(self.long, both))
        self.assertEqual(("RESOLVED", tp.AMBIGUOUS, "BOTH_SAME_BAR"),
                         (result["status"], result["state"], result["first_observed_hit_level"]))
        self.assertIsNone(result["realized_r_gross"])
        self.assertLess(result["mfe_r"], 0.5)          # the terminal bar's favourable extreme is not credited
        self.assertLess(result["mae_r"], -1.0)          # its adverse extreme is (conservative)
        short = evaluate(self.short, minute_bars(self.short, {0: (self.short["stop_price"] + 0.001,
                                                                  self.short["target_price"] - 0.001)}))
        self.assertEqual(tp.AMBIGUOUS, short["state"])

    def test_a_2r_touch_after_the_stop_is_not_a_win(self) -> None:
        price = self.long["entry"]["price"]
        bars = minute_bars(self.long, {5: (price, self.long["stop_price"] - 0.0002),
                                       9: (self.long["target_price"] + 0.01, price)})
        result = evaluate(self.long, bars)
        self.assertEqual(tp.OBSERVED_STOP_FIRST, result["state"])
        self.assertEqual(-1.0, result["realized_r_gross"])
        earlier = minute_bars(self.long, {5: (self.long["target_price"] + 0.001, price),
                                          9: (price, self.long["stop_price"] - 0.01)})
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, evaluate(self.long, earlier)["state"])

    def test_no_bar_at_or_before_the_entry_is_ever_used(self) -> None:
        hit = (self.long["target_price"] + 0.05, self.long["stop_price"] - 0.05)
        for offset in (-1, -3):
            pre = {"open_time": ENTRY_TIME + offset * MIN, "close_time": ENTRY_TIME + offset * MIN + MIN - 1,
                   "open": 1.0, "high": hit[0], "low": hit[1], "close": 1.0, "closed": True}
            result = evaluate(self.long, [pre] + minute_bars(self.long))
            self.assertEqual(tp.OBSERVED_NEITHER, result["state"], offset)
        entry_minute = {"open_time": ENTRY_TIME, "close_time": ENTRY_TIME + MIN - 1, "open": 1.0,
                        "high": hit[0], "low": 1.0, "close": 1.0, "closed": True}    # the bar containing the entry
        self.assertEqual(tp.OBSERVED_NEITHER, evaluate(self.long, [entry_minute] + minute_bars(self.long))["state"])
        mid = hypothesis("long", entry_time=ENTRY_TIME + 30_000)          # entry mid-minute: that minute is excluded
        containing = dict(entry_minute, open_time=ENTRY_TIME, close_time=ENTRY_TIME + MIN - 1)
        self.assertEqual(tp.OBSERVED_NEITHER, evaluate(mid, [containing] + minute_bars(mid))["state"])

    def test_bars_unknown_at_the_knowledge_time_or_past_the_horizon_are_ignored(self) -> None:
        bars = minute_bars(self.long, {6: (self.long["target_price"] + 0.01, self.long["entry"]["price"])})
        known_before_hit = self.long["first_bar_open_ms"] + 6 * MIN + 30_000       # bar 6 has not closed yet
        early = evaluate(self.long, bars, known=known_before_hit)
        self.assertEqual(("PENDING", "awaiting_bars", None), (early["status"], early["pending_reason"], early["state"]))
        self.assertEqual(6, early["bars_contiguous"])
        beyond = minute_bars(self.long, count=None)
        extra = dict(beyond[-1], open_time=beyond[-1]["open_time"] + MIN, close_time=beyond[-1]["close_time"] + MIN,
                     high=self.long["target_price"] + 1.0)
        self.assertEqual(tp.OBSERVED_NEITHER, evaluate(self.long, beyond + [extra])["state"])   # past 4h: not part of the path

    def test_unclosed_bars_are_treated_as_missing(self) -> None:
        bars = minute_bars(self.long, {2: (self.long["target_price"] + 0.01, self.long["entry"]["price"])})
        bars[2]["closed"] = False
        result = evaluate(self.long, bars)
        self.assertEqual("PENDING", result["status"])
        self.assertEqual(2, result["bars_contiguous"])

    def test_neither_at_horizon_reports_mark_and_checkpoints(self) -> None:
        price = self.long["entry"]["price"]
        bars = minute_bars(self.long)
        bars[-1].update(close=price + 0.5 * ATR, high=price + 0.5 * ATR)
        result = evaluate(self.long, bars)
        self.assertEqual(("HORIZON_COMPLETE", tp.OBSERVED_NEITHER), (result["status"], result["state"]))
        self.assertEqual(239, result["bars_contiguous"])               # first bar is the minute after the entry
        self.assertAlmostEqual(0.5, result["mark_r_gross_at_last_full_bar"], places=6)
        self.assertIsNone(result["realized_r_gross"])
        self.assertEqual({"5m", "15m", "1h", "4h"}, set(result["checkpoints"]))
        self.assertTrue(all(cp["state"] == tp.OPEN for cp in result["checkpoints"].values()))
        self.assertAlmostEqual(0.5, result["checkpoints"]["4h"]["mark_r"], places=6)
        self.assertAlmostEqual(0.0, result["checkpoints"]["5m"]["mark_r"], places=6)

    def test_checkpoints_before_and_after_resolution(self) -> None:
        bars = minute_bars(self.long, {69: (self.long["target_price"] + 0.001, self.long["entry"]["price"])})
        result = evaluate(self.long, bars)
        cps = result["checkpoints"]
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, result["state"])
        for label in ("5m", "15m", "1h"):
            self.assertEqual(tp.OPEN, cps[label]["state"], label)     # a 2R hit at ~70 min is not a win at 1h
            self.assertIsNotNone(cps[label]["mark_r"])
            self.assertIsNone(cps[label]["realized_r"])
        self.assertEqual((tp.OBSERVED_TARGET_FIRST, 2.0, None), (cps["4h"]["state"], cps["4h"]["realized_r"],
                                                        cps["4h"]["mark_r"]))
        early = evaluate(self.long, minute_bars(self.long, {1: (self.long["target_price"] + 0.001, self.long["entry"]["price"])}))
        self.assertTrue(all(cp["state"] == tp.OBSERVED_TARGET_FIRST for cp in early["checkpoints"].values()))

    def test_gap_before_a_touch_blocks_resolution_but_gap_after_it_does_not(self) -> None:
        hit = {10: (self.long["target_price"] + 0.001, self.long["entry"]["price"])}
        bars = minute_bars(self.long, hit)
        gapped = [b for b in bars if b["open_time"] != self.long["first_bar_open_ms"] + 4 * MIN]
        blocked = evaluate(self.long, gapped)
        self.assertEqual(("PENDING", "bars_gap", 4), (blocked["status"], blocked["pending_reason"],
                                                     blocked["bars_contiguous"]))
        self.assertIsNone(blocked["state"])                               # the later touch is not credited
        after = [b for b in bars if b["open_time"] != self.long["first_bar_open_ms"] + 20 * MIN]
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, evaluate(self.long, after)["state"])

    def test_invalid_or_conflicting_bars_poison_the_path(self) -> None:
        bars = minute_bars(self.long)
        bars[3]["high"] = bars[3]["low"] - 1
        self.assertEqual("bars_invalid", evaluate(self.long, bars)["pending_reason"])
        bars = minute_bars(self.long)
        bars.append(dict(bars[5], high=bars[5]["high"] + 0.0005))
        self.assertEqual("bars_conflicting", evaluate(self.long, bars)["pending_reason"])
        bars = minute_bars(self.long)
        bars.append(dict(bars[5]))                                        # identical duplicate is harmless
        self.assertEqual(tp.OBSERVED_NEITHER, evaluate(self.long, bars)["state"])

    def test_terminal_outcome_pending_expiry_and_late_recovery(self) -> None:
        end = self.long["horizon_end_ms"]
        pending = evaluate(self.long, minute_bars(self.long, count=30), known=end + 1)
        self.assertEqual("PENDING", pending["status"])
        soon = tp.terminal_outcome(self.long, pending, known_at_ms=end + 1, now_ms=end + 60 * MIN, cfg=CFG)
        self.assertIsNone(soon)
        late_now = end + CFG["path"]["expire_after_ms"] + 1
        expired = tp.terminal_outcome(self.long, pending, known_at_ms=late_now, now_ms=late_now, cfg=CFG)
        self.assertEqual((tp.EXPIRED, "bars_gap"), (expired["state"], expired["reason"]))
        self.assertIsNone(expired["realized_r_gross"])
        # complete data found after the outage still finalises (deterministic history, frozen earlier)
        hit = minute_bars(self.long, {40: (self.long["target_price"] + 0.001, self.long["entry"]["price"])})
        recovered = evaluate(self.long, hit, known=late_now)
        outcome = tp.terminal_outcome(self.long, recovered, known_at_ms=late_now, now_ms=late_now, cfg=CFG)
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, outcome["state"])
        self.assertEqual(late_now, outcome["known_at_ms"])
        self.assertLess(outcome["observed_hit_offset_ms"]["max"], 60 * MIN)

    def test_outcome_record_is_gross_zero_authority_and_versioned(self) -> None:
        result = evaluate(self.long, minute_bars(self.long, {1: (self.long["target_price"] + 0.001, self.long["entry"]["price"])}))
        outcome = tp.terminal_outcome(self.long, result, known_at_ms=1, now_ms=1, cfg=CFG)
        self.assertEqual("CPCExplosionTargetOutcomeV2", outcome["schema_version"])
        self.assertEqual(self.long["hypothesis_id"], outcome["outcome_id"])
        self.assertIs(True, outcome["gross_only"])
        self.assertIs(False, outcome["costs_proven"])
        self.assertEqual("NONE", outcome["execution_authority"])
        self.assertEqual(CFG["geometry"]["version"], outcome["geometry_version"])
        json.dumps(outcome, allow_nan=False)


def _hyp_row(hid, cohort="ELIGIBLE", direction="long", risk="FRESH", decision=DECISION, symbol="AAAUSDT"):
    return {"hypothesis_id": hid, "episode_id": f"e-{hid}", "cohort": cohort, "direction": direction,
            "symbol": symbol, "state": "FROZEN", "opening_observation": {
                "decision_time": decision, "late_entry_risk": risk, "total_score": 0.8},
            "entry": {"price": 1.0, "time_ms": decision + 1000, "side_basis": "ask", "bbo": {"spread_bps": 2.0}},
            "stop_price": 0.998, "target_price": 1.004, "risk": {"r_distance": 0.002},
            "horizon_end_ms": decision + 4 * 3_600_000, "unavailable_reasons": []}


def _out_row(hid, state):
    return {"hypothesis_id": hid, "outcome_id": hid, "state": state}


class SummaryTests(unittest.TestCase):
    def build(self):
        hyps = [_hyp_row(f"h{i}", direction="long" if i < 6 else "short",
                         risk=("FRESH", "EXTENDED", "MATURE", "FRESH", "FRESH", "MATURE", "EXTENDED", "FRESH")[i % 8])
                for i in range(9)]
        hyps.append(_hyp_row("inel1", cohort="INELIGIBLE"))
        states = [tp.OBSERVED_TARGET_FIRST, tp.OBSERVED_TARGET_FIRST, tp.OBSERVED_TARGET_FIRST, tp.OBSERVED_STOP_FIRST, tp.AMBIGUOUS, tp.OBSERVED_NEITHER,
                  tp.UNAVAILABLE, tp.EXPIRED]
        outs = [_out_row(f"h{i}", s) for i, s in enumerate(states)] + [_out_row("inel1", tp.OBSERVED_STOP_FIRST)]
        events = [{"role": "ATTACHED", "cohort": "ELIGIBLE"}] * 4 + [{"role": "OPENED", "cohort": "ELIGIBLE"},
                                                                      {"role": "ATTACHED", "cohort": "INELIGIBLE"}]
        return hyps, outs, events

    def test_counts_keep_ambiguous_open_and_unavailable_separate(self) -> None:
        hyps, outs, events = self.build()
        summary = tp.summarize(hyps, outs, events)
        total = summary["ELIGIBLE"]["total"]
        self.assertEqual(9, total["hypotheses"])
        self.assertEqual((3, 1, 1, 1), (total[tp.OBSERVED_TARGET_FIRST], total[tp.OBSERVED_STOP_FIRST], total[tp.AMBIGUOUS],
                                        total[tp.OBSERVED_NEITHER]))
        self.assertEqual((1, 1, 2, 1), (total[tp.UNAVAILABLE], total[tp.EXPIRED], total["unavailable"], total[tp.OPEN]))
        self.assertEqual(6, total["path_observed"])
        self.assertEqual(4, total["observed_decided_n"])
        self.assertAlmostEqual(0.75, total["observed_target_first_rate"])   # 3 / (3 + 1): ambiguous/neither excluded
        self.assertAlmostEqual(3 / 6, total["observed_target_first_share_of_path_observed"])
        lo, hi = total["observed_target_first_wilson95"]
        self.assertTrue(0 < lo < 0.75 < hi < 1)
        self.assertEqual(4, summary["ELIGIBLE"]["attached_triggers"])
        self.assertEqual(9, summary["ELIGIBLE"]["episodes"])

    def test_ineligible_cohort_is_never_mixed_into_eligible(self) -> None:
        hyps, outs, events = self.build()
        summary = tp.summarize(hyps, outs, events)
        inel = summary["INELIGIBLE"]["total"]
        self.assertEqual((1, 1, 0), (inel["hypotheses"], inel[tp.OBSERVED_STOP_FIRST], inel[tp.OBSERVED_TARGET_FIRST]))
        self.assertEqual(0.0, inel["observed_target_first_rate"])
        self.assertEqual(9, summary["ELIGIBLE"]["total"]["hypotheses"])
        self.assertEqual(1, summary["INELIGIBLE"]["attached_triggers"])

    def test_direction_and_late_entry_breakdowns_sum_to_total(self) -> None:
        hyps, outs, events = self.build()
        body = tp.summarize(hyps, outs, events)["ELIGIBLE"]
        self.assertEqual(9, sum(b["hypotheses"] for b in body["by_direction"].values()))
        self.assertEqual((6, 3), (body["by_direction"]["long"]["hypotheses"], body["by_direction"]["short"]["hypotheses"]))
        self.assertEqual(9, sum(b["hypotheses"] for b in body["by_late_entry_risk"].values()))
        self.assertEqual({"FRESH", "EXTENDED", "MATURE", "UNKNOWN"}, set(body["by_late_entry_risk"]))
        unknown = tp.summarize([_hyp_row("x", risk=None)], [], [])["ELIGIBLE"]["by_late_entry_risk"]
        self.assertEqual(1, unknown["UNKNOWN"]["hypotheses"])

    def test_empty_summary_has_no_invented_rates(self) -> None:
        total = tp.summarize([], [], [])["ELIGIBLE"]["total"]
        self.assertIsNone(total["observed_target_first_rate"])
        self.assertIsNone(total["observed_target_first_wilson95"])
        self.assertIsNone(total["observed_target_first_share_of_path_observed"])

    def test_recent_rows_are_bounded_ordered_and_flag_overdue(self) -> None:
        hyps = [_hyp_row(f"h{i}", decision=DECISION + i * 300_000, symbol=f"S{i:02d}USDT") for i in range(60)]
        rows = tp.recent_rows(hyps, [_out_row("h59", tp.OBSERVED_TARGET_FIRST)], [], limit=40,
                              now_ms=DECISION + 60 * 300_000, cfg=CFG)
        self.assertEqual(40, len(rows))
        self.assertEqual("S59USDT", rows[0]["symbol"])
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, rows[0]["status"])
        self.assertEqual(tp.OPEN, rows[1]["status"])
        overdue = tp.recent_rows(hyps[:1], [], [], limit=5, now_ms=hyps[0]["horizon_end_ms"] + 31 * MIN, cfg=CFG)
        self.assertEqual("OPEN_OVERDUE", overdue[0]["status"])
        self.assertEqual({"entry_price", "stop_price", "target_price"} - set(rows[0]), set())


class EpistemicContractTests(unittest.TestCase):
    """Outcomes are conditional on the observed full closed 1m bars; blind prefix/suffix are never claimed."""

    def setUp(self) -> None:
        self.mid = hypothesis("long", entry_time=ENTRY_TIME + 30_000)          # entry mid-minute: 30 s blind prefix

    def test_state_names_say_they_are_conditional_and_no_bare_first_hit_label_survives(self) -> None:
        self.assertEqual(("OBSERVED_TARGET_FIRST_AFTER_PREFIX", "OBSERVED_STOP_FIRST_AFTER_PREFIX",
                          "OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR"),
                         (tp.OBSERVED_TARGET_FIRST, tp.OBSERVED_STOP_FIRST, tp.OBSERVED_NEITHER))
        for old in ("TARGET_FIRST", "STOP_FIRST", "NEITHER", "MATURED_STATES"):
            self.assertFalse(hasattr(tp, old), old)
        for state in tp.OBSERVED_STATES:
            self.assertTrue(state.startswith("OBSERVED_") or state == tp.AMBIGUOUS, state)
        bare = {"TARGET_FIRST", "STOP_FIRST", "NEITHER_AT_HORIZON"}
        self.assertFalse(bare & set(tp.TERMINAL_STATES))
        self.assertFalse(bare & set(tp.summarize([], [], [])["ELIGIBLE"]["total"]))
        self.assertEqual("CPCExplosionTargetOutcomeV2", tp.OUTCOME_SCHEMA)

    def test_hypothesis_records_the_observed_window_and_both_blind_parts(self) -> None:
        window = self.mid["path_coverage"]["observed_window"]
        self.assertEqual("CLOSED_PUBLIC_1M_FULL_BARS", window["basis"])
        self.assertEqual(30_000, window["blind_prefix_ms"])
        self.assertEqual(self.mid["unobserved_prefix_ms"], window["blind_prefix_ms"])
        self.assertGreater(window["blind_suffix_ms"], 0)
        self.assertEqual(self.mid["first_bar_open_ms"], window["start_ms"])
        self.assertEqual(window["start_ms"] + window["bars"] * MIN - 1, window["end_ms"])
        self.assertLessEqual(window["end_ms"], self.mid["horizon_end_ms"])
        self.assertEqual(self.mid["horizon_end_ms"] - window["end_ms"], window["blind_suffix_ms"])
        # prefix + observed full bars + suffix tile the whole entry..horizon interval exactly
        self.assertEqual(self.mid["horizon_ms"] + 1,
                         window["blind_prefix_ms"] + window["bars"] * MIN + window["blind_suffix_ms"])
        self.assertEqual(("CONDITIONAL_ON_OBSERVED_FULL_1M_BARS",) * 2,
                         (self.mid["path_coverage"]["claim"], self.mid["quality"]["path_claim"]))
        self.assertIn("not observed", self.mid["path_coverage"]["note"])

    def test_a_touch_inside_the_blind_prefix_is_not_claimed(self) -> None:
        hit = (self.mid["target_price"] + 0.05, self.mid["stop_price"] - 0.05)
        containing = {"open_time": ENTRY_TIME, "close_time": ENTRY_TIME + MIN - 1, "open": 1.0,
                      "high": hit[0], "low": 1.0, "close": 1.0, "closed": True}
        result = evaluate(self.mid, [containing] + minute_bars(self.mid))
        self.assertEqual(tp.OBSERVED_NEITHER, result["state"])
        self.assertIsNone(result["first_observed_hit_level"])
        outcome = tp.terminal_outcome(self.mid, result, known_at_ms=self.mid["horizon_end_ms"] + MIN,
                                      now_ms=self.mid["horizon_end_ms"] + MIN, cfg=CFG)
        self.assertEqual("OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR", outcome["state"])
        coverage = outcome["path_coverage"]
        self.assertEqual((30_000, False, False), (coverage["blind_prefix_ms"], coverage["prefix_touch_observable"],
                                                  coverage["suffix_touch_observable"]))
        self.assertGreater(coverage["blind_suffix_ms"], 0)
        self.assertEqual("CONDITIONAL_ON_OBSERVED_FULL_1M_BARS", outcome["outcome_semantics"])

    def test_a_touch_inside_the_blind_suffix_is_not_claimed(self) -> None:
        window = self.mid["path_coverage"]["observed_window"]
        partial = {"open_time": window["end_ms"] + 1, "close_time": window["end_ms"] + MIN, "open": 1.0,
                   "high": self.mid["target_price"] + 0.05, "low": self.mid["stop_price"] - 0.05,
                   "close": 1.0, "closed": True}          # opens before the horizon, closes after it
        result = evaluate(self.mid, minute_bars(self.mid) + [partial])
        self.assertEqual(("HORIZON_COMPLETE", tp.OBSERVED_NEITHER), (result["status"], result["state"]))
        self.assertEqual(window["bars"], result["bars_contiguous"])
        self.assertLessEqual(result["contiguous_through_ms"], self.mid["horizon_end_ms"])

    def test_outcome_and_read_rows_use_the_new_field_names_only(self) -> None:
        result = evaluate(self.mid, minute_bars(self.mid))
        outcome = tp.terminal_outcome(self.mid, result, known_at_ms=self.mid["horizon_end_ms"] + MIN,
                                      now_ms=self.mid["horizon_end_ms"] + MIN, cfg=CFG)
        for old in ("first_hit_level", "first_hit_bar_open_ms", "first_hit_bar_close_ms", "time_to_hit_ms",
                    "mark_r_gross_at_horizon"):
            self.assertNotIn(old, outcome)
        self.assertIn("mark_r_gross_at_last_full_bar", outcome)
        rows = tp.recent_rows([self.mid], [outcome], [], limit=5, now_ms=self.mid["horizon_end_ms"] + MIN, cfg=CFG)
        self.assertEqual((30_000, self.mid["path_coverage"]["observed_window"]["blind_suffix_ms"]),
                         (rows[0]["blind_prefix_ms"], rows[0]["blind_suffix_ms"]))
        self.assertEqual(tp.OBSERVED_NEITHER, rows[0]["status"])


class KnowledgeTimeAndPendingHelperTests(unittest.TestCase):
    def test_trigger_knowledge_time_is_the_supplied_ready_time_not_the_earlier_input_cutoff(self) -> None:
        ready = KNOWN + 20_000                                            # observations finished 20 s after the input cutoff
        obs = make_obs()
        early = quote(requested=KNOWN + 5_000)                            # after the input cutoff, before publication
        rejected = tp.build_hypothesis(observation=obs, cohort="ELIGIBLE", episode="e", entry_bbo=early,
                                       frozen_at_ms=ready + 1_000, cfg=CFG, known_at_ms=ready)
        self.assertEqual("UNAVAILABLE", rejected["state"])
        self.assertIn("bbo_precedes_trigger_knowledge", rejected["unavailable_reasons"])
        self.assertEqual("PERMANENT", tp.entry_failure_kind(rejected))
        accepted = tp.build_hypothesis(observation=obs, cohort="ELIGIBLE", episode="e",
                                       entry_bbo=quote(requested=ready), frozen_at_ms=ready + 1_000, cfg=CFG,
                                       known_at_ms=ready)
        self.assertEqual("FROZEN", accepted["state"])
        self.assertEqual((ready, KNOWN, 20_000), (accepted["trigger_known_at_ms"],
                                                   accepted["opening_observation"]["knowledge_cutoff_ms"],
                                                   accepted["knowledge_latency_ms"]))
        legacy = tp.build_hypothesis(observation=obs, cohort="ELIGIBLE", episode="e", entry_bbo=early,
                                     frozen_at_ms=KNOWN + 9_000, cfg=CFG)     # no override: old input-cutoff behaviour
        self.assertEqual("FROZEN", legacy["state"])

    def test_failure_kinds_only_missing_or_stale_bbo_is_transient(self) -> None:
        obs = make_obs()
        build = lambda bbo, **kw: tp.build_hypothesis(observation=kw.pop("observation", obs), cohort="ELIGIBLE",
                                                      episode="e", entry_bbo=bbo, frozen_at_ms=KNOWN + 2_000, cfg=CFG)
        self.assertEqual("TRANSIENT", tp.entry_failure_kind(build({"state": "MISSING", "reason": "entry_book_transport:URLError"})))
        self.assertEqual("TRANSIENT", tp.entry_failure_kind(build(quote(exchange_time=KNOWN - 10 * 60_000))))   # stale quote
        self.assertEqual("PERMANENT", tp.entry_failure_kind(build(quote(bid=1.2, ask=1.1))))
        self.assertEqual("PERMANENT", tp.entry_failure_kind(build(quote(requested=KNOWN - 1))))
        self.assertEqual("PERMANENT", tp.entry_failure_kind(build(quote(), observation=make_obs(atr=None))))
        self.assertEqual("PERMANENT", tp.entry_failure_kind(build({"state": "MISSING"}, observation=make_obs(direction="flat"))))
        self.assertIsNone(tp.entry_failure_kind(build(quote())))

    def test_reconstructed_opened_event_equals_the_original_and_pending_records_carry_the_snapshot(self) -> None:
        obs = make_obs()
        decision = {"observation": obs, "cohort": "ELIGIBLE", "role": "OPEN", "episode_id": "ep-x",
                    "event_id": tp.event_id(obs["symbol"], obs["direction"], "ELIGIBLE", obs["decision_time"])}
        original = tp.episode_event(decision)
        hyp = tp.build_hypothesis(observation=obs, cohort="ELIGIBLE", episode="ep-x", entry_bbo=quote(),
                                  frozen_at_ms=KNOWN + 2_000, cfg=CFG)
        self.assertEqual(original, tp.opened_event_from_record(hyp))
        snapshot = tp.observation_snapshot(obs, KNOWN + 10_000)
        failed = tp.build_hypothesis(observation=snapshot, cohort="ELIGIBLE", episode="ep-x",
                                     entry_bbo={"state": "MISSING", "reason": "x"}, frozen_at_ms=KNOWN + 2_000,
                                     cfg=CFG, known_at_ms=KNOWN + 10_000)
        record = tp.pending_record(failed, snapshot=snapshot, attempt=1, decision_time=DECISION,
                                   attempted_at_ms=KNOWN + 11_000, known_at_ms=KNOWN + 10_000, cfg=CFG)
        self.assertEqual(original, tp.opened_event_from_record(record))
        self.assertEqual(hyp["hypothesis_id"], record["hypothesis_id"])
        self.assertEqual((CFG["entry"]["pending_max_attempts"], KNOWN + 10_000 + CFG["entry"]["pending_grace_ms"]),
                         (record["max_attempts"], record["grace_deadline_ms"]))
        self.assertEqual("NONE", record["execution_authority"])
        self.assertEqual(tp.pending_id(record["hypothesis_id"], DECISION), record["pending_id"])
        self.assertNotEqual(record["pending_id"], tp.pending_id(record["hypothesis_id"], DECISION + 300_000))
        self.assertIsNone(tp.opened_event_from_record({"episode_id": "e"}))

    def test_pending_config_is_validated(self) -> None:
        for change in ({"pending_max_attempts": 0}, {"pending_max_attempts": 13}, {"pending_max_attempts": "3"},
                       {"pending_grace_ms": -1}, {"pending_grace_ms": 7 * 3_600_000}):
            raw = copy.deepcopy(RAW)
            raw["entry"].update(change)
            with self.assertRaises(ValueError, msg=str(change)):
                tp.load_config(raw)
        raw = copy.deepcopy(RAW)
        del raw["entry"]["pending_grace_ms"]
        with self.assertRaises(ValueError):
            tp.load_config(raw)


if __name__ == "__main__":
    unittest.main()
