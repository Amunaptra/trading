from __future__ import annotations

import ast
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1 import cpc_explosion_telemetry_service as service
from research_lab.alpha_program_v1.cpc_explosion_telemetry import load_config
from research_lab.alpha_program_v1.tests.test_cpc_explosion_telemetry import (
    BOUNDARY, DECISION, FIVE, HOURLY_DECISION, flat_bars, impulse_bars, oi_flat, _bar,
)

CONFIG_PATH = Path(__file__).parents[2] / "config" / "cpc_explosion_telemetry_v1.json"
PACKAGE = Path(__file__).parents[1]
NEW_MODULES = ("cpc_explosion_telemetry.py", "cpc_explosion_telemetry_input.py",
               "cpc_explosion_telemetry_service.py", "run_cpc_explosion_telemetry_once.py",
               "cpc_explosion_target_path.py", "cpc_explosion_target_path_service.py")
NOW = BOUNDARY + 25_000


def _hourly(symbols, *, failed=("EXPLUSDT",)):
    rows = {s: {"liquidity_eligible": s not in failed,
                "liquidity_median_daily_quote_30d": 3_900_000.0 if s in failed else 5e7,
                "liquidity_coverage_7d": 1.0, "liquidity_history_continuous_30d": True,
                "quote_volume": 2e7, "cpc_status": "INELIGIBLE" if s in failed else "ELIGIBLE",
                "cpc_reasons": ["liquidity_ineligible"] if s in failed else []}
            for s in symbols}
    return {"error": None, "rows": rows,
            "snapshot": {"snapshot_id": "snap-1", "decision_time": HOURLY_DECISION,
                         "as_of_ms": HOURLY_DECISION + 15_000}}


class FakeSources:
    def __init__(self, symbols=("EXPLUSDT", "CALMUSDT", "BADUSDT"), *, explode=("EXPLUSDT",)):
        self.symbols, self.explode = list(symbols), set(explode)
        self.bar_calls = self.forward_calls = 0
        self.forward_rows: dict[str, list[dict]] = {}
        self.deadline_from = None       # index from which symbols are budget-starved
        self.hourly_error = False
        self.public_error = False
        self.book_error = False
        self.demo_stale = False

    def hourly(self, root, cfg):
        if self.hourly_error:
            return {"error": "feature_snapshot_unreadable", "rows": {}, "snapshot": None}
        return _hourly(self.symbols)

    def public_exchange(self, cfg, now_ms):
        if self.public_error:
            return {"error": "public_exchange_info_http_500", "symbols": {}, "missing_state": "UNKNOWN"}
        return {"error": None, "missing_state": "NOT_LISTED",
                "symbols": {s: {"state": "TRADEABLE", "source_ref": "public"} for s in self.symbols}}

    def demo_exchange(self, root, now_ms, cfg):
        if self.demo_stale:                        # the observed live state: 11-day-old cache
            return {"error": "exchange_info_stale", "symbols": {}, "missing_state": "UNKNOWN",
                    "missing_reason": "exchange_info_stale", "cache_age_ms": 950_400_000}
        return {"error": None, "missing_state": "NOT_TRADEABLE", "missing_reason": "not_listed_in_demo_cache",
                "cache_age_ms": 1_000, "source_ref": "cache",
                "symbols": {s: {"state": "TRADEABLE", "reason": None, "source_ref": "cache"}
                            for s in self.symbols}}

    def book(self, cfg, now_ms):
        if self.book_error:
            raise OSError("temporary_book_failure")
        return {s: {"state": "OK", "bid": 0.9999, "ask": 1.0001, "received_at_ms": DECISION + 20_000}
                for s in self.symbols}

    def bars(self, symbols, *, cfg, decision_time, now_ms):
        self.bar_calls += 1
        results = {}
        delta = decision_time - DECISION
        for index, symbol in enumerate(symbols):
            if self.deadline_from is not None and index >= self.deadline_from:
                results[symbol] = {"bars": None, "error": "budget_exhausted"}
            elif symbol == "BADUSDT":
                results[symbol] = {"bars": None, "error": "http_500"}
            elif symbol in self.explode:
                results[symbol] = {"bars": _shift(impulse_bars(
                    closes=(1.004, 1.008, 1.012), quote=600_000.0, taker=0.75), delta), "error": None}
            else:
                results[symbol] = {"bars": _shift(flat_bars(), delta), "error": None}
        return {"results": results, "requests": len(symbols),
                "deadline_hit": self.deadline_from is not None, "rate_limited": False}

    def oi(self, root, symbols, *, decision_time, as_of_ms, cfg):
        delta = decision_time - DECISION
        base = oi_flat(0.03)
        shifted = {"samples": {k + delta: v for k, v in base["samples"].items()},
                   "receipts": {k + delta: v + delta for k, v in base["receipts"].items()},
                   "error": None}
        return {s: shifted for s in symbols}

    def forward_bars(self, items, *, cfg, now_ms):
        self.forward_calls += 1
        return {"results": {key: {"bars": self.forward_rows.get(symbol), "error": None
                                  if symbol in self.forward_rows else "no_rows"}
                            for key, symbol, _start, _limit in items},
                "requests": len(items), "deadline_hit": False, "rate_limited": False}


