from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from research_lab.scripts.run_public_shadow_impulse_once import (
    append_new_events,
    evaluate_public_bars,
    fetch_interval_with_retry,
    fetch_symbol_bars,
    select_public_universe,
    stable_pair,
)
from research_lab.scripts.run_public_shadow_impulse_lifecycle_once import (
    adverse_fill,
    funding_cashflow,
    measurement_fields,
    replay_event,
    trail_candidate,
)


class PublicShadowUniverseTests(unittest.TestCase):
    def test_event_log_is_append_only_and_deduplicated(self) -> None:
        rows = [
            {"observation_id": "scan", "state": "scanning"},
            {"observation_id": "event-1", "state": "entry_ready"},
        ]
        with TemporaryDirectory() as temp:
            log = Path(temp) / "events.jsonl"
            index = Path(temp) / "event_index.json"
            self.assertEqual(append_new_events(rows, log, index), 1)
            self.assertEqual(append_new_events(rows, log, index), 0)
            lines = log.read_text(encoding="utf-8").splitlines()
            written = __import__("json").loads(lines[0])
        self.assertEqual(len(lines), 1)
        self.assertIn("ledger_appended_at", written)
        self.assertGreater(written["ledger_appended_time_ms"], 0)

    def test_public_evaluation_records_actual_evaluation_time(self) -> None:
        class Result:
            def to_dict(self):
                return {"state": "scanning"}

        class Engine:
            seen_now = None

            def evaluate(self, symbol, bars, now):
                self.seen_now = now
                return Result()

        engine = Engine()
        row = evaluate_public_bars(engine, "BTCUSDT", {}, ["top_volume"])
        self.assertIsNotNone(engine.seen_now)
        self.assertEqual(row["public_evaluated_at"], engine.seen_now.isoformat())
        self.assertEqual(row["public_universe_sources"], ["top_volume"])

    def test_closed_bar_cache_skips_fresh_timeframes(self) -> None:
        observed_ms = 3_600_100
        calls = []

        def forbidden(*args, **kwargs):
            calls.append((args, kwargs))
            raise AssertionError("fresh cache must not fetch")

        with TemporaryDirectory() as temp:
            bars = {}
            for timeframe, interval_ms in {
                "5m": 300_000,
                "15m": 900_000,
                "1h": 3_600_000,
                "4h": 14_400_000,
            }.items():
                expected_close = (observed_ms // interval_ms) * interval_ms - 1
                bars[timeframe] = [
                    {
                        "open_time": expected_close - interval_ms + 1,
                        "close_time": expected_close,
                    }
                ]
            cache = Path(temp) / "BTCUSDT.json"
            cache.write_text(
                __import__("json").dumps(
                    {
                        "market_data_source": "https://example.invalid",
                        "bars": bars,
                    }
                ),
                encoding="utf-8",
            )
            result = fetch_symbol_bars(
                "BTCUSDT",
                observed_ms,
                "https://example.invalid",
                100,
                Path(temp),
            )
        self.assertEqual(calls, [])
        self.assertEqual(set(result), {"5m", "15m", "1h", "4h"})

    def test_public_fetch_retries_transient_failure(self) -> None:
        calls = []

        def flaky(*args, **kwargs):
            calls.append((args, kwargs))
            if len(calls) < 3:
                raise TimeoutError("transient")
            return [{"close_time": 1}]

        rows = fetch_interval_with_retry(
            "BTCUSDT",
            "15m",
            0,
            1,
            base_url="https://example.invalid",
            attempts=3,
            fetcher=flaky,
        )
        self.assertEqual(rows, [{"close_time": 1}])
        self.assertEqual(len(calls), 3)

    def test_stable_pairs_are_excluded(self) -> None:
        self.assertTrue(stable_pair("USDCUSDT"))
        self.assertFalse(stable_pair("BTCUSDT"))

    def test_selection_is_public_deterministic_and_bounded(self) -> None:
        symbols = []
        tickers = []
        for index in range(12):
            symbol = f"C{index}USDT"
            symbols.append(
                {
                    "symbol": symbol,
                    "status": "TRADING",
                    "contractType": "PERPETUAL",
                    "quoteAsset": "USDT",
                }
            )
            tickers.append(
                {
                    "symbol": symbol,
                    "quoteVolume": str(30_000_000 - index * 1_000_000),
                    "priceChangePercent": str(index - 6),
                }
            )
        symbols.append(
            {
                "symbol": "USDCUSDT",
                "status": "TRADING",
                "contractType": "PERPETUAL",
                "quoteAsset": "USDT",
            }
        )
        tickers.append(
            {
                "symbol": "USDCUSDT",
                "quoteVolume": "999999999",
                "priceChangePercent": "50",
            }
        )
        selected, labels, counts = select_public_universe(
            {"symbols": symbols},
            tickers,
            max_symbols=8,
            reserve_for_early_hotset=2,
            volume_target=3,
            gainer_target=2,
            loser_target=2,
            abs_mover_target=1,
        )
        self.assertLessEqual(len(selected), 6)
        self.assertNotIn("USDCUSDT", selected)
        self.assertEqual(selected[:3], ["C0USDT", "C1USDT", "C2USDT"])
        self.assertTrue(all(symbol in labels for symbol in selected))
        self.assertEqual(counts["top_volume"], 3)


class PublicShadowLifecycleTests(unittest.TestCase):
    @staticmethod
    def event(side: str = "long", stop: float = 98.0) -> dict:
        return {
            "observation_id": "obs-1",
            "state": "entry_ready",
            "strategy": "regime_transition_impulse",
            "strategy_version": "regime_transition_impulse_15m_v1",
            "symbol": "TESTUSDT",
            "side": side,
            "event_time_ms": 899_999,
            "plan": {
                "plan_id": "plan-1",
                "symbol": "TESTUSDT",
                "side": side,
                "event_time_ms": 899_999,
                "stop": stop,
                "estimated_notional_usdt": 200.0,
                "exit_policy": {
                    "activation_r": 0.8,
                    "min_stop_step_r": 0.1,
                    "floor_tiers": [{"min_mfe_r": 0.8, "protected_r": 0.1}],
                    "atr": {"period": 2, "timeframe": "15m", "mult": 1.0},
                    "mfe_giveback": {"starts_at_r": 3.0, "lock_ratio": 0.65},
                    "time_stop": {"no_progress_bars": 6, "min_progress_r": 0.4, "action": "close"},
                },
            },
        }

    @staticmethod
    def bar(open_time: int, open_price: float, high: float, low: float, close: float) -> dict:
        return {
            "open_time": open_time,
            "close_time": open_time + 299_999,
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
            "volume": 1.0,
        }

    def test_adverse_fill_is_symmetric(self) -> None:
        self.assertGreater(adverse_fill(100.0, "long", entry=True), 100.0)
        self.assertLess(adverse_fill(100.0, "short", entry=True), 100.0)
        self.assertLess(adverse_fill(100.0, "long", entry=False), 100.0)
        self.assertGreater(adverse_fill(100.0, "short", entry=False), 100.0)

    def test_measurement_cohort_requires_real_latency_fields(self) -> None:
        legacy = self.event()
        self.assertFalse(measurement_fields(legacy)["measurement_eligible"])
        current = self.event()
        current["public_evaluated_time_ms"] = 1_000
        current["ledger_appended_time_ms"] = 1_100
        current["evidence"] = {
            "signal_delivery": {"delay_seconds": 60.0, "max_delay_seconds": 90.0}
        }
        fields = measurement_fields(current)
        self.assertTrue(fields["measurement_eligible"])
        self.assertEqual(fields["measurement_cohort"], "public_real_latency_v2")

    def test_same_bar_stop_first_prevents_false_mfe(self) -> None:
        bars = {
            "5m": [self.bar(900_000, 100.0, 110.0, 97.0, 105.0)],
            "15m": [],
            "1h": [
                {"open_time": 0, "close_time": 899_999, "open": 100, "high": 101, "low": 99, "close": 100}
            ],
        }
        status, row = replay_event(
            self.event(), bars, now_ms=1_200_000, funding_fetcher=lambda *args: []
        )
        self.assertEqual(status, "closed")
        self.assertEqual(row["exit_reason"], "stop")
        self.assertLess(row["mfe_r"], 0.01)

    def test_entry_gap_is_excluded(self) -> None:
        bars = {"5m": [self.bar(1_200_000, 100.0, 101.0, 99.0, 100.0)], "15m": [], "1h": []}
        status, row = replay_event(
            self.event(), bars, now_ms=1_500_000, funding_fetcher=lambda *args: []
        )
        self.assertEqual(status, "excluded")
        self.assertEqual(row["reason"], "entry_path_gap")

    def test_entry_waits_for_first_bar_after_ledger_availability(self) -> None:
        event = self.event()
        event["ledger_appended_time_ms"] = 900_001
        bars = {
            "5m": [
                self.bar(900_000, 90.0, 91.0, 89.0, 90.0),
                self.bar(1_200_000, 100.0, 101.0, 97.0, 98.0),
            ],
            "15m": [],
            "1h": [{"close_time": 899_999, "close": 100.0}],
        }
        status, row = replay_event(
            event, bars, now_ms=1_500_000, funding_fetcher=lambda *args: []
        )
        self.assertEqual(status, "closed")
        self.assertAlmostEqual(row["entry_ref_price"], 100.0)
        self.assertEqual(row["entry_time_ms"], 1_200_000)

    def test_trail_candidate_is_monotonic(self) -> None:
        policy = self.event()["plan"]["exit_policy"]
        candidate = trail_candidate(
            side="long",
            entry=100.0,
            initial_stop=98.0,
            current_stop=100.2,
            peak_price=104.0,
            atr=1.0,
            policy=policy,
        )
        self.assertIsNotNone(candidate)
        self.assertGreater(float(candidate), 100.2)

    def test_trail_from_closed_15m_is_effective_on_next_5m_bar(self) -> None:
        path = [
            self.bar(900_000, 100.0, 101.0, 99.0, 100.5),
            self.bar(1_200_000, 100.5, 102.0, 100.0, 101.5),
            self.bar(1_500_000, 101.5, 104.0, 99.0, 103.5),
            self.bar(1_800_000, 103.5, 103.6, 100.0, 100.5),
        ]
        bars_15m = [
            {"open_time": -900_000, "close_time": -1, "open": 99, "high": 100, "low": 98, "close": 99},
            {"open_time": 0, "close_time": 899_999, "open": 99, "high": 100, "low": 98, "close": 99},
            {"open_time": 900_000, "close_time": 1_799_999, "open": 100, "high": 104, "low": 99, "close": 103.5},
        ]
        status, row = replay_event(
            self.event(),
            {
                "5m": path,
                "15m": bars_15m,
                "1h": [{"close_time": 899_999, "close": 100.0}],
            },
            now_ms=2_100_000,
            funding_fetcher=lambda *args: [],
        )
        self.assertEqual(status, "closed")
        self.assertEqual(row["exit_reason"], "stop")
        self.assertEqual(row["exit_time_ms"], 2_099_999)
        self.assertEqual(len(row["trail_updates"]), 1)

    def test_funding_uses_only_last_closed_1h_proxy(self) -> None:
        total, applied, error = funding_cashflow(
            side="long",
            quantity=2.0,
            entry_time_ms=1,
            exit_time_ms=10_000,
            bars_1h=[
                {"close_time": 4_000, "close": 100.0},
                {"close_time": 8_000, "close": 200.0},
            ],
            events=[{"fundingTime": 6_000, "fundingRate": "0.001"}],
        )
        self.assertIsNone(error)
        self.assertAlmostEqual(float(total), -0.2)
        self.assertEqual(applied[0]["mark_proxy"], 100.0)


if __name__ == "__main__":
    unittest.main()
