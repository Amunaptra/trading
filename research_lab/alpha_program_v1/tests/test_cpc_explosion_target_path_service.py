from __future__ import annotations

import ast
import copy
import hashlib
import json
import re
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from research_lab.alpha_program_v1 import cpc_explosion_target_path as tp
from research_lab.alpha_program_v1 import cpc_explosion_target_path_service as target_service
from research_lab.alpha_program_v1 import cpc_explosion_telemetry_input as live
from research_lab.alpha_program_v1 import cpc_explosion_telemetry_service as service
from research_lab.alpha_program_v1.tests.test_cpc_explosion_telemetry import (
    BOUNDARY, DECISION, FIVE, flat_bars, _bar,
)
from research_lab.alpha_program_v1.tests.test_cpc_explosion_target_path import KNOWN, make_obs
from research_lab.alpha_program_v1.tests.test_cpc_explosion_telemetry_e2e import Exchange
from research_lab.alpha_program_v1.tests.test_cpc_explosion_telemetry_service import (
    CONFIG_PATH, FakeSources, ServiceBase, _lines, _shift,
)

TARGET_CONFIG_PATH = Path(__file__).parents[2] / "config" / "cpc_explosion_target_path_v1.json"
TCFG = tp.load_config(TARGET_CONFIG_PATH)
RAW_TARGET = json.loads(TARGET_CONFIG_PATH.read_text(encoding="utf-8"))
PACKAGE = Path(__file__).parents[1]
NEW_MODULES = ("cpc_explosion_target_path.py", "cpc_explosion_target_path_service.py",
               "run_cpc_explosion_target_tracker_once.py")
MIN = 60_000
HOUR = 3_600_000
NOW = BOUNDARY + 25_000


def _at(step: int) -> int:
    return NOW + step * FIVE


def short_bars() -> list[dict]:
    bars, previous = flat_bars(), 1.0
    for offset, close in zip((-3, -2, -1), (0.996, 0.992, 0.988)):
        index = 48 + offset
        bars[index] = _bar(index, o=previous, h=previous + 0.0005, l=close, c=close, q=600_000.0, tb=0.25)
        previous = close
    return bars


class TargetSources(FakeSources):
    """FakeSources plus the two additive target-path source methods (no network)."""

    def __init__(self, symbols=("EXPLUSDT", "CALMUSDT", "BADUSDT"), *, explode=("EXPLUSDT",)):
        super().__init__(symbols, explode=explode)
        self.entry_calls = 0
        self.entry_error: str | None = None
        self.entry_lag_ms = 500                  # BBO request starts this long after the cycle knowledge time
        self.quotes: dict[str, tuple[float, float]] = {}
        self.path_calls: list[list[tuple]] = []
        self.path_error: str | None = None
        self.path_report: dict = {}
        self.spec: dict[str, dict[int, tuple[float, float]]] = {}
        self.levels: dict[str, tuple[float, float]] = {}
        self.pre_entry_hit = False
        self.short_from: int | None = None

    def bars(self, symbols, *, cfg, decision_time, now_ms):
        report = super().bars(symbols, cfg=cfg, decision_time=decision_time, now_ms=now_ms)
        if self.short_from is not None and decision_time >= self.short_from:
            for symbol in self.explode:
                report["results"][symbol]["bars"] = _shift(short_bars(), decision_time - DECISION)
        return report

    def entry_book(self, cfg, now_ms):
        self.entry_calls += 1
        base = {"quotes": {}, "requested_at_ms": None, "received_at_ms": None, "source": "test-book"}
        if self.entry_error:
            return {**base, "error": self.entry_error}
        requested = now_ms + self.entry_lag_ms
        received = requested + 400
        quotes = {s: {"bid": self.quotes.get(s, (1.0123, 1.0125))[0], "ask": self.quotes.get(s, (1.0123, 1.0125))[1],
                      "exchange_time_ms": received - 300} for s in self.symbols}
        return {**base, "error": None, "quotes": quotes, "requested_at_ms": requested, "received_at_ms": received}

    def target_bars(self, items, *, cfg, now_ms):
        self.path_calls.append(list(items))
        results = {}
        for key, symbol, start, end, limit in items:
            if self.path_error:
                results[key] = {"bars": None, "error": self.path_error}
                continue
            price, r = self.levels.get(symbol, (1.0125, 0.002))
            spec = self.spec.get(symbol, {})
            extra = 3 if self.pre_entry_hit else 0
            bars = []
            for i in range(limit + extra):
                open_time = start - extra * MIN + i * MIN
                index = (open_time - start) // MIN
                high, low = spec.get(index, (price + 0.1 * r, price - 0.1 * r))
                if index < 0:
                    high, low = price + 9 * r, price - 9 * r          # a hit before the entry: must never count
                bars.append({"open_time": open_time, "close_time": open_time + MIN - 1, "open": price,
                             "high": high, "low": low, "close": price,
                             "closed": open_time + MIN - 1 <= now_ms - 5_000, "received_at_ms": now_ms})
            results[key] = {"bars": bars, "error": None}
        return {"results": results, "requests": len(items), "deadline_hit": False, "rate_limited": False,
                **self.path_report}


class TargetBase(ServiceBase):
    target_config: Path = TARGET_CONFIG_PATH

    def setUp(self) -> None:
        super().setUp()
        self.sources = TargetSources()

    def run_cycle(self, now_ms=NOW, sources=None, **kw) -> bool:
        kw.setdefault("target_config_path", self.target_config)
        return super().run_cycle(now_ms=now_ms, sources=sources, **kw)

    def custom_config(self, **sections) -> Path:
        raw = copy.deepcopy(RAW_TARGET)
        for section, changes in sections.items():
            raw[section].update(changes)
        path = self.root / f"target_config_{len(list(self.root.glob('target_config_*')))}.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        return path

    def ledger(self, kind: str) -> list[dict]:
        rows: list[dict] = []
        for path in sorted((self.root / target_service.TARGET_HISTORY_ROOT / kind).glob("date=*.jsonl")):
            rows.extend(_lines(path))
        return rows

    def hyps(self) -> list[dict]:
        return self.ledger("hypotheses")

    def latest(self) -> dict:
        return self.read(target_service.TARGET_LATEST)

    def prime(self, sources=None) -> None:
        sources = sources or self.sources
        for hyp in self.hyps():
            if hyp["state"] == "FROZEN":
                sources.levels[hyp["symbol"]] = (hyp["entry"]["price"], hyp["risk"]["r_distance"])

    def hyp(self, symbol: str, direction: str | None = None) -> dict:
        return next(h for h in self.hyps() if h["symbol"] == symbol and (direction is None or h["direction"] == direction))

    def snapshot(self) -> dict[str, bytes]:
        return {p.relative_to(self.root).as_posix(): p.read_bytes()
                for p in (self.root / target_service.TARGET_HISTORY_ROOT).rglob("*.jsonl")}


class InertnessTests(TargetBase):
    def test_without_a_target_config_file_the_phase_is_a_no_op(self) -> None:
        self.assertTrue(self.run_cycle(target_config_path=self.root / "does_not_exist.json"))
        self.assertEqual(0, self.sources.entry_calls)
        self.assertFalse((self.root / target_service.TARGET_HISTORY_ROOT).exists())
        self.assertFalse((self.root / target_service.TARGET_LATEST).exists())
        self.assertEqual("HEALTHY", self.read(service.DEFAULT_STATUS)["health_state"])


    def test_disabled_config_writes_only_a_disabled_marker(self) -> None:
        path = self.custom_config()
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["enabled"] = False
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.assertTrue(self.run_cycle(target_config_path=path))
        self.assertEqual("DISABLED", self.latest()["job"]["state"])
        self.assertEqual(0, self.sources.entry_calls)
        self.assertFalse((self.root / target_service.TARGET_HISTORY_ROOT).exists())

    def test_observation_lane_output_is_byte_identical_with_and_without_the_target_phase(self) -> None:
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        for step in range(3):
            self.assertTrue(self.run_cycle(now_ms=_at(step)))
        for step in range(3):
            self.assertTrue(service.run_once(Path(other.name), enabled=True, now_ms=_at(step),
                                             clock=lambda s=step: _at(s), sources=TargetSources(),
                                             config_path=CONFIG_PATH, target_config_path=Path(other.name) / "none.json"))
        mine, theirs = self.root / service.HISTORY_ROOT, Path(other.name) / service.HISTORY_ROOT
        names = sorted(p.relative_to(mine).as_posix() for p in mine.rglob("*.jsonl"))
        self.assertTrue(names)
        for name in names:
            self.assertEqual((mine / name).read_bytes(), (theirs / name).read_bytes(), name)
        self.assertEqual((self.root / service.DEFAULT_LATEST).read_bytes(),
                         (Path(other.name) / service.DEFAULT_LATEST).read_bytes())

    def test_target_phase_exception_degrades_the_main_lane_but_never_breaks_it(self) -> None:
        broken = self.root / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        self.assertTrue(self.run_cycle(target_config_path=broken))
        status = self.read(service.DEFAULT_STATUS)
        self.assertEqual("DEGRADED", status["health_state"])
        self.assertTrue(any(e.startswith("target_path:") for e in status["errors"]))
        self.assertEqual(1, status["triggered"])
        self.assertEqual(["EXPLUSDT"], [r["symbol"] for r in _lines(self.obs_files()[0])])