def _shift(bars, delta):
    return [dict(b, open_time=b["open_time"] + delta, close_time=b["close_time"] + delta) for b in bars]


def _forward_rows(count: int, *, start=BOUNDARY, price=1.012, step=0.001):
    rows = []
    for i in range(count):
        o = price + i * step
        rows.append({"open_time": start + i * FIVE, "close_time": start + i * FIVE + FIVE - 1,
                     "open": o, "high": o + step * 1.5, "low": o - step * 0.2,
                     "close": o + step, "closed": True})
    return rows


def _lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


class ServiceBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.sources = FakeSources()

    def run_cycle(self, now_ms=NOW, sources=None, **kw) -> bool:
        return service.run_once(self.root, enabled=True, now_ms=now_ms, clock=lambda: now_ms,
                                sources=sources or self.sources, config_path=CONFIG_PATH, **kw)

    def read(self, rel) -> dict:
        return json.loads((self.root / rel).read_text(encoding="utf-8"))

    def obs_files(self):
        return sorted((self.root / service.HISTORY_ROOT / "observations").glob("date=*.jsonl"))

    def out_files(self):
        return sorted((self.root / service.HISTORY_ROOT / "outcomes").glob("date=*.jsonl"))


class HappyPathTests(ServiceBase):
    def test_disabled_writes_only_status_and_touches_no_source(self) -> None:
        self.assertTrue(service.run_once(self.root, enabled=False, now_ms=NOW, sources=self.sources))
        self.assertEqual("DISABLED", self.read(service.DEFAULT_STATUS)["health_state"])
        self.assertEqual(0, self.sources.bar_calls)
        self.assertFalse((self.root / service.DEFAULT_LATEST).exists())

    def test_cycle_counts_ledger_and_read_model(self) -> None:
        self.assertTrue(self.run_cycle())
        status = self.read(service.DEFAULT_STATUS)
        latest = self.read(service.DEFAULT_LATEST)
        self.assertEqual("HEALTHY", status["health_state"])
        self.assertEqual(3, status["universe_count"])
        self.assertEqual(2, status["evaluated"])
        self.assertEqual(1, status["triggered"])
        self.assertEqual(1, status["unavailable"])
        self.assertEqual(DECISION, status["decision_time"])
        self.assertTrue(status["evaluation_complete"])
        self.assertEqual("NONE", status["execution_authority"])
        self.assertEqual(1, latest["counts"]["triggered"])
        self.assertEqual({"bars_unavailable": 1, "score_below_threshold": 1}, latest["reason_counts"])
        top = latest["top_signals"]
        self.assertEqual("EXPLUSDT", top[0]["symbol"])
        self.assertEqual("TRIGGERED", top[0]["trigger_status"])
        self.assertTrue(top[0]["liquidity_divergence"])
        self.assertEqual("NONE", latest["execution_authority"])
        self.assertIs(False, latest["eligible_for_execution"])
        rows = _lines(self.obs_files()[0])
        self.assertEqual(["EXPLUSDT"], [r["symbol"] for r in rows])
        self.assertEqual("CPCExplosionObservationV1", rows[0]["schema_version"])
        self.assertTrue(rows[0]["liquidity_divergence"]["divergence"])

    def test_hourly_context_failure_falls_back_to_exchange_universe_and_flags_missing(self) -> None:
        self.sources.hourly_error = True
        self.assertTrue(self.run_cycle())
        row = _lines(self.obs_files()[0])[0]
        self.assertEqual("MISSING", row["data_quality"]["hourly_context"])
        self.assertEqual(3, self.read(service.DEFAULT_STATUS)["universe_count"])

    def test_stale_demo_cache_does_not_make_symbols_ineligible(self) -> None:
        # Live canary defect: an 11-day-old Demo cache made all 132 evaluated symbols UNKNOWN/ineligible.
        self.sources.demo_stale = True
        self.assertTrue(self.run_cycle())
        status = self.read(service.DEFAULT_STATUS)
        latest = self.read(service.DEFAULT_LATEST)
        self.assertEqual(1, status["triggered"])                       # public tradeability decides
        self.assertEqual(0, latest["counts"]["triggered_ineligible"])
        self.assertNotIn("not_exchangeable", latest["reason_counts"])
        self.assertEqual({"UNKNOWN": 3}, latest["counts"]["demo_compat_counts"])  # every universe symbol
        self.assertEqual("exchange_info_stale", status["exchange"]["demo_compat_error"])
        self.assertEqual(950_400_000, status["exchange"]["demo_compat_cache_age_ms"])
        self.assertIsNone(status["exchange"]["public_error"])
        row = _lines(self.obs_files()[0])[0]
        self.assertEqual("ELIGIBLE", row["eligibility"]["state"])
        self.assertEqual("TRADEABLE", row["exchangeability"]["public"]["state"])
        self.assertEqual("UNKNOWN", row["exchangeability"]["demo_compat"]["state"])
        top = latest["top_signals"][0]
        self.assertEqual("TRADEABLE", top["public_exchange_state"])
        self.assertEqual("UNKNOWN", top["demo_compat_state"])

    def test_fresh_demo_cache_is_recorded_as_compatible_separately(self) -> None:
        self.assertTrue(self.run_cycle())
        row = _lines(self.obs_files()[0])[0]
        self.assertEqual("TRADEABLE", row["exchangeability"]["demo_compat"]["state"])
        self.assertEqual({"TRADEABLE": 3}, self.read(service.DEFAULT_LATEST)["counts"]["demo_compat_counts"])

    def test_public_exchange_failure_is_degraded_and_never_claims_listing(self) -> None:
        self.sources.public_error = True
        self.assertTrue(self.run_cycle())
        status = self.read(service.DEFAULT_STATUS)
        self.assertEqual("DEGRADED", status["health_state"])
        self.assertEqual("public_exchange_info_http_500", status["exchange"]["public_error"])
        row = _lines(self.obs_files()[0])[0]
        self.assertEqual("TRIGGERED_INELIGIBLE", row["trigger_status"])
        self.assertIn("not_exchangeable:UNKNOWN", row["eligibility"]["reasons"])

    def test_next_boundary_self_recovers_after_public_network_returns(self) -> None:
        self.sources.public_error = True
        self.assertTrue(self.run_cycle())
        self.assertEqual("DEGRADED", self.read(service.DEFAULT_STATUS)["health_state"])

        self.sources.public_error = False
        self.assertTrue(self.run_cycle(now_ms=NOW + FIVE))
        recovered = self.read(service.DEFAULT_STATUS)
        self.assertEqual("HEALTHY", recovered["health_state"])
        self.assertIsNone(recovered["exchange"]["public_error"])
        self.assertTrue(recovered["evaluation_complete"])

    def test_book_transport_failure_is_degraded_and_not_hidden(self) -> None:
        self.sources.book_error = True
        self.assertTrue(self.run_cycle())
        status = self.read(service.DEFAULT_STATUS)
        self.assertEqual("DEGRADED", status["health_state"])
        self.assertIn("book:OSError", status["errors"])
        self.assertEqual(2, status["evaluated"])
        self.assertEqual(0, status["triggered"])
        self.assertEqual(1, self.read(service.DEFAULT_LATEST)["counts"]["triggered_ineligible"])

    def test_budget_exhaustion_is_reported_not_hidden(self) -> None:
        self.sources.deadline_from = 1
        self.assertTrue(self.run_cycle())
        status = self.read(service.DEFAULT_STATUS)
        self.assertFalse(status["evaluation_complete"])
        self.assertEqual("DEGRADED", status["health_state"])
        self.assertTrue(status["budget"]["deadline_hit"])
        self.assertIn("bars_unavailable", self.read(service.DEFAULT_LATEST)["reason_counts"])


