from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from research_lab.alpha_program_v1 import cpc_explosion_telemetry_input as live
from research_lab.alpha_program_v1.cpc_explosion_telemetry import load_config
from research_lab.alpha_program_v1.tests.test_cpc_explosion_telemetry import (
    BOUNDARY, DECISION, FIVE, HOURLY_DECISION,
)

CFG = load_config(Path(__file__).parents[2] / "config" / "cpc_explosion_telemetry_v1.json")
NOW = BOUNDARY + 25_000


def _kline(index: int, count: int = 48, *, quote=100_000.0, taker_quote=60_000.0):
    open_time = BOUNDARY - (count - index) * FIVE
    return [open_time, "1.0", "1.001", "0.999", "1.0005", "100000", open_time + FIVE - 1,
            str(quote), 120, "60000", str(taker_quote), "0"]


class FakeHttp:
    def __init__(self, routes=None):
        self.calls: list[str] = []
        self.routes = routes or {}

    def __call__(self, url: str, timeout: float):
        self.calls.append(url)
        for prefix, handler in self.routes.items():
            if url.split("?")[0].endswith(prefix):
                return handler(url)
        return 404, None


def _fast(http, **kw):
    return live.LiveSources(http_get=http, sleep=lambda _s: None, clock=lambda: NOW,
                            monotonic=kw.pop("monotonic", None) or (lambda: 0.0), **kw)


class KlineFetchTests(unittest.TestCase):
    def test_bars_are_parsed_with_quote_and_taker_fields_and_get_only(self) -> None:
        http = FakeHttp({"/fapi/v1/klines": lambda url: (200, [_kline(i) for i in range(48)])})
        report = _fast(http).bars(["AAAUSDT"], cfg=CFG, decision_time=DECISION, now_ms=NOW)
        bars = report["results"]["AAAUSDT"]["bars"]
        self.assertEqual(48, len(bars))
        self.assertEqual(100_000.0, bars[0]["quote_volume"])
        self.assertEqual(60_000.0, bars[0]["taker_buy_quote"])
        self.assertTrue(all(b["closed"] for b in bars))
        self.assertEqual(NOW, bars[-1]["received_at_ms"])
        query = parse_qs(urlparse(http.calls[0]).query)
        self.assertEqual(["5m"], query["interval"])
        self.assertEqual([str(DECISION)], query["endTime"])       # forming bar is never requested
        self.assertNotIn("signature", http.calls[0])
        self.assertTrue(http.calls[0].startswith("https://fapi.binance.com/fapi/v1/klines?"))

    def test_bar_inside_settle_margin_is_not_closed(self) -> None:
        rows = [_kline(i) for i in range(48)]
        http = FakeHttp({"/fapi/v1/klines": lambda url: (200, rows)})
        early = live.LiveSources(http_get=http, sleep=lambda _s: None, clock=lambda: DECISION + 2_000)
        report = early.bars(["AAAUSDT"], cfg=CFG, decision_time=DECISION, now_ms=DECISION + 2_000)
        self.assertFalse(report["results"]["AAAUSDT"]["bars"][-1]["closed"])

    def test_http_errors_and_invalid_payload_are_explicit(self) -> None:
        http = FakeHttp({"/fapi/v1/klines": lambda url: (
            (500, None) if "BAD" in url else (200, {"unexpected": True}) if "ODD" in url
            else (200, [_kline(0)] + [["x"]]))})
        report = _fast(http, workers=1).bars(["BADUSDT", "ODDUSDT", "MALUSDT"], cfg=CFG,
                                             decision_time=DECISION, now_ms=NOW)
        self.assertEqual("http_500", report["results"]["BADUSDT"]["error"])
        self.assertEqual("invalid_payload", report["results"]["ODDUSDT"]["error"])
        self.assertEqual("invalid_payload", report["results"]["MALUSDT"]["error"])

    def test_rate_limit_stops_all_further_requests(self) -> None:
        def handler(url):
            return (429, None) if "S001" in url else (200, [_kline(i) for i in range(48)])
        http = FakeHttp({"/fapi/v1/klines": handler})
        symbols = [f"S{i:03d}USDT" for i in range(6)]
        report = _fast(http, workers=1).bars(symbols, cfg=CFG, decision_time=DECISION, now_ms=NOW)
        self.assertTrue(report["rate_limited"])
        self.assertEqual(2, len(http.calls))
        self.assertEqual("rate_limited", report["results"]["S005USDT"]["error"])
        self.assertEqual("http_429", report["results"]["S001USDT"]["error"])

    def test_request_cap_and_deadline_report_budget_exhaustion(self) -> None:
        cfg = json.loads(json.dumps(CFG))
        cfg["fetch"]["max_requests_per_cycle"] = 2
        http = FakeHttp({"/fapi/v1/klines": lambda url: (200, [_kline(i) for i in range(48)])})
        symbols = [f"S{i:03d}USDT" for i in range(5)]
        report = _fast(http, workers=1).bars(symbols, cfg=cfg, decision_time=DECISION, now_ms=NOW)
        self.assertEqual(2, len(http.calls))
        self.assertTrue(report["deadline_hit"])
        self.assertEqual("budget_exhausted", report["results"]["S004USDT"]["error"])
        ticks = iter(range(0, 10_000, 100))
        cfg2 = json.loads(json.dumps(CFG))
        http2 = FakeHttp({"/fapi/v1/klines": lambda url: (200, [_kline(i) for i in range(48)])})
        report = _fast(http2, workers=1, monotonic=lambda: float(next(ticks))).bars(
            symbols, cfg=cfg2, decision_time=DECISION, now_ms=NOW)
        self.assertTrue(report["deadline_hit"])

    def test_forward_bars_request_window_after_decision(self) -> None:
        http = FakeHttp({"/fapi/v1/klines": lambda url: (200, [_kline(i, 3) for i in range(3)])})
        report = _fast(http).forward_bars([("obs1", "AAAUSDT", DECISION + 1, 12)], cfg=CFG, now_ms=NOW)
        query = parse_qs(urlparse(http.calls[0]).query)
        self.assertEqual([str(DECISION + 1)], query["startTime"])
        self.assertEqual(["12"], query["limit"])
        self.assertEqual(3, len(report["results"]["obs1"]["bars"]))

    def test_book_ticker_is_mapped_per_symbol(self) -> None:
        payload = [{"symbol": "AAAUSDT", "bidPrice": "0.9999", "askPrice": "1.0001", "time": NOW - 500},
                   {"symbol": "BADUSDT", "bidPrice": "0", "askPrice": "0"}]
        http = FakeHttp({"/fapi/v1/ticker/bookTicker": lambda url: (200, payload)})
        book = _fast(http).book(CFG, NOW)
        self.assertEqual("OK", book["AAAUSDT"]["state"])
        self.assertEqual(0.9999, book["AAAUSDT"]["bid"])
        self.assertEqual(NOW, book["AAAUSDT"]["received_at_ms"])
        self.assertNotIn("BADUSDT", book)


class DemoExchangeCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.path = self.root / "execution_layer_v4" / "runtime" / "exchange_info.json"
        self.path.parent.mkdir(parents=True)

    def _write(self, symbols, age_ms=1_000):
        self.path.write_text(json.dumps({"symbols": symbols}), encoding="utf-8")
        stamp = (NOW - age_ms) / 1000.0
        os.utime(self.path, (stamp, stamp))

    def test_tradeable_not_tradeable_and_unlisted(self) -> None:
        self._write([{"symbol": "AAAUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"},
                     {"symbol": "LITUSDT", "status": "SETTLING", "contractType": "PERPETUAL", "quoteAsset": "USDT"}])
        result = live.LiveSources().demo_exchange(self.root, NOW, CFG)
        self.assertIsNone(result["error"])
        self.assertEqual("TRADEABLE", result["symbols"]["AAAUSDT"]["state"])
        self.assertEqual("NOT_TRADEABLE", result["symbols"]["LITUSDT"]["state"])
        self.assertEqual("NOT_TRADEABLE", result["missing_state"])       # absent from a fresh cache
        self.assertEqual("not_listed_in_demo_cache", result["missing_reason"])

    def test_stale_cache_never_claims_demo_compatibility(self) -> None:
        eleven_days = 11 * 86_400_000                                    # the observed live cache age
        self._write([{"symbol": "AAAUSDT", "status": "TRADING", "contractType": "PERPETUAL",
                      "quoteAsset": "USDT"}], age_ms=eleven_days)
        stale = live.LiveSources().demo_exchange(self.root, NOW, CFG)
        self.assertEqual("exchange_info_stale", stale["error"])
        self.assertEqual({}, stale["symbols"])                           # even a listed symbol is not claimed
        self.assertEqual("UNKNOWN", stale["missing_state"])
        self.assertEqual("exchange_info_stale", stale["missing_reason"])
        self.assertAlmostEqual(eleven_days, stale["cache_age_ms"], delta=2)   # float mtime rounding

    def test_stale_or_missing_file_never_asserts_listing_state(self) -> None:
        self._write([], age_ms=CFG["eligibility"]["max_exchange_info_age_ms"] + 1_000)
        stale = live.LiveSources().demo_exchange(self.root, NOW, CFG)
        self.assertEqual("exchange_info_stale", stale["error"])
        self.assertEqual("UNKNOWN", stale["missing_state"])
        self.path.unlink()
        missing = live.LiveSources().demo_exchange(self.root, NOW, CFG)
        self.assertEqual("exchange_info_unreadable", missing["error"])
        self.assertEqual("UNKNOWN", missing["missing_state"])

    def test_reader_never_writes_the_file(self) -> None:
        self._write([])
        before = (self.path.read_bytes(), self.path.stat().st_mtime_ns)
        live.LiveSources().demo_exchange(self.root, NOW, CFG)
        self.assertEqual(before, (self.path.read_bytes(), self.path.stat().st_mtime_ns))