class TrackingOnlyTests(TargetBase):
    def test_without_a_baseline_tracking_only_is_an_inert_no_op(self) -> None:
        result = target_service.run_tracking_only(
            self.root, self.sources, clock=lambda: _at(1), config_path=self.target_config)
        self.assertEqual("NO_BASELINE", result["state"])
        self.assertEqual(0, self.sources.entry_calls)
        self.assertFalse((self.root / target_service.TARGET_HISTORY_ROOT).exists())

    def test_tracking_only_resolves_existing_hypothesis_without_new_episode_or_entry(self) -> None:
        self.assertTrue(self.run_cycle())
        before_hypotheses = self.hyps()
        before_episodes = self.ledger("episodes")
        entry_calls = self.sources.entry_calls
        self.prime()
        hyp = self.hyp("EXPLUSDT")
        self.sources.spec = {
            "EXPLUSDT": {1: (hyp["target_price"] + 0.001, hyp["entry"]["price"])}
        }
        result = target_service.run_tracking_only(
            self.root, self.sources, clock=lambda: _at(1), config_path=self.target_config)
        self.assertEqual("HEALTHY", result["state"])
        self.assertEqual(entry_calls, self.sources.entry_calls)
        self.assertEqual(before_hypotheses, self.hyps())
        self.assertEqual(before_episodes, self.ledger("episodes"))
        self.assertEqual(1, result["tracking"]["terminal_written"])
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, self.ledger("outcomes")[-1]["state"])


class EpisodeCycleTests(TargetBase):
    def test_first_trigger_freezes_one_immutable_hypothesis_with_post_knowledge_bbo(self) -> None:
        self.assertTrue(self.run_cycle())
        hyps = self.hyps()
        self.assertEqual(1, len(hyps))
        hyp = hyps[0]
        obs = _lines(self.obs_files()[0])[0]
        self.assertEqual(("EXPLUSDT", "long", "ELIGIBLE", "FROZEN"),
                         (hyp["symbol"], hyp["direction"], hyp["cohort"], hyp["state"]))
        self.assertEqual(obs["observation_id"], hyp["opening_observation"]["observation_id"])
        self.assertEqual(obs["knowledge_cutoff_ms"], hyp["trigger_known_at_ms"])
        self.assertGreaterEqual(hyp["entry"]["bbo"]["requested_at_ms"], obs["knowledge_cutoff_ms"])
        self.assertEqual(1.0125, hyp["entry"]["price"])                                # Long -> ask
        atr = obs["extension"]["atr_prior"]
        self.assertAlmostEqual(atr, hyp["risk"]["r_distance"])
        self.assertAlmostEqual(1.0125 - atr, hyp["stop_price"])
        self.assertAlmostEqual(1.0125 + 2 * atr, hyp["target_price"])
        self.assertEqual(TCFG["config_sha256"], hyp["config_sha256"])
        self.assertEqual(obs["config_sha256"], hyp["observation_config_sha256"])
        self.assertEqual(1, self.sources.entry_calls)
        events = self.ledger("episodes")
        self.assertEqual([("OPENED", "EXPLUSDT", "ELIGIBLE")], [(e["role"], e["symbol"], e["cohort"]) for e in events])
        latest = self.latest()
        self.assertEqual("CPCExplosionTargetPathLatestV2", latest["schema_version"])
        self.assertEqual("HEALTHY", latest["job"]["state"])
        self.assertEqual(1, latest["cohorts"]["ELIGIBLE"]["total"]["hypotheses"])
        self.assertEqual(1, latest["cohorts"]["ELIGIBLE"]["total"]["OPEN"])
        self.assertEqual(0, latest["cohorts"]["INELIGIBLE"]["total"]["hypotheses"])
        self.assertEqual([], self.ledger("outcomes"))

    def test_repeating_triggers_attach_and_a_new_episode_opens_only_after_the_quiet_window(self) -> None:
        for step in range(12):                                     # 0 .. 55 minutes
            self.assertTrue(self.run_cycle(now_ms=_at(step)))
        self.assertEqual(1, len(self.hyps()))
        self.assertEqual(1, self.sources.entry_calls)              # attaches never fetch a new entry BBO
        events = self.ledger("episodes")
        self.assertEqual(["OPENED"] + ["ATTACHED"] * 11, [e["role"] for e in events])
        self.assertEqual(1, len({e["episode_id"] for e in events}))
        self.assertEqual(11, self.latest()["cohorts"]["ELIGIBLE"]["attached_triggers"])
        self.assertEqual(12, self.latest()["recent"][0]["triggers_in_episode"])
        self.assertTrue(self.run_cycle(now_ms=_at(12)))            # 60 min after the FIRST trigger: window slides
        self.assertEqual(1, len(self.hyps()))
        self.assertTrue(self.run_cycle(now_ms=_at(24)))            # 60 minutes of quiet after the latest trigger
        self.assertEqual(2, len(self.hyps()))
        self.assertEqual(2, self.sources.entry_calls)
        self.assertEqual(2, self.latest()["cohorts"]["ELIGIBLE"]["episodes"])

    def test_opposite_direction_on_the_same_symbol_is_a_separate_hypothesis(self) -> None:
        self.assertTrue(self.run_cycle())
        self.sources.short_from = DECISION + FIVE
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        directions = sorted((h["direction"], h["cohort"]) for h in self.hyps())
        self.assertEqual([("long", "ELIGIBLE"), ("short", "ELIGIBLE")], directions)
        short = self.hyp("EXPLUSDT", "short")
        self.assertEqual(1.0123, short["entry"]["price"])                              # Short -> bid
        self.assertGreater(short["stop_price"], short["entry"]["price"])
        self.assertLess(short["target_price"], short["entry"]["price"])
        body = self.latest()["cohorts"]["ELIGIBLE"]
        self.assertEqual((1, 1), (body["by_direction"]["long"]["hypotheses"], body["by_direction"]["short"]["hypotheses"]))

    def test_ineligible_triggers_are_measured_separately_from_eligible(self) -> None:
        self.sources.public_error = True                           # -> TRIGGERED_INELIGIBLE (not_exchangeable:UNKNOWN)
        self.assertTrue(self.run_cycle())
        self.assertEqual(["INELIGIBLE"], [h["cohort"] for h in self.hyps()])
        self.assertEqual("TRIGGERED_INELIGIBLE", self.hyps()[0]["opening_observation"]["trigger_status"])
        self.sources.public_error = False
        self.assertTrue(self.run_cycle(now_ms=_at(1)))              # now TRIGGERED: its own eligible episode
        self.assertEqual(["ELIGIBLE", "INELIGIBLE"], sorted(h["cohort"] for h in self.hyps()))
        self.assertTrue(self.run_cycle(now_ms=_at(2)))
        cohorts = self.latest()["cohorts"]
        self.assertEqual((1, 1), (cohorts["ELIGIBLE"]["total"]["hypotheses"], cohorts["INELIGIBLE"]["total"]["hypotheses"]))
        self.assertEqual((1, 0), (cohorts["ELIGIBLE"]["attached_triggers"], cohorts["INELIGIBLE"]["attached_triggers"]))
        self.assertEqual(2, len({e["episode_id"] for e in self.ledger("episodes")}))

    def test_ineligible_tracking_can_be_switched_off_by_config(self) -> None:
        path = self.custom_config(episode={"track_ineligible": False})
        self.sources.public_error = True
        self.assertTrue(self.run_cycle(target_config_path=path))
        self.assertEqual([], self.hyps())
        self.assertEqual(0, self.sources.entry_calls)

    def test_per_cycle_cap_defers_without_recording_and_backfills_later(self) -> None:
        path = self.custom_config(caps={"max_new_per_cycle": 1, "max_new_ineligible_per_cycle": 1})
        self.sources = TargetSources(("AAAUSDT", "BBBUSDT", "CCCUSDT"), explode=("AAAUSDT", "BBBUSDT", "CCCUSDT"))
        self.assertTrue(self.run_cycle(target_config_path=path))
        self.assertEqual(1, len(self.hyps()))
        job = self.latest()["job"]
        self.assertEqual(2, job["episodes"]["deferred_by_cap"])
        self.assertEqual("DEGRADED", job["state"])
        self.assertIn("episodes_deferred_by_cap", job["degraded_reasons"])
        self.assertEqual(1, len(self.ledger("episodes")))                 # deferred symbols leave no event
        self.assertTrue(self.run_cycle(target_config_path=path, now_ms=_at(1)))
        self.assertEqual(2, len(self.hyps()))                             # one more opens; the rest still wait
        self.assertEqual(1, self.latest()["job"]["episodes"]["deferred_by_cap"])