class SettleWaitTests(unittest.TestCase):
    def test_wait_is_only_the_remainder_of_the_settle_window(self) -> None:
        self.assertAlmostEqual(9.5, service.settle_wait_seconds(BOUNDARY + 500, 10_000), places=3)
        self.assertAlmostEqual(0.0, service.settle_wait_seconds(BOUNDARY + 10_000, 10_000))
        self.assertAlmostEqual(0.0, service.settle_wait_seconds(BOUNDARY + 150_000, 10_000))
        self.assertAlmostEqual(10.0, service.settle_wait_seconds(BOUNDARY, 10_000), places=3)


class RateLimitBackoffTests(ServiceBase):
    def test_rate_limited_boundary_is_not_retried_until_the_next_boundary(self) -> None:
        original = self.sources.bars

        def limited(symbols, **kw):
            report = original(symbols, **kw)
            report.update(rate_limited=True)
            return report
        self.sources.bars = limited
        self.run_cycle()
        self.assertTrue(self.read(service.DEFAULT_STATUS)["budget"]["rate_limited"])
        calls = self.sources.bar_calls
        self.assertTrue(self.run_cycle(now_ms=NOW + 60_000))          # same boundary
        self.assertEqual(calls, self.sources.bar_calls)                # no request while throttled
        self.assertTrue(self.run_cycle(now_ms=NOW + FIVE))             # next boundary retries
        self.assertEqual(calls + 1, self.sources.bar_calls)


