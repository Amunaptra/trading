"""End-to-end replay of the PHAUSDT shape through the real LiveSources adapters.

Hourly numbers are the recorded live 2026-09-25T18:59:59.999Z closed-1h values;
the 5m tape and OI are synthetic (no recorded PHA 5m tape exists locally).
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from research_lab.alpha_program_v1 import cpc_explosion_telemetry_input as live
from research_lab.alpha_program_v1 import cpc_explosion_telemetry_service as service
from research_lab.alpha_program_v1.tests.test_cpc_explosion_telemetry import (
    BOUNDARY, DECISION, FIVE, HOURLY_DECISION, flat_bars, impulse_bars, oi_flat,
)

CONFIG_PATH = Path(__file__).parents[2] / "config" / "cpc_explosion_telemetry_v1.json"
NOW = BOUNDARY + 25_000
PHA_REASONS = ["liquidity_ineligible", "taker_threshold", "oi_rank_threshold"]


def _row(bar: dict) -> list:
    return [bar["open_time"], str(bar["open"]), str(bar["high"]), str(bar["low"]), str(bar["close"]),
            str(bar["volume"]), bar["close_time"], str(bar["quote_volume"]), bar["trades"],
            str(bar["quote_volume"] / 2), str(bar["taker_buy_quote"]), "0"]


class Exchange:
    """Tiny fake of the public REST surface; records every URL it is asked for."""

    def __init__(self):
        self.urls: list[str] = []
        self.tapes = {
            "PHAUSDT": impulse_bars(closes=(1.004, 1.008, 1.012), quote=2_000_000.0, taker=0.75),
            "BTCUSDT": flat_bars(), "CALMUSDT": flat_bars(),
        }

    def __call__(self, url: str, timeout: float):
        self.urls.append(url)
        path, query = urlparse(url).path, parse_qs(urlparse(url).query)
        if path == "/fapi/v1/exchangeInfo":
            rows = [{"symbol": s, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"}
                    for s in list(self.tapes) + [f"F{i:03d}USDT" for i in range(60)]]
            return 200, {"symbols": rows}
        if path == "/fapi/v1/ticker/bookTicker":
            return 200, [{"symbol": s, "bidPrice": "0.9999", "askPrice": "1.0001", "time": NOW - 200}
                         for s in self.tapes]
        if path == "/fapi/v1/klines":
            bars = self.tapes[query["symbol"][0]]
            if "endTime" in query:
                bars = [b for b in bars if b["open_time"] <= int(query["endTime"][0])]
            if "startTime" in query:
                bars = [b for b in bars if b["open_time"] >= int(query["startTime"][0])]
            return 200, [_row(b) for b in bars[-int(query["limit"][0]):]]
        return 404, None


class PhaEndToEndTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        runtime = self.root / "research_lab" / "runtime"
        runtime.mkdir(parents=True)
        rows = [
            {"symbol": "PHAUSDT", "liquidity_eligible": False, "liquidity_rank_30d": 0.22,
             "liquidity_median_daily_quote_30d": 3_904_449.31559, "liquidity_coverage_7d": 1.0,
             "liquidity_history_continuous_30d": True, "quote_volume": 20_565_325.68606,
             "multi_horizon_momentum_rank": 0.990291},
            {"symbol": "BTCUSDT", "liquidity_eligible": True,
             "liquidity_median_daily_quote_30d": 9e9, "liquidity_coverage_7d": 1.0,
             "liquidity_history_continuous_30d": True, "quote_volume": 5e8},
            {"symbol": "CALMUSDT", "liquidity_eligible": True,
             "liquidity_median_daily_quote_30d": 5e7, "liquidity_coverage_7d": 1.0,
             "liquidity_history_continuous_30d": True, "quote_volume": 1e7},
        ]
        (runtime / "cpc_feature_snapshot.json").write_text(json.dumps({
            "version": "CPCFeatureSnapshotV1", "snapshot_id": "snap-pha", "decision_time": HOURLY_DECISION,
            "as_of_ms": HOURLY_DECISION + 15_000, "rows": rows}), encoding="utf-8")
        (runtime / "cpc_decision_snapshot.json").write_text(json.dumps({"diagnostics": [
            {"symbol": "PHAUSDT", "status": "INELIGIBLE", "reasons": PHA_REASONS,
             "metrics": {"signed_taker": 0.091262, "oi_change_6h_z30_rank": 0.110679,
                         "momentum_rank": 0.990291}},
            {"symbol": "BTCUSDT", "status": "INELIGIBLE", "reasons": ["momentum_threshold"], "metrics": {}},
            {"symbol": "CALMUSDT", "status": "INELIGIBLE", "reasons": ["momentum_threshold"], "metrics": {}},
        ]}), encoding="utf-8")
        info = self.root / "execution_layer_v4" / "runtime" / "exchange_info.json"
        info.parent.mkdir(parents=True)
        info.write_text(json.dumps({"symbols": [
            {"symbol": s, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"}
            for s in ("PHAUSDT", "BTCUSDT", "CALMUSDT")]}), encoding="utf-8")
        # The live canary state: a valid Demo cache that is 11 days old.
        os.utime(info, ((NOW - 11 * 86_400_000) / 1000.0,) * 2)
        oi_dir = self.root / "data_lake" / "market_state" / "binance_usdm" / "open_interest_5m" / "date=2026-09-25"
        oi_dir.mkdir(parents=True)
        with (oi_dir / "observations.jsonl").open("wb") as handle:
            for symbol, jump in (("PHAUSDT", 0.03), ("BTCUSDT", 0.0), ("CALMUSDT", 0.0)):
                base = oi_flat(jump)
                for ms in sorted(base["samples"]):
                    handle.write(json.dumps({
                        "schema_version": "BinanceUsdmOpenInterest5mV1",
                        "source": "binance_usdm_open_interest_statistics", "symbol": symbol,
                        "period": "5m", "market_environment": "binance_usdm_public",
                        "sum_open_interest": str(base["samples"][ms]), "period_end_ms": ms,
                        "received_at_ms": base["receipts"][ms]}).encode() + b"\n")
        self.exchange = Exchange()
        self.sources = live.LiveSources(http_get=self.exchange, sleep=lambda _s: None, clock=lambda: NOW)

    def _hashes(self):
        names = ("research_lab/runtime/cpc_feature_snapshot.json",
                 "research_lab/runtime/cpc_decision_snapshot.json",
                 "execution_layer_v4/runtime/exchange_info.json",
                 "data_lake/market_state/binance_usdm/open_interest_5m/date=2026-09-25/observations.jsonl")
        return {n: hashlib.sha256((self.root / n).read_bytes()).hexdigest() for n in names}

    def test_pha_shape_is_observed_end_to_end_without_mutating_cpc_inputs(self) -> None:
        before = self._hashes()
        self.assertTrue(service.run_once(self.root, enabled=True, now_ms=NOW, clock=lambda: NOW,
                                         sources=self.sources, config_path=CONFIG_PATH))
        self.assertEqual(before, self._hashes())                       # CPC/OI/exchange inputs untouched
        status = json.loads((self.root / service.DEFAULT_STATUS).read_text(encoding="utf-8"))
        self.assertEqual("HEALTHY", status["health_state"])
        self.assertEqual(3, status["universe_count"])
        self.assertEqual(1, status["triggered"])
        obs_file = next((self.root / service.HISTORY_ROOT / "observations").glob("*.jsonl"))
        rows = [json.loads(line) for line in obs_file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(["PHAUSDT"], [r["symbol"] for r in rows])
        pha = rows[0]
        self.assertEqual("TRIGGERED", pha["trigger_status"])
        self.assertEqual("ELIGIBLE", pha["eligibility"]["state"])
        self.assertTrue(pha["liquidity_divergence"]["divergence"])
        self.assertTrue(pha["liquidity_divergence"]["normal_30d_failed"])
        self.assertAlmostEqual(3_904_449.31559, pha["liquidity_divergence"]["median_daily_quote_30d"])
        self.assertEqual(PHA_REASONS, pha["cpc_context"]["cpc_reasons"])
        self.assertEqual("INELIGIBLE", pha["cpc_context"]["cpc_status"])
        self.assertAlmostEqual(0.091262, pha["cpc_context"]["signed_taker"])
        self.assertAlmostEqual(0.110679, pha["cpc_context"]["oi_change_6h_z30_rank"])
        self.assertEqual("snap-pha", pha["cpc_context"]["snapshot_id"])
        self.assertEqual({"bars_5m": "OK", "oi": "OK", "volume": "OK", "taker_flow": "OK",
                          "hourly_context": "OK", "exchange": "OK", "book": "OK",
                          "demo_compat": "UNKNOWN"}, pha["data_quality"])
        self.assertEqual("TRADEABLE", pha["exchangeability"]["public"]["state"])
        self.assertEqual("exchange_info_stale", pha["exchangeability"]["demo_compat"]["reason"])
        self.assertIn("demo_compat:UNKNOWN", pha["diagnostics"])           # never claimed Demo-compatible
        self.assertEqual(3, status["universe_count"])
        self.assertEqual(3, status["evaluated"])
        self.assertEqual("exchange_info_stale", status["exchange"]["demo_compat_error"])
        self.assertEqual([], pha["missing_components"])
        self.assertGreaterEqual(pha["knowledge_cutoff_ms"], pha["decision_time"])
        self.assertEqual("NONE", pha["chase_permission"])
        self.assertIs(False, pha["eligible_for_execution"])
        self.assertEqual("MATURE", pha["extension"]["late_entry_risk"])   # detected, not a chase licence
        latest = json.loads((self.root / service.DEFAULT_LATEST).read_text(encoding="utf-8"))
        self.assertEqual(1, latest["counts"]["liquidity_divergence"])
        self.assertEqual("PHAUSDT", latest["top_signals"][0]["symbol"])

    def test_only_public_get_market_data_was_requested(self) -> None:
        service.run_once(self.root, enabled=True, now_ms=NOW, clock=lambda: NOW,
                         sources=self.sources, config_path=CONFIG_PATH)
        self.assertTrue(self.exchange.urls)
        for url in self.exchange.urls:
            parsed = urlparse(url)
            self.assertEqual("fapi.binance.com", parsed.netloc)
            self.assertIn(parsed.path, ("/fapi/v1/klines", "/fapi/v1/ticker/bookTicker",
                                        "/fapi/v1/exchangeInfo"))
            self.assertNotIn("signature", url.lower())
            self.assertNotIn("timestamp", url.lower())
        self.assertEqual(1, sum(u.endswith("/fapi/v1/exchangeInfo") for u in self.exchange.urls))

    def test_forward_outcomes_mature_through_live_adapter(self) -> None:
        service.run_once(self.root, enabled=True, now_ms=NOW, clock=lambda: NOW,
                         sources=self.sources, config_path=CONFIG_PATH)
        tape = self.exchange.tapes["PHAUSDT"]
        for i in range(12):
            open_time = BOUNDARY + i * FIVE
            price = 1.012 + 0.001 * i
            tape.append({"open_time": open_time, "close_time": open_time + FIVE - 1, "open": price,
                         "high": price + 0.0015, "low": price - 0.0002, "close": price + 0.001,
                         "volume": 1.0, "quote_volume": 1.0, "taker_buy_quote": 0.5, "trades": 1, "closed": True})
        later = BOUNDARY + 12 * FIVE + 20_000
        later_sources = live.LiveSources(http_get=self.exchange, sleep=lambda _s: None, clock=lambda: later)
        self.assertTrue(service.run_once(self.root, enabled=True, now_ms=later, clock=lambda: later,
                                         sources=later_sources, config_path=CONFIG_PATH))
        out_file = next((self.root / service.HISTORY_ROOT / "outcomes").glob("*.jsonl"))
        outcomes = [json.loads(line) for line in out_file.read_text(encoding="utf-8").splitlines()]
        pha = [o for o in outcomes if o["symbol"] == "PHAUSDT"]
        first = min(o["decision_time"] for o in pha)
        labels = sorted(o["horizon_label"] for o in pha if o["decision_time"] == first)
        self.assertEqual(["15m", "1h", "5m"], labels)
        one_hour = next(o for o in pha if o["decision_time"] == first and o["horizon_label"] == "1h")
        self.assertEqual("MATURED", one_hour["state"])
        self.assertEqual(12, one_hour["bars_used"])
        self.assertGreater(one_hour["mfe"], 0.0)


if __name__ == "__main__":
    unittest.main()