class PathOutcomeCycleTests(TargetBase):
    def setUp(self) -> None:
        super().setUp()
        self.sources = TargetSources(("AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT"),
                                     explode=("AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT"))

    def freeze(self):
        self.assertTrue(self.run_cycle())
        self.prime()

    def hit_target(self, symbol, index=2):
        h = self.hyp(symbol)
        return {index: (h["target_price"] + 0.0005, h["entry"]["price"])}

    def test_target_first_stop_first_ambiguous_and_open_are_kept_apart(self) -> None:
        self.freeze()
        a, b, c = self.hyp("AAAUSDT"), self.hyp("BBBUSDT"), self.hyp("CCCUSDT")
        self.sources.spec = {
            "AAAUSDT": {2: (a["target_price"] + 0.0005, a["entry"]["price"])},
            "BBBUSDT": {1: (b["entry"]["price"], b["stop_price"] - 0.0005),
                        3: (b["target_price"] + 0.01, b["entry"]["price"])},       # a later 2R touch is not a win
            "CCCUSDT": {2: (c["target_price"] + 0.001, c["stop_price"] - 0.001)},
        }
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        outcomes = {o["symbol"]: o for o in self.ledger("outcomes")}
        self.assertEqual({"AAAUSDT": tp.OBSERVED_TARGET_FIRST, "BBBUSDT": tp.OBSERVED_STOP_FIRST, "CCCUSDT": tp.AMBIGUOUS},
                         {s: o["state"] for s, o in outcomes.items()})
        self.assertEqual((2.0, -1.0, None), tuple(outcomes[s]["realized_r_gross"] for s in ("AAAUSDT", "BBBUSDT", "CCCUSDT")))
        self.assertLess(outcomes["AAAUSDT"]["observed_hit_offset_ms"]["max"], 10 * MIN)
        total = self.latest()["cohorts"]["ELIGIBLE"]["total"]
        self.assertEqual((1, 1, 1, 1), (total[tp.OBSERVED_TARGET_FIRST], total[tp.OBSERVED_STOP_FIRST], total[tp.AMBIGUOUS], total["OPEN"]))
        self.assertEqual(3, total["path_observed"])
        self.assertAlmostEqual(0.5, total["observed_target_first_rate"])
        rows = {r["symbol"]: r for r in self.latest()["recent"]}
        self.assertEqual("TARGET", rows["AAAUSDT"]["first_observed_hit_level"])
        self.assertEqual(tp.OPEN, rows["DDDUSDT"]["status"])

    def test_outcome_is_written_once_and_open_hypotheses_keep_being_polled(self) -> None:
        self.freeze()
        self.sources.spec = {"AAAUSDT": self.hit_target("AAAUSDT")}
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        polled_first = {item[1] for item in self.sources.path_calls[-1]}
        self.assertEqual({"AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT"}, polled_first)
        self.assertTrue(self.run_cycle(now_ms=_at(2)))
        self.assertEqual({"BBBUSDT", "CCCUSDT", "DDDUSDT"}, {item[1] for item in self.sources.path_calls[-1]})
        self.assertEqual(1, len(self.ledger("outcomes")))                    # resolved hypotheses are never re-polled

    def test_neither_at_horizon_reports_mark_and_checkpoints(self) -> None:
        self.freeze()
        horizon_cycle = _at(0) + 4 * HOUR + 2 * FIVE
        self.assertTrue(self.run_cycle(now_ms=horizon_cycle))
        outcomes = self.ledger("outcomes")
        self.assertEqual({tp.OBSERVED_NEITHER}, {o["state"] for o in outcomes if o["symbol"] == "AAAUSDT"})
        one = next(o for o in outcomes if o["symbol"] == "AAAUSDT")
        self.assertIsNotNone(one["mark_r_gross_at_last_full_bar"])
        self.assertEqual({"5m", "15m", "1h", "4h"}, set(one["checkpoints"]))
        self.assertIsNone(one["realized_r_gross"])
        call = self.sources.path_calls[-1][0]
        self.assertLessEqual(call[4], 240)                                    # one bounded request per hypothesis

    def test_entry_bbo_before_trigger_knowledge_freezes_nothing(self) -> None:
        self.sources.entry_lag_ms = -1
        self.assertTrue(self.run_cycle())
        hyps = self.hyps()
        self.assertEqual({"UNAVAILABLE"}, {h["state"] for h in hyps})
        self.assertIn("bbo_precedes_trigger_knowledge", hyps[0]["unavailable_reasons"])
        self.assertIsNone(hyps[0]["entry"]["price"])
        self.assertEqual({tp.UNAVAILABLE}, {o["state"] for o in self.ledger("outcomes")})
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        self.assertEqual([], self.sources.path_calls)                         # nothing to track: no bars requested
        total = self.latest()["cohorts"]["ELIGIBLE"]["total"]
        self.assertEqual((4, 4, 0, 0), (total["hypotheses"], total["unavailable"], total["path_observed"], total["OPEN"]))

    def test_bars_at_or_before_the_entry_are_never_counted_even_if_the_source_returns_them(self) -> None:
        self.freeze()
        self.sources.pre_entry_hit = True
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        self.assertEqual([], self.ledger("outcomes"))
        self.assertEqual(4, self.latest()["cohorts"]["ELIGIBLE"]["total"]["OPEN"])

    def test_requests_are_bounded_and_shaped_per_hypothesis(self) -> None:
        self.freeze()
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        items = self.sources.path_calls[-1]
        fetch = TCFG["fetch"]
        self.assertLessEqual(len(items), fetch["max_requests_per_cycle"])
        for key, symbol, start, end, limit in items:
            hyp = self.hyp(symbol)
            self.assertEqual(hyp["hypothesis_id"], key)
            self.assertEqual(hyp["first_bar_open_ms"], start)
            self.assertEqual(hyp["horizon_end_ms"], end)
            self.assertTrue(1 <= limit <= 240)
            self.assertGreater(start, hyp["entry"]["time_ms"])                # strictly after the entry
        self.assertEqual(1, self.sources.entry_calls)

    def test_backlog_beyond_the_request_cap_is_reported_and_rotated(self) -> None:
        path = self.custom_config(fetch={"max_requests_per_cycle": 2, "planned_open_hypotheses": 2})
        self.assertTrue(self.run_cycle(target_config_path=path))
        self.prime()
        seen: set[str] = set()
        for step in range(1, 8):
            self.assertTrue(self.run_cycle(target_config_path=path, now_ms=_at(step)))
            self.assertLessEqual(len(self.sources.path_calls[-1]), 2)
            seen |= {item[1] for item in self.sources.path_calls[-1]}
        tracking = self.latest()["job"]["tracking"]
        self.assertEqual((4, 2, 2), (tracking["due"], tracking["polled"], tracking["backlog"]))
        self.assertIn("tracking_backlog", self.latest()["job"]["degraded_reasons"])
        self.assertEqual({"AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT"}, seen)      # nobody is starved

    def test_poll_stagger_config_reduces_requests_without_losing_hypotheses(self) -> None:
        path = self.custom_config(path={"poll_every_cycles": 3})
        self.assertTrue(self.run_cycle(target_config_path=path))
        self.prime()
        counts = []
        for step in range(1, 7):
            self.assertTrue(self.run_cycle(target_config_path=path, now_ms=_at(step)))
            counts.append(len(self.sources.path_calls[-1]) if self.sources.path_calls else 0)
        self.assertLess(sum(len(c) for c in self.sources.path_calls), 4 * 6)