class IdempotenceTests(ServiceBase):
    def test_same_boundary_rerun_is_skipped_and_writes_nothing_new(self) -> None:
        self.run_cycle()
        first = self.obs_files()[0].read_bytes()
        calls = self.sources.bar_calls
        self.assertTrue(self.run_cycle(now_ms=NOW + 30_000))
        self.assertEqual(calls, self.sources.bar_calls)
        self.assertEqual(first, self.obs_files()[0].read_bytes())

    def test_restart_with_lost_status_does_not_duplicate_observations(self) -> None:
        self.run_cycle()
        (self.root / service.DEFAULT_STATUS).unlink()
        self.assertTrue(self.run_cycle(now_ms=NOW + 60_000))
        self.assertEqual(1, len(_lines(self.obs_files()[0])))
        # first-write-wins: the immutable record keeps its original knowledge cutoff
        self.assertEqual(NOW, _lines(self.obs_files()[0])[0]["knowledge_cutoff_ms"])

    def test_torn_final_line_is_isolated_and_not_fatal(self) -> None:
        self.run_cycle()
        path = self.obs_files()[0]
        with path.open("ab") as handle:
            handle.write(b'{"observation_id": "torn"')       # crash mid-append
        (self.root / service.DEFAULT_STATUS).unlink()
        self.assertTrue(self.run_cycle(now_ms=NOW + FIVE))  # next boundary
        good = [r for r in (self._safe(l) for l in path.read_text(encoding="utf-8").splitlines()) if r]
        self.assertEqual(2, len(good))
        self.assertEqual(2, len({r["observation_id"] for r in good}))

    @staticmethod
    def _safe(line):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            return None

    def test_next_boundary_creates_a_new_observation(self) -> None:
        self.run_cycle()
        self.run_cycle(now_ms=NOW + FIVE)
        self.assertEqual(2, len(_lines(self.obs_files()[0])))

    def test_settle_margin_evaluates_previous_boundary_until_bar_is_final(self) -> None:
        self.run_cycle(now_ms=BOUNDARY + 2_000)                   # too early for BOUNDARY
        self.assertEqual(DECISION - FIVE, self.read(service.DEFAULT_STATUS)["decision_time"])


