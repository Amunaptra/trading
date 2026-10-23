import importlib.util
import json
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "build_grid_candidates_v2.py"
SPEC = importlib.util.spec_from_file_location("grid_candidates_v2", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def config(**overrides):
    path = Path(__file__).resolve().parents[1] / "config" / "grid_candidates_v2.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result.update(overrides)
    return result


def bars(count, start, step=0.02, spread=0.04):
    result = []
    for index in range(count):
        close = start + (index % 6 - 2.5) * step
        result.append({
            "open_time": index * 1000,
            "close_time": index * 1000 + 999,
            "open": close,
            "high": close + spread,
            "low": close - spread,
            "close": close,
            "volume": 1000.0,
        })
    return result


class CandidateV2Tests(unittest.TestCase):
    def test_budget_invariant_uses_level_count_not_interval_count(self):
        cfg = config(margin_budget_options_usdt=[10.0, 20.0, 30.0], margin_budget_max_usdt=30.0, leverage_atr_bands=[[99, 3]])
        metrics = {
            "atr_pct": 1.2,
            "range_1h": {"low": 9.0, "high": 11.0, "width_pct": 20.0},
            "last_price": 10.0,
            "spread_bps": 2.0,
        }
        plan, error = MODULE.plan_grid(cfg, {"min_notional": 5.0, "tick_size": 0.01, "quantity_step": 0.001, "min_quantity": 0.001}, metrics)
        self.assertIsNone(error)
        self.assertEqual(plan["grid_count"], 4)
        self.assertEqual(plan["level_count"], 5)
        self.assertAlmostEqual(plan["represented_level_notional_usdt"], 30.0)
        self.assertGreaterEqual(plan["per_level_notional_usdt"], 5.25)

    def test_exchange_min_notional_blocks_fixed_margin_grid(self):
        cfg = config(margin_budget_options_usdt=[10.0, 20.0, 30.0], margin_budget_max_usdt=30.0, leverage_atr_bands=[[99, 3]])
        metrics = {
            "atr_pct": 1.2,
            "range_1h": {"low": 9.0, "high": 11.0, "width_pct": 20.0},
            "last_price": 10.0,
            "spread_bps": 2.0,
        }
        plan, error = MODULE.plan_grid(cfg, {"min_notional": 20.0, "tick_size": 0.01, "quantity_step": 0.001, "min_quantity": 0.001}, metrics)
        self.assertIsNone(plan)
        self.assertEqual(error, "capital_budget_below_exchange_grid_min")

    def test_uses_smallest_allowed_margin_tier_that_makes_grid_feasible(self):
        cfg = config(margin_budget_options_usdt=[10.0, 20.0, 30.0], margin_budget_max_usdt=30.0, leverage_atr_bands=[[99, 2]])
        metrics = {
            "atr_pct": 2.0,
            "range_1h": {"low": 9.0, "high": 11.0, "width_pct": 20.0},
            "last_price": 10.0,
            "spread_bps": 2.0,
        }
        plan, error = MODULE.plan_grid(cfg, {"min_notional": 5.0, "tick_size": 0.01, "quantity_step": 0.001, "min_quantity": 0.001}, metrics)
        self.assertIsNone(error)
        self.assertEqual(plan["margin_budget_usdt"], 20.0)
        self.assertEqual(plan["suggested_notional_usdt"], 40.0)

    def test_quantity_quantization_must_still_meet_exchange_notional(self):
        cfg = config(margin_budget_options_usdt=[10.0], margin_budget_max_usdt=10.0, leverage_atr_bands=[[99, 3]])
        metrics = {
            "atr_pct": 1.0,
            "range_1h": {"low": 9.0, "high": 11.0, "width_pct": 20.0},
            "last_price": 10.0,
            "spread_bps": 2.0,
        }
        plan, error = MODULE.plan_grid(cfg, {"min_notional": 5.0, "tick_size": 0.01, "quantity_step": 10.0, "min_quantity": 10.0}, metrics)
        self.assertIsNone(plan)
        self.assertEqual(error, "symbol_rule_quantization_failed")

    def test_queue_only_blocks_explicit_tradeable_rows(self):
        blocked = MODULE.blocked_symbols(
            {"positions": []},
            {"plans": []},
            {"plans": [{"symbol": "OLDUSDT", "tradeable": False}, {"symbol": "LIVEUSDT", "tradeable": True}]},
        )
        self.assertNotIn("OLDUSDT", blocked)
        self.assertEqual(blocked["LIVEUSDT"], ["llm_tradeable_plan"])

    def test_signal_density_deduplicates_same_engine_epoch_shape(self):
        row = {"symbol": "AAAUSDT", "side": "long", "timeframe": "1h", "engine": "one", "features": {}}
        density, _ = MODULE.signal_evidence({"signals": [row, dict(row)]})
        self.assertEqual(density["AAAUSDT"]["long"], 1)

    def test_breakout_compares_latest_close_with_prior_window(self):
        sample = bars(25, 10.0)
        sample[-1]["close"] = max(row["high"] for row in sample[:-1]) + 1.0
        self.assertEqual(MODULE.breakout_state(sample, 20), "up")

    def test_source_parse_error_is_visible_not_empty_success(self):
        document, error = MODULE.read_json(Path(__file__).with_name("absent.json"))
        self.assertIsNone(document)
        self.assertIn("FileNotFoundError", error)

    def test_collector_execution_proxy_uses_visible_top_book(self):
        proxy = MODULE.collector_execution_proxy(
            {"best_bid": 9.99, "best_bid_qty": 20, "best_ask": 10.01, "best_ask_qty": 10},
            10.0,
            30.0,
            20.0,
        )
        self.assertAlmostEqual(proxy["minimum_top_book_notional_usdt"], 100.1)
        self.assertGreater(proxy["top_book_capacity_multiple"], 3.0)
        self.assertEqual(proxy["half_spread_slippage_proxy_bps"], 10.0)

    def test_candidate_builder_has_no_direct_binance_market_endpoint(self):
        script = MODULE_PATH.read_text(encoding="utf-8")
        cfg = config()
        self.assertNotIn("fapi.binance.com", script)
        self.assertNotIn("binance_rest_base", cfg)
        self.assertEqual(cfg["collector_base_url"], "http://127.0.0.1:8000")

    def test_config_hash_is_order_independent(self):
        self.assertEqual(MODULE.config_hash({"a": 1, "b": 2}), MODULE.config_hash({"b": 2, "a": 1}))

    def test_canonical_exchange_info_timestamp_is_recognized(self):
        observed, source = MODULE.document_time({"_v4_cached_at": "2026-07-13T17:21:14+00:00"}, MODULE_PATH)
        self.assertEqual(source, "_v4_cached_at")
        self.assertIsNotNone(observed)


if __name__ == "__main__":
    unittest.main()