class RestartAndOutageTests(TargetBase):
    def test_restart_with_lost_status_and_rerun_does_not_duplicate_anything(self) -> None:
        self.assertTrue(self.run_cycle())
        self.prime()
        h = self.hyp("EXPLUSDT")
        self.sources.spec = {"EXPLUSDT": {2: (h["target_price"] + 0.001, h["entry"]["price"])}}
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        before, entry_calls = self.snapshot(), self.sources.entry_calls
        for rel in (service.DEFAULT_STATUS, target_service.TARGET_LATEST):
            (self.root / rel).unlink()
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        self.assertEqual(before, self.snapshot())
        self.assertEqual(entry_calls, self.sources.entry_calls)                   # no second BBO for a known episode
        self.assertTrue((self.root / target_service.TARGET_LATEST).exists())
        self.assertEqual(1, len(self.ledger("outcomes")))

    def test_crash_between_hypothesis_and_event_rederives_without_a_second_hypothesis(self) -> None:
        self.assertTrue(self.run_cycle())
        for path in (self.root / target_service.TARGET_HISTORY_ROOT / "episodes").glob("*.jsonl"):
            path.unlink()                                                          # event lost, hypothesis kept
        (self.root / service.DEFAULT_STATUS).unlink()
        calls = self.sources.entry_calls
        self.assertTrue(self.run_cycle())
        self.assertEqual(1, len(self.hyps()))
        self.assertEqual(calls, self.sources.entry_calls)
        self.assertEqual(["OPENED"], [e["role"] for e in self.ledger("episodes")])

    def test_unavailable_hypothesis_without_an_outcome_is_repaired_next_cycle(self) -> None:
        self.sources.entry_lag_ms = -1
        self.assertTrue(self.run_cycle())
        for path in (self.root / target_service.TARGET_HISTORY_ROOT / "outcomes").glob("*.jsonl"):
            path.unlink()                                                         # crash before the outcome append
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        self.assertEqual([tp.UNAVAILABLE], [o["state"] for o in self.ledger("outcomes")])
        self.assertEqual(1, self.latest()["cohorts"]["ELIGIBLE"]["total"]["unavailable"])

    def test_torn_ledger_tail_is_isolated(self) -> None:
        self.assertTrue(self.run_cycle())
        hyp_file = next((self.root / target_service.TARGET_HISTORY_ROOT / "hypotheses").glob("*.jsonl"))
        with hyp_file.open("ab") as handle:
            handle.write(b'{"schema_version":"CPCExplosionTargetHypothesisV2","hypothesis_id":"torn')
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        rows = service.read_records(hyp_file)
        self.assertEqual(1, len(rows))                                                # the fragment is skipped
        self.assertEqual("HEALTHY", self.latest()["job"]["state"])

    def test_transient_entry_bbo_outage_keeps_the_episode_pending_and_recovers_on_the_next_boundary(self) -> None:
        self.sources.entry_error = "entry_book_transport:URLError"
        self.assertTrue(self.run_cycle())
        self.assertEqual([], self.hyps())                                             # nothing spent, nothing invented
        self.assertEqual([], self.ledger("outcomes"))
        pending = self.ledger("pending_entries")
        self.assertEqual([(1, "PENDING_ENTRY")], [(p["attempt"], p["state"]) for p in pending])
        self.assertIn("bbo_unavailable:entry_book_transport:URLError", pending[0]["reasons"])
        self.assertEqual(["OPENED"], [e["role"] for e in self.ledger("episodes")])   # the episode exists once
        job = self.latest()["job"]
        self.assertEqual("DEGRADED", job["state"])
        self.assertTrue(any(r.startswith("entry_bbo:") for r in job["degraded_reasons"]))
        self.assertEqual(1, job["entry_pending"]["new_pending"])
        self.assertEqual(1, self.latest()["cohorts"]["ELIGIBLE"]["pending_entry"])
        self.assertEqual(0, self.latest()["cohorts"]["ELIGIBLE"]["total"]["hypotheses"])
        self.assertEqual(1, len(_lines(self.obs_files()[0])))                         # observation lane untouched
        first = self.snapshot()
        self.sources.entry_error = None
        self.sources.quotes["EXPLUSDT"] = (1.0200, 1.0204)                            # the recovered book
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        after = self.snapshot()
        for name, blob in first.items():
            self.assertTrue(after[name].startswith(blob), name)                       # append-only
        hyps = self.hyps()
        self.assertEqual(1, len(hyps))
        hyp = hyps[0]
        events = self.ledger("episodes")
        self.assertEqual(["OPENED", "ATTACHED"], [e["role"] for e in events])
        self.assertEqual(1, len({e["episode_id"] for e in events}))
        self.assertEqual(tp.hypothesis_id(events[0]["episode_id"]), hyp["hypothesis_id"])   # same identity
        self.assertEqual(pending[0]["hypothesis_id"], hyp["hypothesis_id"])
        self.assertEqual("FROZEN", hyp["state"])
        self.assertEqual(1.0204, hyp["entry"]["price"])                               # causal entry from the recovered BBO
        self.assertEqual(2, hyp["entry"]["attempt"])
        self.assertEqual("DELAYED_RETRY", hyp["quality"]["entry_delay"])
        self.assertGreaterEqual(hyp["entry"]["bbo"]["requested_at_ms"], hyp["trigger_known_at_ms"])
        self.assertGreater(hyp["entry"]["delay_from_knowledge_ms"], FIVE - 60_000)
        self.assertEqual(2, self.sources.entry_calls)
        self.assertEqual("HEALTHY", self.latest()["job"]["state"])
        self.assertEqual(0, self.latest()["cohorts"]["ELIGIBLE"]["pending_entry"])
        self.assertEqual(1, self.latest()["cohorts"]["ELIGIBLE"]["total"]["OPEN"])
        self.assertEqual([], self.ledger("outcomes"))
        self.assertTrue(self.run_cycle(now_ms=_at(2)))                                # frozen: no further BBO
        self.assertEqual(2, self.sources.entry_calls)
        self.assertEqual(1, len(self.hyps()))

    def test_pending_entry_is_terminal_after_the_configured_attempts_and_only_then(self) -> None:
        self.sources.entry_error = "entry_book_http_503"
        for step in range(2):
            self.assertTrue(self.run_cycle(now_ms=_at(step)))
            self.assertEqual([], self.hyps())                                         # attempts 1 and 2 of 3: still open
            self.assertEqual([], self.ledger("outcomes"))
        self.assertTrue(self.run_cycle(now_ms=_at(2)))                                # attempt 3 of 3: exhausted
        hyp = self.hyps()[0]
        self.assertEqual("UNAVAILABLE", hyp["state"])
        self.assertIn("entry_retry_exhausted:attempts:attempts=3", hyp["unavailable_reasons"])
        self.assertIsNone(hyp["entry"]["price"])
        self.assertEqual([tp.UNAVAILABLE], [o["state"] for o in self.ledger("outcomes")])
        self.assertEqual(3, self.sources.entry_calls)
        self.assertEqual(2, len(self.ledger("pending_entries")))                      # attempts 1-2; attempt 3 is the verdict
        self.assertTrue(self.run_cycle(now_ms=_at(3)))                                # the spent episode keeps attaching
        self.assertEqual(3, self.sources.entry_calls)
        self.assertEqual(1, len(self.hyps()))
        self.assertEqual(1, self.latest()["cohorts"]["ELIGIBLE"]["total"]["unavailable"])
        self.assertEqual(0, self.latest()["cohorts"]["ELIGIBLE"]["pending_entry"])

    def test_pending_entry_grace_expiry_is_terminal_without_another_request(self) -> None:
        path = self.custom_config(entry={"pending_max_attempts": 12, "pending_grace_ms": 60_000})
        self.sources.entry_error = "entry_book_transport:URLError"
        self.assertTrue(self.run_cycle(target_config_path=path))
        self.assertEqual([], self.hyps())
        self.sources.entry_error = None
        self.assertTrue(self.run_cycle(target_config_path=path, now_ms=_at(1)))       # 5 min later: grace (1 min) is over
        hyp = self.hyps()[0]
        self.assertEqual("UNAVAILABLE", hyp["state"])
        self.assertTrue(any(r.startswith("entry_retry_exhausted:grace") for r in hyp["unavailable_reasons"]))
        self.assertEqual(1, self.sources.entry_calls)                                 # no request past the grace
        self.assertEqual([tp.UNAVAILABLE], [o["state"] for o in self.ledger("outcomes")])

    def test_single_attempt_config_keeps_the_immediate_terminal_behaviour(self) -> None:
        path = self.custom_config(entry={"pending_max_attempts": 1})
        self.sources.entry_error = "entry_book_transport:URLError"
        self.assertTrue(self.run_cycle(target_config_path=path))
        self.assertEqual(["UNAVAILABLE"], [h["state"] for h in self.hyps()])
        self.assertEqual([], self.ledger("pending_entries"))

    def test_a_boundary_rerun_never_spends_a_second_attempt(self) -> None:
        self.sources.entry_error = "entry_book_transport:URLError"
        self.assertTrue(self.run_cycle())
        (self.root / service.DEFAULT_STATUS).unlink()
        self.assertTrue(self.run_cycle())
        self.assertEqual(1, self.sources.entry_calls)
        self.assertEqual(1, len(self.ledger("pending_entries")))

    def test_permanent_invalid_input_is_terminal_immediately(self) -> None:
        self.sources.entry_lag_ms = -1                                                 # BBO precedes trigger knowledge
        self.assertTrue(self.run_cycle())
        self.assertEqual(["UNAVAILABLE"], [h["state"] for h in self.hyps()])
        self.assertEqual([], self.ledger("pending_entries"))
        self.assertEqual([tp.UNAVAILABLE], [o["state"] for o in self.ledger("outcomes")])

    def test_crash_after_a_pending_record_but_before_its_event_is_repaired_on_the_next_boundary(self) -> None:
        self.sources.entry_error = "entry_book_transport:URLError"
        self.assertTrue(self.run_cycle())
        for path in (self.root / target_service.TARGET_HISTORY_ROOT / "episodes").glob("*.jsonl"):
            path.unlink()
        self.sources.entry_error = None
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        self.assertEqual(1, len(self.hyps()))
        self.assertEqual(["OPENED", "ATTACHED"], [e["role"] for e in self.ledger("episodes")])
        self.assertEqual(2, self.sources.entry_calls)
        self.assertEqual("FROZEN", self.hyps()[0]["state"])

    def test_crash_between_hypothesis_and_event_is_repaired_at_the_NEXT_boundary_without_a_second_episode(self) -> None:
        self.assertTrue(self.run_cycle())
        original = self.ledger("episodes")
        self.assertEqual(["OPENED"], [e["role"] for e in original])
        for path in (self.root / target_service.TARGET_HISTORY_ROOT / "episodes").glob("*.jsonl"):
            path.unlink()                                                          # hypothesis kept, OPENED event lost
        (self.root / service.DEFAULT_STATUS).unlink()
        self.assertTrue(self.run_cycle(now_ms=_at(1)))                             # NEXT 5m boundary, still triggering
        self.assertEqual(1, len(self.hyps()))                                      # no second hypothesis
        self.assertEqual(1, self.sources.entry_calls)                              # no second BBO
        events = self.ledger("episodes")
        self.assertEqual(["OPENED", "ATTACHED"], [e["role"] for e in events])
        self.assertEqual(1, len({e["episode_id"] for e in events}))
        self.assertEqual(original[0], events[0])                                   # deterministic reconstruction
        self.assertEqual(self.hyps()[0]["episode_id"], events[0]["episode_id"])
        self.assertEqual(1, self.latest()["job"]["repair"]["opened_events_restored"])
        self.assertEqual(1, self.latest()["cohorts"]["ELIGIBLE"]["episodes"])
        self.assertEqual(1, self.latest()["cohorts"]["ELIGIBLE"]["attached_triggers"])
        self.assertTrue(self.run_cycle(now_ms=_at(2)))
        self.assertEqual(0, self.latest()["job"]["repair"]["opened_events_restored"])   # repair is idempotent

    def test_path_outage_degrades_explicitly_then_self_recovers_and_finalises(self) -> None:
        self.assertTrue(self.run_cycle())
        self.prime()
        hyp_file = next((self.root / target_service.TARGET_HISTORY_ROOT / "hypotheses").glob("*.jsonl"))
        hyp_bytes = hyp_file.read_bytes()
        self.sources.path_error = "transport:URLError"
        for step in (1, 2):
            self.assertTrue(self.run_cycle(now_ms=_at(step)))
            job = self.latest()["job"]
            self.assertEqual("DEGRADED", job["state"])
            self.assertEqual({"transport:URLError": 1}, job["tracking"]["fetch_errors"])
            self.assertIn("tracking_fetch_errors", job["degraded_reasons"])
            self.assertEqual([], self.ledger("outcomes"))
        self.assertEqual("HEALTHY", self.read(service.DEFAULT_STATUS)["health_state"])   # main lane has its own health
        self.assertEqual(hyp_bytes, hyp_file.read_bytes())                              # nothing rewritten offline
        h = self.hyp("EXPLUSDT")
        self.sources.spec = {"EXPLUSDT": {1: (h["target_price"] + 0.001, h["entry"]["price"])}}
        self.sources.path_error = None
        self.assertTrue(self.run_cycle(now_ms=_at(3)))
        self.assertEqual("HEALTHY", self.latest()["job"]["state"])
        outcome = self.ledger("outcomes")[0]
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, outcome["state"])
        self.assertEqual(_at(3), outcome["known_at_ms"])                             # honest knowledge time

    def test_rate_limit_and_deadline_are_degraded_and_write_no_guesses(self) -> None:
        self.assertTrue(self.run_cycle())
        self.prime()
        self.sources.path_report = {"rate_limited": True}
        self.sources.path_error = "rate_limited"
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        job = self.latest()["job"]
        self.assertIn("tracking_rate_limited", job["degraded_reasons"])
        self.assertEqual([], self.ledger("outcomes"))
        self.sources.path_report = {"deadline_hit": True}
        self.sources.path_error = "budget_exhausted"
        self.assertTrue(self.run_cycle(now_ms=_at(2)))
        self.assertIn("tracking_deadline_hit", self.latest()["job"]["degraded_reasons"])
        self.assertEqual([], self.ledger("outcomes"))

    def test_long_outage_expires_explicitly_but_late_complete_data_still_finalises(self) -> None:
        self.assertTrue(self.run_cycle())
        self.prime()
        late = _at(0) + 4 * HOUR + TCFG["path"]["expire_after_ms"] + 2 * FIVE
        self.sources.path_error = "transport:URLError"
        self.assertTrue(self.run_cycle(now_ms=late))
        expired = self.ledger("outcomes")[0]
        self.assertEqual(tp.EXPIRED, expired["state"])
        self.assertEqual("fetch_error:transport:URLError", expired["reason"])
        self.assertIsNone(expired["realized_r_gross"])
        total = self.latest()["cohorts"]["ELIGIBLE"]["total"]
        self.assertEqual((1, 1), (total[tp.EXPIRED], total["unavailable"]))
        self.assertEqual(0, total["path_observed"])                                          # never counted as matured

        fresh_root = tempfile.TemporaryDirectory()
        self.addCleanup(fresh_root.cleanup)
        root, sources = Path(fresh_root.name), TargetSources()
        run = lambda now: service.run_once(root, enabled=True, now_ms=now, clock=lambda: now, sources=sources,
                                           config_path=CONFIG_PATH, target_config_path=TARGET_CONFIG_PATH)
        self.assertTrue(run(NOW))
        hyp = next(h for path in (root / target_service.TARGET_HISTORY_ROOT / "hypotheses").glob("*.jsonl")
                   for h in _lines(path))
        sources.levels["EXPLUSDT"] = (hyp["entry"]["price"], hyp["risk"]["r_distance"])
        sources.spec = {"EXPLUSDT": {30: (hyp["target_price"] + 0.001, hyp["entry"]["price"])}}
        self.assertTrue(run(late))
        recovered = [o for path in (root / target_service.TARGET_HISTORY_ROOT / "outcomes").glob("*.jsonl")
                     for o in _lines(path)]
        self.assertEqual([tp.OBSERVED_TARGET_FIRST], [o["state"] for o in recovered])