class ForwardOutcomeTests(ServiceBase):
    def test_outcomes_mature_once_per_horizon_and_never_duplicate(self) -> None:
        self.run_cycle()
        first_id = _lines(self.obs_files()[0])[0]["observation_id"]
        mine = lambda: [o for o in _lines(self.out_files()[0]) if o["observation_id"] == first_id]  # noqa: E731
        self.sources.forward_rows["EXPLUSDT"] = _forward_rows(3)
        t15 = BOUNDARY + 3 * FIVE + 20_000
        self.run_cycle(now_ms=t15)
        outcomes = mine()
        self.assertEqual({"5m", "15m"}, {o["horizon_label"] for o in outcomes})
        self.assertTrue(all(o["state"] == "MATURED" for o in outcomes))
        self.run_cycle(now_ms=t15 + 30_000)      # same boundary: skipped, still no duplicates
        self.sources.forward_rows["EXPLUSDT"] = _forward_rows(12)
        self.run_cycle(now_ms=BOUNDARY + 12 * FIVE + 20_000)
        outcomes = mine()
        self.assertEqual(["15m", "1h", "5m"], sorted(o["horizon_label"] for o in outcomes))
        everything = _lines(self.out_files()[0])
        self.assertEqual(len(everything), len({o["outcome_id"] for o in everything}))
        one_h = next(o for o in outcomes if o["horizon_label"] == "1h")
        self.assertEqual(12, one_h["bars_used"])
        self.assertGreater(one_h["mfe"], 0)

    def test_partial_window_is_not_reported_then_expires_explicitly(self) -> None:
        self.run_cycle()
        self.sources.forward_rows["EXPLUSDT"] = _forward_rows(2)
        self.run_cycle(now_ms=BOUNDARY + 3 * FIVE + 20_000)
        labels = [o["horizon_label"] for o in _lines(self.out_files()[0])]
        self.assertEqual(["5m"], labels)                          # 15m window incomplete
        cfg = load_config(CONFIG_PATH)
        late = DECISION + 900_000 + cfg["forward"]["grace_ms"] + FIVE + 20_000
        self.run_cycle(now_ms=late)
        rows = {o["horizon_label"]: o for o in _lines(self.out_files()[0])}
        self.assertEqual("EXPIRED_INCOMPLETE", rows["15m"]["state"])
        self.assertIsNone(rows["15m"].get("forward_return"))

    def test_untracked_observations_get_no_forward_fetch(self) -> None:
        self.sources.explode = set()
        self.run_cycle()
        self.assertEqual([], self.obs_files())
        self.run_cycle(now_ms=NOW + 3 * FIVE)
        self.assertEqual(0, self.sources.forward_calls)


class BoundedReadModelTests(ServiceBase):
    def test_many_signals_stay_bounded(self) -> None:
        symbols = [f"S{i:03d}USDT" for i in range(60)]
        self.sources = FakeSources(symbols, explode=symbols)
        self.run_cycle()
        cfg = load_config(CONFIG_PATH)
        rows = _lines(self.obs_files()[0])
        self.assertEqual(cfg["track"]["max_per_cycle"], len(rows))          # ledger bounded/cycle
        latest_path = self.root / service.DEFAULT_LATEST
        latest = json.loads(latest_path.read_text(encoding="utf-8"))
        self.assertLessEqual(len(latest["top_signals"]), cfg["read_model"]["top_signals"])
        self.assertLessEqual(len(latest["recent_observations"]), cfg["read_model"]["recent_observations"])
        self.assertLess(latest_path.stat().st_size, 96 * 1024)
        self.assertEqual(60, latest["counts"]["triggered"])                # counts are not capped
        self.assertEqual(cfg["track"]["max_per_cycle"] , latest["counts"]["tracked_persisted"])

    def test_operational_snapshot_is_separate_from_history(self) -> None:
        self.run_cycle()
        self.assertTrue(service.DEFAULT_LATEST.as_posix().startswith("research_lab/runtime/"))
        self.assertTrue(service.HISTORY_ROOT.as_posix().startswith("data_lake/research/"))
        self.assertNotEqual(service.DEFAULT_LATEST.parent, service.HISTORY_ROOT)
        dumped = json.dumps(self.read(service.DEFAULT_LATEST))
        for raw_tape_key in ('"open_time"', '"taker_buy_quote"', '"quote_volume"', '"raw"'):
            self.assertNotIn(raw_tape_key, dumped)                   # no raw tape in the UI input