def _public_rows(count: int = 60) -> list[dict]:
    rows = [{"symbol": f"S{i:03d}USDT", "status": "TRADING", "contractType": "PERPETUAL",
             "quoteAsset": "USDT"} for i in range(count)]
    rows.append({"symbol": "LITUSDT", "status": "SETTLING", "contractType": "PERPETUAL", "quoteAsset": "USDT"})
    rows.append({"symbol": "BTCUSDT_260327", "status": "TRADING", "contractType": "CURRENT_QUARTER",
                 "quoteAsset": "USDT"})
    return rows


class PublicExchangeTests(unittest.TestCase):
    def test_one_anonymous_get_gives_current_public_tradeability(self) -> None:
        http = FakeHttp({"/fapi/v1/exchangeInfo": lambda url: (200, {"symbols": _public_rows()})})
        result = _fast(http).public_exchange(CFG, NOW)
        self.assertIsNone(result["error"])
        self.assertEqual("TRADEABLE", result["symbols"]["S001USDT"]["state"])
        self.assertEqual("NOT_TRADEABLE", result["symbols"]["LITUSDT"]["state"])
        self.assertEqual("NOT_TRADEABLE", result["symbols"]["BTCUSDT_260327"]["state"])
        self.assertEqual("NOT_LISTED", result["missing_state"])
        self.assertIn(f"@{NOW}", result["symbols"]["S001USDT"]["source_ref"])
        self.assertEqual(["https://fapi.binance.com/fapi/v1/exchangeInfo"], http.calls)

    def test_transient_transport_failure_is_retried_once_then_recovers(self) -> None:
        calls = []

        def transient(url, timeout):
            calls.append(url)
            if len(calls) == 1:
                raise OSError("temporary network failure")
            return 200, {"symbols": _public_rows()}

        result = _fast(transient).public_exchange(CFG, NOW)
        self.assertIsNone(result["error"])
        self.assertEqual("TRADEABLE", result["symbols"]["S001USDT"]["state"])
        self.assertEqual(2, len(calls))

    def test_failed_or_truncated_read_is_unknown_never_not_listed(self) -> None:
        for route, expected in (
                (lambda url: (500, None), "public_exchange_info_http_500"),
                (lambda url: (200, {"symbols": _public_rows(3)}), "public_exchange_info_invalid"),
                (lambda url: (200, ["not", "a", "dict"]), "public_exchange_info_invalid")):
            result = _fast(FakeHttp({"/fapi/v1/exchangeInfo": route})).public_exchange(CFG, NOW)
            self.assertEqual(expected, result["error"])
            self.assertEqual({}, result["symbols"])
            self.assertEqual("UNKNOWN", result["missing_state"])

        def boom(url, timeout):
            raise TimeoutError("slow")
        calls = []
        def counted_boom(url, timeout):
            calls.append(url)
            return boom(url, timeout)
        result = _fast(counted_boom).public_exchange(CFG, NOW)
        self.assertEqual("public_exchange_info_transport:TimeoutError", result["error"])
        self.assertEqual("UNKNOWN", result["missing_state"])
        self.assertEqual(CFG["fetch"]["exchange_info_attempts"], len(calls))

    def test_throttled_exchange_info_stops_every_later_request(self) -> None:
        http = FakeHttp({"/fapi/v1/exchangeInfo": lambda url: (429, None),
                         "/fapi/v1/klines": lambda url: (200, [_kline(i) for i in range(48)])})
        sources = _fast(http)
        self.assertEqual("public_exchange_info_http_429", sources.public_exchange(CFG, NOW)["error"])
        report = sources.bars(["AAAUSDT", "BBBUSDT"], cfg=CFG, decision_time=DECISION, now_ms=NOW)
        self.assertTrue(report["rate_limited"])
        self.assertEqual("rate_limited", report["results"]["AAAUSDT"]["error"])
        self.assertEqual(1, len(http.calls))                              # only the exchangeInfo GET