class KnowledgeClockTests(TargetBase):
    """The trigger is known when the observations are published, not when their inputs were cut off."""

    STEP = 700

    def run_with_ticking_clock(self, sources) -> None:
        ticks = {"n": 0}

        def clock() -> int:
            ticks["n"] += 1
            return NOW + ticks["n"] * self.STEP           # every clock() call is 0.7 s later than the previous one

        self.assertTrue(service.run_once(self.root, enabled=True, now_ms=NOW, clock=clock, sources=sources,
                                         config_path=CONFIG_PATH, target_config_path=TARGET_CONFIG_PATH))

    def test_hypothesis_knowledge_time_follows_observation_publication_and_entry_bbo_follows_it(self) -> None:
        self.run_with_ticking_clock(self.sources)
        obs = _lines(self.obs_files()[0])[0]
        hyp = self.hyps()[0]
        self.assertEqual(NOW + self.STEP, obs["knowledge_cutoff_ms"])                # sealed input cutoff: unchanged meaning
        self.assertGreater(hyp["trigger_known_at_ms"], obs["knowledge_cutoff_ms"])   # published strictly later
        self.assertEqual(NOW + 2 * self.STEP, hyp["trigger_known_at_ms"])
        self.assertEqual(hyp["trigger_known_at_ms"] - obs["knowledge_cutoff_ms"], hyp["knowledge_latency_ms"])
        self.assertEqual(obs["knowledge_cutoff_ms"], hyp["opening_observation"]["knowledge_cutoff_ms"])
        self.assertEqual("FROZEN", hyp["state"])
        self.assertGreaterEqual(hyp["entry"]["bbo"]["requested_at_ms"], hyp["trigger_known_at_ms"])
        self.assertGreaterEqual(hyp["frozen_at_ms"], hyp["entry"]["bbo"]["requested_at_ms"])
        latest = self.latest()
        self.assertEqual((obs["knowledge_cutoff_ms"], hyp["trigger_known_at_ms"]),
                         (latest["knowledge_cutoff_ms"], latest["knowledge_ready_ms"]))

    def test_a_bbo_requested_after_the_input_cutoff_but_before_publication_is_rejected(self) -> None:
        early = NOW + self.STEP + 300                       # after the input cutoff (NOW+700), before publication (NOW+1400)

        class EarlyBook(TargetSources):
            def entry_book(self, cfg, now_ms):
                self.entry_calls += 1
                quotes = {s: {"bid": 1.0123, "ask": 1.0125, "exchange_time_ms": early} for s in self.symbols}
                return {"error": None, "quotes": quotes, "requested_at_ms": early, "received_at_ms": early + 100,
                        "source": "test-book"}

        self.run_with_ticking_clock(EarlyBook())
        obs = _lines(self.obs_files()[0])[0]
        self.assertLess(obs["knowledge_cutoff_ms"], early)                           # premise: it WOULD pass the old check
        hyp = self.hyps()[0]
        self.assertEqual("UNAVAILABLE", hyp["state"])
        self.assertIn("bbo_precedes_trigger_knowledge", hyp["unavailable_reasons"])
        self.assertEqual([], self.ledger("pending_entries"))                         # permanent, not retried
        self.assertEqual([tp.UNAVAILABLE], [o["state"] for o in self.ledger("outcomes")])

    def test_entry_book_is_requested_at_or_after_publication_and_never_before_it(self) -> None:
        seen: list[int] = []

        class Recording(TargetSources):
            def entry_book(self, cfg, now_ms):
                seen.append(now_ms)
                return super().entry_book(cfg, now_ms)

        self.run_with_ticking_clock(Recording())
        hyp = self.hyps()[0]
        self.assertEqual(1, len(seen))
        self.assertGreaterEqual(seen[0], hyp["trigger_known_at_ms"])