class ZeroAuthorityBoundaryTests(ServiceBase):
    FORBIDDEN_IMPORT_FRAGMENTS = (
        "execution_layer_v4", "cpc_v4_gateway", "cpc_v4_adapter", "cpc_intent_producer",
        "cpc_queue", "cpc_execution_journal", "cpc_execution_contract", "cpc_trade_intent",
        "cpc_portfolio", "cpc_acceptance", "cpc_demo_decision", "cpc_demo_geometry",
        "cpc_snapshot_service", "cpc_source_adapter", "ws_collector", "shared_public_capture",
        "shared_public_store", "binance_client", "cpc_entry_quality",
    )
    FORBIDDEN_LITERALS = (
        "ws_collector", "portfolio_candidate_pool", "cpc_decision_snapshot.json.tmp",
        "cpc_trade_intent", "execution_journal", "reservation", "/fapi/v1/order",
        "/fapi/v1/leverage", "/fapi/v1/marginType", "X-MBX-APIKEY", "signature=",
        "apiKey", "api_secret", "listenKey", "algoOrder", "newOrder",
    )

    def _sources(self):
        for name in NEW_MODULES:
            yield name, (PACKAGE / name).read_text(encoding="utf-8")

    def test_no_imports_into_cpc_v4_execution_collector_or_exchange_paths(self) -> None:
        for name, text in self._sources():
            for node in ast.walk(ast.parse(text)):
                targets = []
                if isinstance(node, ast.Import):
                    targets = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    targets = [(node.module or "")] + [a.name for a in node.names]
                for target in targets:
                    for fragment in self.FORBIDDEN_IMPORT_FRAGMENTS:
                        self.assertNotIn(fragment, target, f"{name} imports {target}")

    def test_no_order_credential_or_collector_literals_and_no_post_requests(self) -> None:
        for name, text in self._sources():
            for literal in self.FORBIDDEN_LITERALS:
                self.assertNotIn(literal, text, f"{name} contains {literal}")
            self.assertNotIn('method="POST"', text)
            self.assertNotIn("method='POST'", text)
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("post", "put", "delete"):
                    self.fail(f"{name} performs a mutating HTTP call")

    def test_write_targets_are_only_the_telemetry_prefixes(self) -> None:
        outputs = [name for name in dir(service)
                   if name.startswith(("DEFAULT_", "HISTORY_")) and isinstance(getattr(service, name), Path)]
        self.assertTrue(outputs)
        for name in outputs:
            self.assertIn("cpc_explosion", str(getattr(service, name)), name)

    def test_run_touches_no_cpc_v4_or_collector_file(self) -> None:
        seeded = {
            "research_lab/runtime/cpc_portfolio_candidate_pool.json": b'{"candidates":[]}',
            "research_lab/runtime/cpc_decision_snapshot.json": b'{"status":"NO_CANDIDATE"}',
            "research_lab/runtime/cpc_feature_snapshot.json": b'{"rows":[]}',
            "execution_layer_v4/runtime/exchange_info.json": b'{"symbols":[]}',
            "execution_layer_v4/runtime/cpc_execution_journal.jsonl": b"",
            "ws_collector/data/klines/EXPLUSDT/5m.jsonl": b"",
        }
        for rel, payload in seeded.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        before = {rel: hashlib.sha256((self.root / rel).read_bytes()).hexdigest() for rel in seeded}
        self.run_cycle()
        self.sources.forward_rows["EXPLUSDT"] = _forward_rows(3)
        self.run_cycle(now_ms=BOUNDARY + 3 * FIVE + 20_000)
        after = {rel: hashlib.sha256((self.root / rel).read_bytes()).hexdigest() for rel in seeded}
        self.assertEqual(before, after)
        created = {p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                   if p.is_file() and p.relative_to(self.root).as_posix() not in seeded}
        for rel in created:
            self.assertTrue(rel.startswith(("research_lab/runtime/cpc_explosion_telemetry_",
                                            "data_lake/research/cpc_explosion_telemetry_v1/")), rel)


if __name__ == "__main__":
    unittest.main()