class FullUniverseFetchCapacityTests(unittest.TestCase):
    """A 516-symbol cycle must be schedulable inside the deadline (live run covered only 132)."""

    UNIVERSE = 516

    @staticmethod
    def _makespan(starts: list[float], workers: int, latency: float) -> float:
        """Deterministic list-scheduling of requests over a bounded worker pool."""
        import heapq
        free = [0.0] * workers
        heapq.heapify(free)
        end = 0.0
        for slot in sorted(starts):
            begin = max(slot, heapq.heappop(free))
            heapq.heappush(free, begin + latency)
            end = max(end, begin + latency)
        return end

    def _run(self, cfg, symbols):
        delays: list[float] = []
        http = FakeHttp({"/fapi/v1/klines": lambda url: (200, [_kline(i) for i in range(48)])})
        sources = live.LiveSources(http_get=http, sleep=delays.append, clock=lambda: NOW,
                                   monotonic=lambda: 0.0)            # constant time => slot i = i * pacing
        report = sources.bars(symbols, cfg=cfg, decision_time=DECISION, now_ms=NOW)
        return report, [0.0] + delays, http

    def test_516_symbols_cover_and_finish_inside_deadline_at_1s_latency(self) -> None:
        symbols = [f"S{i:03d}USDT" for i in range(self.UNIVERSE)]
        report, starts, http = self._run(CFG, symbols)
        fetch = CFG["fetch"]
        self.assertEqual(self.UNIVERSE, report["requests"])
        self.assertFalse(report["deadline_hit"])
        self.assertFalse(report["rate_limited"])
        self.assertEqual(self.UNIVERSE, len(http.calls))
        self.assertTrue(all(r["error"] is None for r in report["results"].values()))
        self.assertEqual(self.UNIVERSE, len(starts))
        self.assertAlmostEqual((self.UNIVERSE - 1) * fetch["pacing_seconds"], max(starts), places=6)
        makespan = self._makespan(starts, fetch["workers"], latency=1.0)
        self.assertLessEqual(makespan, 0.8 * fetch["cycle_deadline_seconds"])
        self.assertLess(makespan, 300.0 - 60.0)                          # well inside the 5m cadence
        # worst case: every request runs to the full per-request timeout
        self.assertLessEqual(self._makespan(starts, fetch["workers"], latency=fetch["timeout_seconds"]),
                             0.8 * fetch["cycle_deadline_seconds"])
        self.assertLessEqual(fetch["workers"], 32)                       # bounded concurrency
        self.assertLessEqual(self.UNIVERSE, fetch["max_requests_per_cycle"])

    def test_makespan_model_reproduces_the_failed_live_shape(self) -> None:
        # Live: workers=4 and ~4.7 s effective latency => ~134 requests in 150 s, 132 symbols.
        symbols = [f"S{i:03d}USDT" for i in range(self.UNIVERSE)]
        old = json.loads(json.dumps(CFG))
        old["fetch"].update(workers=4, pacing_seconds=0.12)
        _, starts, _ = self._run(old, symbols)
        self.assertGreater(self._makespan(starts, 4, latency=4.7), CFG["fetch"]["cycle_deadline_seconds"])
        self.assertLess(self._makespan(starts, CFG["fetch"]["workers"], latency=4.7),
                        CFG["fetch"]["cycle_deadline_seconds"])          # new config survives slow latency

    def test_rate_limit_stop_still_bounds_in_flight_requests_with_many_workers(self) -> None:
        http = FakeHttp({"/fapi/v1/klines": lambda url: (429, None)})
        symbols = [f"S{i:03d}USDT" for i in range(self.UNIVERSE)]
        report = _fast(http).bars(symbols, cfg=CFG, decision_time=DECISION, now_ms=NOW)
        self.assertTrue(report["rate_limited"])
        self.assertLessEqual(len(http.calls), CFG["fetch"]["workers"])   # at most one in flight per worker
        stopped = [r for r in report["results"].values() if r["error"] == "rate_limited"]
        self.assertGreaterEqual(len(stopped), self.UNIVERSE - CFG["fetch"]["workers"])

    def test_teapot_418_also_stops(self) -> None:
        http = FakeHttp({"/fapi/v1/klines": lambda url: (418, None)})
        symbols = [f"S{i:03d}USDT" for i in range(64)]
        report = _fast(http, workers=1).bars(symbols, cfg=CFG, decision_time=DECISION, now_ms=NOW)
        self.assertTrue(report["rate_limited"])
        self.assertEqual(1, len(http.calls))


class HourlyContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / "research_lab" / "runtime").mkdir(parents=True)

    def _write(self, name, payload):
        (self.root / "research_lab" / "runtime" / name).write_text(json.dumps(payload), encoding="utf-8")

    def test_rows_are_indexed_and_decision_metrics_merged(self) -> None:
        self._write("cpc_feature_snapshot.json", {
            "version": "CPCFeatureSnapshotV1", "snapshot_id": "s1", "decision_time": HOURLY_DECISION,
            "as_of_ms": HOURLY_DECISION + 15_000,
            "rows": [{"symbol": "PHAUSDT", "liquidity_eligible": False,
                      "liquidity_median_daily_quote_30d": 3904449.31559, "quote_volume": 20565325.68606},
                     {"symbol": "BTCUSDT", "liquidity_eligible": True}]})
        self._write("cpc_decision_snapshot.json", {"diagnostics": [
            {"symbol": "PHAUSDT", "status": "INELIGIBLE",
             "reasons": ["liquidity_ineligible", "taker_threshold", "oi_rank_threshold"],
             "metrics": {"signed_taker": 0.091262, "oi_change_6h_z30_rank": 0.110679}},
            {"symbol": "BTCUSDT", "status": "ELIGIBLE", "reasons": [], "metrics": {}}]})
        result = live.LiveSources().hourly(self.root, CFG)
        self.assertIsNone(result["error"])
        self.assertEqual({"snapshot_id": "s1", "decision_time": HOURLY_DECISION,
                          "as_of_ms": HOURLY_DECISION + 15_000}, result["snapshot"])
        pha = result["rows"]["PHAUSDT"]
        self.assertEqual("INELIGIBLE", pha["cpc_status"])
        self.assertEqual(["liquidity_ineligible", "taker_threshold", "oi_rank_threshold"], pha["cpc_reasons"])
        self.assertAlmostEqual(0.091262, pha["signed_taker"])

    def test_missing_or_invalid_snapshot_is_an_error_not_an_empty_success(self) -> None:
        self.assertEqual("feature_snapshot_unreadable", live.LiveSources().hourly(self.root, CFG)["error"])
        self._write("cpc_feature_snapshot.json", {"version": "other", "rows": []})
        self.assertEqual("feature_snapshot_invalid", live.LiveSources().hourly(self.root, CFG)["error"])

    def test_misaligned_decision_diagnostics_are_dropped_not_guessed(self) -> None:
        self._write("cpc_feature_snapshot.json", {
            "version": "CPCFeatureSnapshotV1", "snapshot_id": "s1", "decision_time": HOURLY_DECISION,
            "as_of_ms": HOURLY_DECISION + 15_000, "rows": [{"symbol": "AAAUSDT"}, {"symbol": "BBBUSDT"}]})
        self._write("cpc_decision_snapshot.json", {"diagnostics": [{"symbol": "AAAUSDT", "status": "ELIGIBLE"}]})
        result = live.LiveSources().hourly(self.root, CFG)
        self.assertNotIn("cpc_status", result["rows"]["AAAUSDT"])


class OiTailTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.dir = self.root / "data_lake" / "market_state" / "binance_usdm" / "open_interest_5m"

    def _record(self, symbol, ms, value, *, received=None, env="binance_usdm_public", **extra):
        row = {"schema_version": "BinanceUsdmOpenInterest5mV1", "source": "binance_usdm_open_interest_statistics",
               "symbol": symbol, "period": "5m", "market_environment": env, "sum_open_interest": str(value),
               "period_end_ms": ms, "received_at_ms": ms + 60_000 if received is None else received,
               "record_sha256": "x"}
        row.update(extra)
        return row

    def _write(self, rows, date="2026-09-25", raw_tail=b""):
        path = self.dir / f"date={date}" / "observations.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as handle:
            for row in rows:
                handle.write(json.dumps(row).encode() + b"\n")
            handle.write(raw_tail)

    def read(self, symbols=("AAAUSDT",), as_of=NOW, cfg=CFG):
        return live.LiveSources().oi(self.root, list(symbols), decision_time=DECISION, as_of_ms=as_of, cfg=cfg)

    def test_causal_filters_and_conflicts(self) -> None:
        latest = (DECISION // FIVE) * FIVE
        rows = [self._record("AAAUSDT", latest - i * FIVE, 1000 + i) for i in range(6)]
        rows.append(self._record("AAAUSDT", latest + FIVE, 9999))                 # after decision
        rows.append(self._record("AAAUSDT", latest - 10 * FIVE, 1, received=NOW + 1))  # after knowledge
        rows.append(self._record("AAAUSDT", latest - 11 * FIVE, 5))
        rows.append(self._record("AAAUSDT", latest - 11 * FIVE, 6))               # conflicting duplicate
        rows.append(self._record("AAAUSDT", latest - 12 * FIVE + 1, 7))           # off grid
        rows.append(self._record("BBBUSDT", latest, 1))                           # not requested
        rows.append(self._record("AAAUSDT", latest - 13 * FIVE, 8, env="binance_usdm_demo"))
        self._write(rows, raw_tail=b'{"partial": ')
        out = self.read()["AAAUSDT"]
        self.assertIsNone(out["error"])
        self.assertEqual(set(latest - i * FIVE for i in range(6)), set(out["samples"]))
        self.assertEqual(1000.0, out["samples"][latest])
        self.assertEqual(latest + 60_000, out["receipts"][latest])

    def test_no_files_or_no_rows_are_explicit(self) -> None:
        self.assertEqual("oi_log_unavailable", self.read()["AAAUSDT"]["error"])
        self._write([self._record("ZZZUSDT", DECISION - 1000, 1)])
        self.assertEqual("oi_no_rows", self.read()["AAAUSDT"]["error"])

    def test_tail_is_bounded_and_older_file_used_only_for_remaining_budget(self) -> None:
        cfg = json.loads(json.dumps(CFG))
        latest = (DECISION // FIVE) * FIVE
        old = [self._record("AAAUSDT", latest - (30 + i) * FIVE, 900 + i) for i in reversed(range(3))]
        new = [self._record("AAAUSDT", latest - i * FIVE, 1000) for i in reversed(range(3))]  # chronological
        self._write(old, date="2026-09-24")
        self._write(new, date="2026-09-25")
        out = self.read(cfg=cfg)["AAAUSDT"]
        self.assertEqual(6, len(out["samples"]))                          # both files, budget allows
        cfg["oi"]["max_tail_bytes"] = len(json.dumps(new[-1])) * 2
        out = self.read(cfg=cfg)["AAAUSDT"]
        self.assertLessEqual(len(out["samples"]), 3)                      # bounded read
        self.assertIn(latest, out["samples"])

    def test_reader_never_writes_the_log(self) -> None:
        latest = (DECISION // FIVE) * FIVE
        self._write([self._record("AAAUSDT", latest, 1000)])
        path = next(self.dir.glob("date=*/observations.jsonl"))
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        self.read()
        self.assertEqual(before, (path.read_bytes(), path.stat().st_mtime_ns))
        self.assertEqual([path], list(self.dir.rglob("*.*")))             # no state/sidecar files created


if __name__ == "__main__":
    unittest.main()