class WatchdogBudgetTests(TargetBase):
    def call(self, sources, observations, *, cycle_age_seconds, now=NOW):
        return target_service.run_target_phase(
            self.root, sources, observations, decision_time=DECISION, as_of_ms=KNOWN, clock=lambda: now,
            config_path=TARGET_CONFIG_PATH, started_monotonic=time.monotonic() - cycle_age_seconds)

    def test_a_late_cycle_defers_freezing_without_any_request_or_record(self) -> None:
        job = self.call(self.sources, [make_obs(symbol="EXPLUSDT")], cycle_age_seconds=TCFG["fetch"]["phase_start_deadline_seconds"] + 5)
        self.assertEqual("DEGRADED", job["state"])
        self.assertIn("phase_deferred_cycle_late", job["degraded_reasons"])
        self.assertEqual((0, 0), (self.sources.entry_calls, len(self.sources.path_calls)))
        self.assertEqual([], self.hyps())
        self.assertEqual([], self.ledger("episodes"))
        early = self.call(self.sources, [make_obs(symbol="EXPLUSDT")], cycle_age_seconds=1.0)
        self.assertEqual("HEALTHY", early["state"])                      # the next boundary freezes normally
        self.assertEqual(1, len(self.hyps()))

    def test_a_late_cycle_defers_tracking_but_keeps_state(self) -> None:
        self.assertTrue(self.run_cycle())
        before = self.snapshot()
        job = self.call(self.sources, [], cycle_age_seconds=TCFG["fetch"]["phase_start_deadline_seconds"] + 5,
                        now=_at(1))
        self.assertIn("tracking_deferred_cycle_late", job["degraded_reasons"])
        self.assertEqual([], self.sources.path_calls)
        self.assertEqual(before, self.snapshot())

    def test_phase_timing_contract_leaves_room_before_the_watchdog(self) -> None:
        fetch, entry = TCFG["fetch"], TCFG["entry"]
        worst = fetch["phase_start_deadline_seconds"] + max(
            fetch["cycle_deadline_seconds"], entry["attempts"] * (entry["timeout_seconds"] + entry["retry_seconds"]))
        self.assertLessEqual(worst, fetch["watchdog_seconds"] - 15)
        self.assertEqual(270.0, fetch["watchdog_seconds"])               # the documented external `timeout 270s`


class ReadModelAndBoundaryTests(TargetBase):
    def test_read_model_is_bounded_labelled_and_zero_authority(self) -> None:
        symbols = tuple(f"S{i:03d}USDT" for i in range(60))
        self.sources = TargetSources(symbols, explode=symbols)
        self.assertTrue(self.run_cycle())
        latest = self.latest()
        self.assertLessEqual(len(latest["recent"]), TCFG["read_model"]["recent"])
        self.assertLess((self.root / target_service.TARGET_LATEST).stat().st_size, 256 * 1024)
        self.assertEqual(TCFG["caps"]["max_new_per_cycle"], len(self.hyps()))
        for key, want in (("runtime_authority", "NONE"), ("execution_authority", "NONE"),
                          ("eligible_for_execution", False), ("chase_permission", "NONE"),
                          ("economic_validation", "NONE"), ("research_only", True),
                          ("gross_only", True), ("costs_proven", False)):
            self.assertEqual(want, latest[key], key)
        self.assertIn("not the live CPC structural stop", latest["geometry"]["notes"])
        self.assertEqual({"ELIGIBLE", "INELIGIBLE"}, set(latest["cohorts"]))
        json.dumps(latest, allow_nan=False)

    def test_every_persisted_record_carries_zero_authority(self) -> None:
        self.sources = TargetSources(("AAAUSDT", "BBBUSDT"), explode=("AAAUSDT", "BBBUSDT"))
        self.assertTrue(self.run_cycle())
        self.prime()
        a = self.hyp("AAAUSDT")
        self.sources.spec = {"AAAUSDT": {1: (a["target_price"] + 0.001, a["entry"]["price"])}}
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        rows = self.ledger("hypotheses") + self.ledger("outcomes") + self.ledger("episodes")
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual("NONE", row["runtime_authority"], row["schema_version"])
            self.assertEqual("NONE", row["execution_authority"], row["schema_version"])
            if "eligible_for_execution" in row:
                self.assertIs(False, row["eligible_for_execution"])
            if row["schema_version"] != tp.EPISODE_EVENT_SCHEMA:
                self.assertIs(True, row["gross_only"])
                self.assertIs(False, row["costs_proven"])
                self.assertEqual("NONE", row["economic_validation"])

    def test_run_touches_no_cpc_v4_or_collector_file_and_writes_only_target_prefixes(self) -> None:
        seeded = {
            "research_lab/runtime/cpc_portfolio_candidate_pool.json": b'{"candidates":[]}',
            "research_lab/runtime/cpc_decision_snapshot.json": b'{"status":"NO_CANDIDATE"}',
            "research_lab/runtime/cpc_feature_snapshot.json": b'{"rows":[]}',
            "execution_layer_v4/runtime/exchange_info.json": b'{"symbols":[]}',
            "execution_layer_v4/runtime/cpc_execution_journal.jsonl": b"",
            "execution_layer_v4/config/settings.json": b"{}",
            "ws_collector/data/klines/EXPLUSDT/5m.jsonl": b"",
        }
        for rel, payload in seeded.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        before = {rel: hashlib.sha256((self.root / rel).read_bytes()).hexdigest() for rel in seeded}
        self.assertTrue(self.run_cycle())
        self.prime()
        self.assertTrue(self.run_cycle(now_ms=_at(1)))
        self.assertEqual(before, {rel: hashlib.sha256((self.root / rel).read_bytes()).hexdigest() for rel in seeded})
        created = {p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                   if p.is_file() and p.relative_to(self.root).as_posix() not in seeded}
        self.assertTrue(any(rel.startswith("data_lake/research/cpc_explosion_target_path_v1/") for rel in created))
        for rel in created:
            self.assertTrue(rel.startswith(("research_lab/runtime/cpc_explosion_telemetry_",
                                            "research_lab/runtime/cpc_explosion_target_path_",
                                            "data_lake/research/cpc_explosion_telemetry_v1/",
                                            "data_lake/research/cpc_explosion_target_path_v1/",
                                            "target_config_")), rel)


class SourceLevelBoundaryTests(unittest.TestCase):
    FORBIDDEN_IMPORT_FRAGMENTS = (
        "execution_layer_v4", "cpc_v4_gateway", "cpc_v4_adapter", "cpc_intent_producer", "cpc_queue",
        "cpc_execution_journal", "cpc_execution_contract", "cpc_trade_intent", "cpc_portfolio",
        "cpc_acceptance", "cpc_demo_decision", "cpc_demo_geometry", "cpc_snapshot_service",
        "cpc_source_adapter", "ws_collector", "shared_public_capture", "shared_public_store",
        "binance_client", "cpc_entry_quality", "cpc_candidate", "cpc_decision",
    )
    FORBIDDEN_LITERALS = (
        "ws_collector", "portfolio_candidate_pool", "cpc_trade_intent", "execution_journal", "reservation",
        "/fapi/v1/order", "/fapi/v1/leverage", "/fapi/v1/marginType", "X-MBX-APIKEY", "signature=",
        "apiKey", "api_secret", "listenKey", "algoOrder", "newOrder", "subprocess", "os.system",
    )

    def sources(self):
        for name in NEW_MODULES + ("cpc_explosion_telemetry_input.py", "cpc_explosion_telemetry_service.py"):
            yield name, (PACKAGE / name).read_text(encoding="utf-8")

    def test_no_imports_into_cpc_v4_execution_collector_or_exchange_paths(self) -> None:
        for name, text in self.sources():
            for node in ast.walk(ast.parse(text)):
                targets = []
                if isinstance(node, ast.Import):
                    targets = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    targets = [(node.module or "")] + [a.name for a in node.names]
                for target in targets:
                    for fragment in self.FORBIDDEN_IMPORT_FRAGMENTS:
                        self.assertNotIn(fragment, target, f"{name} imports {target}")

    def test_no_order_credential_or_mutating_http_literals(self) -> None:
        for name, text in self.sources():
            for literal in self.FORBIDDEN_LITERALS:
                self.assertNotIn(literal, text, f"{name} contains {literal}")
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("post", "put", "delete"):
                    self.fail(f"{name} performs a mutating HTTP call")
            self.assertNotIn('method="POST"', text)

    def test_nothing_outside_the_telemetry_lane_imports_the_target_modules(self) -> None:
        root = Path(__file__).resolve().parents[3]
        pattern = re.compile(r"^\s*(from|import)\s+[\w.]*cpc_explosion_target_path", re.M)
        allowed = {"cpc_explosion_target_path_service.py", "cpc_explosion_telemetry_service.py",
                   "run_cpc_explosion_target_tracker_once.py"}
        offenders = []
        for base in ("execution_layer_v4", "research_lab", "ws_collector", "signal_layer", "ui_layer", "maintenance"):
            for path in (root / base).rglob("*.py"):
                if "tests" in path.parts or path.name in allowed or path.name.startswith("cpc_explosion_target_path"):
                    continue
                if pattern.search(path.read_text(encoding="utf-8", errors="ignore")):
                    offenders.append(path.relative_to(root).as_posix())
        self.assertEqual([], offenders)

    def test_write_targets_are_only_the_target_prefixes(self) -> None:
        for name in ("DEFAULT_TARGET_CONFIG", "TARGET_LATEST", "TARGET_HISTORY_ROOT"):
            self.assertIn("cpc_explosion_target_path", str(getattr(target_service, name)), name)


# --------------------------------------------------------------------------- live adapters
class FakeHttp:
    def __init__(self, handler):
        self.handler, self.calls = handler, []

    def __call__(self, url: str, timeout: float):
        self.calls.append(url)
        return self.handler(url)


def adapter(http, **kw):
    return live.LiveSources(http_get=http, sleep=kw.pop("sleep", lambda _s: None), clock=kw.pop("clock", lambda: NOW),
                            monotonic=kw.pop("monotonic", lambda: 0.0), **kw)


def _minute_rows(start: int, count: int) -> list[list]:
    return [[start + i * MIN, "1.0", "1.001", "0.999", "1.0", "10", start + i * MIN + MIN - 1, "10", 5, "5", "5", "0"]
            for i in range(count)]


class LiveAdapterTests(unittest.TestCase):
    def test_entry_book_records_request_window_exchange_time_and_skips_bad_rows(self) -> None:
        ticks = iter([NOW, NOW + 250])
        payload = [{"symbol": "AAAUSDT", "bidPrice": "1.0", "askPrice": "1.1", "time": NOW - 40},
                   {"symbol": "BBBUSDT", "bidPrice": "1.2", "askPrice": "1.1"},           # crossed
                   {"symbol": "CCCUSDT", "bidPrice": "x", "askPrice": "1.1"},
                   {"symbol": "DDDUSDT", "bidPrice": "2.0", "askPrice": "2.1"}]          # no exchange time
        http = FakeHttp(lambda url: (200, payload))
        book = adapter(http, clock=lambda: next(ticks)).entry_book(TCFG, NOW)
        self.assertIsNone(book["error"])
        self.assertEqual((NOW, NOW + 250), (book["requested_at_ms"], book["received_at_ms"]))
        self.assertEqual({"AAAUSDT", "DDDUSDT"}, set(book["quotes"]))
        self.assertEqual(NOW - 40, book["quotes"]["AAAUSDT"]["exchange_time_ms"])
        self.assertIsNone(book["quotes"]["DDDUSDT"]["exchange_time_ms"])
        self.assertEqual(["https://fapi.binance.com/fapi/v1/ticker/bookTicker"], http.calls)

    def test_entry_book_retries_transport_once_then_reports_and_never_more(self) -> None:
        sleeps: list[float] = []
        calls = {"n": 0}

        def flaky(url):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.URLError("down")
            return 200, [{"symbol": "AAAUSDT", "bidPrice": "1", "askPrice": "1.1"}]
        book = adapter(FakeHttp(flaky), sleep=sleeps.append).entry_book(TCFG, NOW)
        self.assertIsNone(book["error"])
        self.assertEqual([TCFG["entry"]["retry_seconds"]], sleeps)
        dead = FakeHttp(lambda url: (_ for _ in ()).throw(urllib.error.URLError("down")))
        result = adapter(dead).entry_book(TCFG, NOW)
        self.assertEqual("entry_book_transport:URLError", result["error"])
        self.assertEqual(TCFG["entry"]["attempts"], len(dead.calls))
        self.assertEqual({}, result["quotes"])

    def test_entry_book_rate_limit_latches_and_is_never_retried(self) -> None:
        http = FakeHttp(lambda url: (429, None))
        sources = adapter(http)
        self.assertEqual("entry_book_http_429", sources.entry_book(TCFG, NOW)["error"])
        self.assertEqual(1, len(http.calls))
        self.assertTrue(sources.throttled)
        self.assertEqual("rate_limited", sources.entry_book(TCFG, NOW)["error"])
        self.assertEqual(1, len(http.calls))
        report = sources.target_bars([("k", "AAAUSDT", NOW, NOW + MIN, 1)], cfg=TCFG, now_ms=NOW)
        self.assertEqual("rate_limited", report["results"]["k"]["error"])
        self.assertEqual(1, len(http.calls))

    def test_entry_book_client_error_is_not_retried_but_server_error_is(self) -> None:
        client = FakeHttp(lambda url: (400, None))
        self.assertEqual("entry_book_http_400", adapter(client).entry_book(TCFG, NOW)["error"])
        self.assertEqual(1, len(client.calls))
        server = FakeHttp(lambda url: (503, None))
        self.assertEqual("entry_book_http_503", adapter(server).entry_book(TCFG, NOW)["error"])
        self.assertEqual(TCFG["entry"]["attempts"], len(server.calls))

    def test_target_bars_are_get_only_1m_bounded_and_settle_aware(self) -> None:
        start = BOUNDARY + MIN
        http = FakeHttp(lambda url: (200, _minute_rows(start, 4)))
        clock_now = start + 4 * MIN - 2_000                                         # last bar closed 2 s ago
        report = adapter(http, clock=lambda: clock_now).target_bars(
            [("h1", "AAAUSDT", start, start + 4 * MIN - 1, 4)], cfg=TCFG, now_ms=clock_now)
        query = parse_qs(urlparse(http.calls[0]).query)
        self.assertEqual(["1m"], query["interval"])
        self.assertEqual([str(start)], query["startTime"])
        self.assertEqual([str(start + 4 * MIN - 1)], query["endTime"])
        self.assertEqual(["4"], query["limit"])
        self.assertTrue(http.calls[0].startswith("https://fapi.binance.com/fapi/v1/klines?"))
        self.assertNotIn("signature", http.calls[0])
        bars = report["results"]["h1"]["bars"]
        self.assertEqual([True, True, True, False], [b["closed"] for b in bars])   # settle margin is 5 s
        self.assertEqual("binance-usdm-public-rest-1m:AAAUSDT", bars[0]["source_ref"])
        self.assertEqual(1, report["requests"])

    def test_target_bars_transport_outage_yields_explicit_errors_not_exceptions(self) -> None:
        http = FakeHttp(lambda url: (_ for _ in ()).throw(urllib.error.URLError("down")))
        items = [(f"h{i}", f"S{i:03d}USDT", NOW, NOW + MIN, 1) for i in range(40)]
        report = adapter(http).target_bars(items, cfg=TCFG, now_ms=NOW)
        self.assertEqual({"transport:URLError"}, {r["error"] for r in report["results"].values()})
        self.assertEqual(40, report["requests"])
        self.assertFalse(report["rate_limited"])

    def test_request_cap_and_capacity_for_the_planned_open_set(self) -> None:
        cap = TCFG["fetch"]["max_requests_per_cycle"]
        delays: list[float] = []
        http = FakeHttp(lambda url: (200, _minute_rows(BOUNDARY, 2)))
        sources = live.LiveSources(http_get=http, sleep=delays.append, clock=lambda: NOW, monotonic=lambda: 0.0)
        items = [(f"h{i}", f"S{i:03d}USDT", BOUNDARY, BOUNDARY + 2 * MIN - 1, 2) for i in range(cap + 30)]
        report = sources.target_bars(items, cfg=TCFG, now_ms=NOW)
        self.assertEqual(cap, report["requests"])
        self.assertEqual(cap, len(http.calls))
        self.assertTrue(report["deadline_hit"])
        exhausted = [r for r in report["results"].values() if r["error"] == "budget_exhausted"]
        self.assertEqual(30, len(exhausted))
        starts = [0.0] + delays[:cap - 1]

        def makespan(latency: float) -> float:
            import heapq
            free = [0.0] * TCFG["fetch"]["workers"]
            heapq.heapify(free)
            end = 0.0
            for slot in sorted(starts):
                begin = max(slot, heapq.heappop(free))
                heapq.heappush(free, begin + latency)
                end = max(end, begin + latency)
            return end
        deadline = TCFG["fetch"]["cycle_deadline_seconds"]
        self.assertLessEqual(makespan(1.0), 0.8 * deadline)
        self.assertLessEqual(makespan(TCFG["fetch"]["timeout_seconds"]), 0.8 * deadline)   # every request times out
        self.assertLessEqual(cap * tp.kline_request_weight(240) + TCFG["fetch"]["bbo_weight"],
                             TCFG["fetch"]["max_weight_per_cycle"])


# --------------------------------------------------------------------------- end to end (real adapters)
class TargetExchange(Exchange):
    """Public REST fake with a kill switch; serves 1m klines for the target lane."""

    def __init__(self):
        super().__init__()
        self.now = NOW
        self.down = False
        self.hit_after_minutes: int | None = None
        self.entry: tuple[float, float] | None = None      # (entry price, R) once frozen

    def __call__(self, url: str, timeout: float):
        if self.down:
            self.urls.append(url)
            raise urllib.error.URLError("network is unreachable")
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if parsed.path == "/fapi/v1/klines" and query["interval"] == ["1m"]:
            self.urls.append(url)
            start, limit = int(query["startTime"][0]), int(query["limit"][0])
            price, r = self.entry or (1.0125, 0.002)
            rows = []
            for i in range(limit):
                high, low = price + 0.1 * r, price - 0.1 * r
                if self.hit_after_minutes is not None and i == self.hit_after_minutes:
                    high = price + 2.05 * r
                open_time = start + i * MIN
                rows.append([open_time, str(price), str(high), str(low), str(price), "10", open_time + MIN - 1,
                             "10", 5, "5", "5", "0"])
            return 200, rows
        if parsed.path == "/fapi/v1/ticker/bookTicker":
            self.urls.append(url)
            return 200, [{"symbol": s, "bidPrice": "1.0123", "askPrice": "1.0125", "time": self.now - 200}
                         for s in self.tapes]
        return super().__call__(url, timeout)


class EndToEndOutageTests(unittest.TestCase):
    def test_internet_loss_then_recovery_through_the_real_adapters(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root, exchange = Path(tmp.name), TargetExchange()
        # PHA-style symbol: 30d liquidity failed, explosive 5m tape
        clock = {"t": NOW}

        def cycle(step: int) -> bool:
            now = _at(step)
            clock["t"] = exchange.now = now
            delta = now - NOW
            for symbol, bars in list(exchange.tapes.items()):
                exchange.tapes[symbol] = [dict(b, open_time=b["open_time"] + delta, close_time=b["close_time"] + delta)
                                          for b in exchange.base_tapes[symbol]]
            sources = live.LiveSources(http_get=exchange, sleep=lambda _s: None, clock=lambda: clock["t"],
                                       monotonic=lambda: 0.0)
            return service.run_once(root, enabled=True, now_ms=now, clock=lambda: clock["t"], sources=sources,
                                    config_path=CONFIG_PATH, target_config_path=TARGET_CONFIG_PATH)

        exchange.base_tapes = {s: [dict(b) for b in bars] for s, bars in exchange.tapes.items()}
        self.assertTrue(cycle(0))
        target_root = root / target_service.TARGET_HISTORY_ROOT
        hyps = [h for f in (target_root / "hypotheses").glob("*.jsonl") for h in _lines(f)]
        self.assertEqual(["PHAUSDT"], [h["symbol"] for h in hyps])
        hyp = hyps[0]
        self.assertEqual(("FROZEN", "long", 1.0125), (hyp["state"], hyp["direction"], hyp["entry"]["price"]))
        latest_path = root / target_service.TARGET_LATEST
        self.assertEqual("HEALTHY", json.loads(latest_path.read_text(encoding="utf-8"))["job"]["state"])
        before = (target_root / "hypotheses").glob("*.jsonl").__next__().read_bytes()

        exchange.entry = (hyp["entry"]["price"], hyp["risk"]["r_distance"])
        exchange.down = True                                       # the internet disappears
        self.assertTrue(cycle(1))
        status = json.loads((root / service.DEFAULT_STATUS).read_text(encoding="utf-8"))
        job = json.loads(latest_path.read_text(encoding="utf-8"))["job"]
        self.assertEqual(("DEGRADED", 0), (status["health_state"], status["evaluated"]))   # nothing measured offline
        self.assertEqual("DEGRADED", job["state"])
        self.assertEqual({"transport:URLError": 1}, job["tracking"]["fetch_errors"])
        self.assertTrue(job["entry_bbo"]["requested"] is False)
        self.assertEqual(before, (target_root / "hypotheses").glob("*.jsonl").__next__().read_bytes())
        self.assertFalse(list((target_root / "outcomes").glob("*.jsonl")))          # nothing guessed while offline

        exchange.down = False                                      # and comes back
        exchange.hit_after_minutes = 1
        self.assertTrue(cycle(2))
        recovered = json.loads((root / service.DEFAULT_STATUS).read_text(encoding="utf-8"))
        self.assertGreater(recovered["evaluated"], 0)                     # (main lane health also reflects this fake
        self.assertEqual([], recovered["errors"])                         # environment's missing hourly context)
        latest = json.loads(latest_path.read_text(encoding="utf-8"))
        self.assertEqual("HEALTHY", latest["job"]["state"])
        outcomes = [o for f in (target_root / "outcomes").glob("*.jsonl") for o in _lines(f)]
        self.assertEqual([tp.OBSERVED_TARGET_FIRST], [o["state"] for o in outcomes])
        self.assertTrue((target_root / "hypotheses").glob("*.jsonl").__next__().read_bytes().startswith(before))
        self.assertEqual(1, latest["cohorts"]["ELIGIBLE"]["total"][tp.OBSERVED_TARGET_FIRST])
        one_minute = [u for u in exchange.urls if "interval=1m" in u]
        self.assertTrue(one_minute)
        self.assertTrue(all("startTime=" in u and "endTime=" in u and "limit=" in u for u in one_minute))
        self.assertFalse([u for u in exchange.urls if "signature" in u or "/order" in u])


if __name__ == "__main__":
    unittest.main()
