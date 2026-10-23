from __future__ import annotations

import sys
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from grid_tracker_v2_core import (  # noqa: E402
    admit_candidates,
    apply_funding,
    build_record,
    compact_state,
    new_state,
    performance_snapshot,
    process_trade,
    process_mark_price,
    sync_candidate_status,
    summarize_data_quality,
    utc_iso,
    validate_record,
)


NOW = 1_800_000_000_000


def config(**overrides):
    values = {
        "top_n": 5,
        "candidate_max_age_seconds": 1200,
        "max_track_days": 7.0,
        "maker_fee_rate": 0.0002,
        "taker_fee_rate": 0.0005,
        "forced_exit_slippage_bps": 2.0,
        "trade_volume_participation_rate": 1.0,
        "valuation_event_interval_seconds": 15,
        "blocked_candidate_epochs_to_exit": 2,
        "hard_exit_reason_prefixes": ["candidate_absent", "atr_explosive", "chronos_strong_direction"],
        "closed_keep": 500,
    }
    values.update(overrides)
    return values


def candidate(reference=95.0, symbol="TESTUSDT"):
    return {
        "symbol": symbol,
        "grid_eligible": True,
        "grid_mode": "neutral",
        "reason": "range_regime_ok",
        "risk_score": 0.9,
        "advice": {
            "grid_levels": [90.0, 100.0, 110.0],
            "grid_lower": 90.0,
            "grid_upper": 110.0,
            "stop_lower": 80.0,
            "stop_upper": 120.0,
            "per_level_notional_usdt": 20.0,
            "suggested_notional_usdt": 60.0,
        },
        "last_price": reference,
    }


def candidates_doc(row=None):
    return {
        "ok": True,
        "generated_at": utc_iso(NOW),
        "candidates": [row or candidate()],
    }


def v2_candidate(symbol="V2USDT", admission_status="accepted"):
    return {
        "symbol": symbol,
        "grid_eligible": True,
        "status": "eligible",
        "reason": "collector_evaluation_ok_live_admission_pending",
        "grid_mode": "neutral",
        "scores": {"opportunity_score": 0.81},
        "advice": {
            "grid_levels": [90.0, 100.0, 110.0],
            "grid_lower": 90.0,
            "grid_upper": 110.0,
            "stop_lower": 80.0,
            "stop_upper": 120.0,
            "per_level_notional_usdt": 6.0,
            "suggested_notional_usdt": 30.0,
            "margin_budget_usdt": 10.0,
            "suggested_leverage": 3,
        },
        "live_admission": {
            "status": admission_status,
            "reason": "binance_live_admission_ok" if admission_status == "accepted" else "live_spread_too_wide",
            "metrics": {"source": "binance_futures_live"},
        },
    }


class GridTrackerV2Tests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.emit = self.events.append

    def build(self, reference=95.0):
        return build_record(candidate(reference), utc_iso(NOW), reference, NOW, config(), self.emit)

    def test_stale_or_outside_stop_candidate_is_not_admitted(self):
        state = new_state()
        admitted = admit_candidates(state, candidates_doc(), {"TESTUSDT": 125.0}, NOW + 1000, config(), self.emit)
        self.assertEqual([], admitted)
        self.assertEqual([], state["active"])

        admitted = admit_candidates(
            state, candidates_doc(), {"TESTUSDT": 95.0}, NOW + 1_300_000,
            config(candidate_max_age_seconds=1200), self.emit,
        )
        self.assertEqual([], admitted)

    def test_unsupported_biased_mode_is_not_silently_simulated_as_neutral(self):
        row = candidate()
        row["grid_mode"] = "long_biased"
        document = candidates_doc(row)
        state = new_state()
        admitted = admit_candidates(state, document, {"TESTUSDT": 95.0}, NOW + 1000, config(), self.emit)
        self.assertEqual([], admitted)

    def test_exchange_symbol_rules_quantize_price_and_quantity(self):
        rules_config = config(
            require_symbol_rules=True,
            symbol_rules={
                "TESTUSDT": {
                    "tick_size": 0.1,
                    "quantity_step": 0.01,
                    "min_quantity": 0.01,
                    "min_notional": 5.0,
                }
            },
        )
        row = candidate()
        row["advice"]["grid_levels"] = [90.04, 100.06, 110.04]
        record = build_record(row, utc_iso(NOW), 95.0, NOW, rules_config, self.emit)
        self.assertEqual([90.0, 100.1, 110.0], record["levels"])
        for order in record["orders"]:
            self.assertAlmostEqual(0.0, (order["quantity"] * 100) % 1)
            self.assertGreaterEqual(order["quantity"] * order["price"], 5.0)

    def test_same_advice_epoch_cannot_reenter_after_close(self):
        state = new_state()
        record = self.build()
        record["status"] = "closed"
        state["active"].append(record)
        compact_state(state, NOW + 1000, 500)
        admitted = admit_candidates(state, candidates_doc(), {"TESTUSDT": 95.0}, NOW + 2000, config(), self.emit)
        self.assertEqual([], admitted)
        self.assertIn(record["advice_id"], state["closed_advice_ids"])

    def test_top_n_caps_total_active_cohort_and_uses_next_valid_candidate(self):
        state = new_state()
        existing = self.build()
        existing["symbol"] = "EXISTINGUSDT"
        state["active"].append(existing)
        rows = []
        for index, symbol in enumerate(("BADUSDT", "ONEUSDT", "TWOUSDT")):
            row = candidate()
            row["symbol"] = symbol
            row["risk_score"] = 100 - index
            rows.append(row)
        capped_config = config(
            top_n=2,
            require_symbol_rules=True,
            symbol_rules={
                "ONEUSDT": {
                    "tick_size": 0.01, "quantity_step": 0.01,
                    "min_quantity": 0.01, "min_notional": 5.0,
                },
                "TWOUSDT": {
                    "tick_size": 0.01, "quantity_step": 0.01,
                    "min_quantity": 0.01, "min_notional": 5.0,
                },
            },
        )
        admitted = admit_candidates(
            state,
            {"ok": True, "generated_at": utc_iso(NOW), "candidates": rows},
            {symbol: 95.0 for symbol in ("BADUSDT", "ONEUSDT", "TWOUSDT")},
            NOW + 1000,
            capped_config,
            self.emit,
        )
        self.assertEqual(["ONEUSDT"], [record["symbol"] for record in admitted])
        self.assertEqual(2, len(state["active"]))

    def test_v2_candidate_requires_accepted_live_admission(self):
        rules = {
            "V2USDT": {
                "tick_size": 0.1, "quantity_step": 0.01,
                "min_quantity": 0.01, "min_notional": 5.0,
            }
        }
        cfg = config(require_live_admission=True, require_symbol_rules=True, symbol_rules=rules)
        rejected = v2_candidate(admission_status="rejected")
        document = {"ok": True, "generated_at": utc_iso(NOW), "candidates": [rejected]}
        state = new_state()
        self.assertEqual([], admit_candidates(state, document, {"V2USDT": 95.0}, NOW + 1000, cfg, self.emit))

        accepted = v2_candidate()
        document["candidates"] = [accepted]
        admitted = admit_candidates(state, document, {"V2USDT": 95.0}, NOW + 2000, cfg, self.emit)
        self.assertEqual(["V2USDT"], [row["symbol"] for row in admitted])
        self.assertEqual(0.81, admitted[0]["opportunity_score"])
        self.assertEqual(10.0, admitted[0]["margin_budget_usdt"])
        self.assertEqual("accepted", admitted[0]["live_admission"]["status"])

    def test_partial_fill_is_capped_by_explicit_trade_participation(self):
        record = self.build()
        process_trade(record, {
            "t": 1, "p": "100", "q": "1", "T": NOW + 1000, "E": NOW + 1000,
            "m": False,
        }, config(trade_volume_participation_rate=0.1), self.emit)
        order = next(order for order in record["orders"] if order["side"] == "SELL" and order["price"] == 100.0)
        self.assertEqual("partial", order["status"])
        self.assertAlmostEqual(0.1, order["filled_qty"])
        self.assertAlmostEqual(0.1, sum(lot["quantity"] for lot in record["lots"] if lot["side"] == "SHORT"))
        fill = next(event for event in self.events if event["event_type"] == "order_fill")
        self.assertEqual(1, fill["market_trade_id"])
        self.assertEqual(100.0, fill["market_trade_price"])
        self.assertEqual(1.0, fill["market_trade_quantity"])
        self.assertFalse(fill["market_buyer_is_maker"])
        self.assertEqual(0.1, fill["trade_volume_participation_rate"])
        self.assertEqual([], validate_record(record))

    def test_neutral_boundary_reverse_requires_two_explicit_sell_orders(self):
        record = self.build()
        buy_quantity = next(order["quantity"] for order in record["orders"] if order["side"] == "BUY")
        process_trade(record, {
            "t": 1, "p": "89", "q": "10", "T": NOW + 1000, "E": NOW + 1000,
            "m": True,
        }, config(), self.emit)
        sells_at_100 = [
            order for order in record["orders"]
            if order["side"] == "SELL" and order["price"] == 100.0 and order["status"] in {"open", "partial"}
        ]
        self.assertEqual(2, len(sells_at_100))

        process_trade(record, {
            "t": 2, "p": "101", "q": "10", "T": NOW + 2000, "E": NOW + 2000,
            "m": False,
        }, config(), self.emit)
        long_qty = sum(lot["quantity"] for lot in record["lots"] if lot["side"] == "LONG")
        short_qty = sum(lot["quantity"] for lot in record["lots"] if lot["side"] == "SHORT")
        self.assertAlmostEqual(0.0, long_qty)
        self.assertAlmostEqual(0.2, short_qty)
        self.assertGreater(record["completed_qty"], 0.0)
        self.assertAlmostEqual(buy_quantity, record["completed_qty"])
        self.assertEqual([], validate_record(record))

    def test_seven_day_close_realizes_inventory_fees_and_slippage(self):
        record = self.build(reference=100.0)
        process_trade(record, {
            "t": 1, "p": "111", "q": "10", "T": NOW + 1000, "E": NOW + 1000,
            "m": False,
        }, config(), self.emit)
        self.assertTrue(record["lots"])
        process_mark_price(record, {
            "E": NOW + 8 * 86400000,
            "p": "115",
            "r": "0.0001",
            "T": NOW + 8 * 86400000 + 3600000,
        }, config(), self.emit)
        self.assertEqual("closed", record["status"])
        self.assertEqual("max_track_days", record["close_reason"])
        self.assertEqual([], record["lots"])
        self.assertEqual(0.0, record["unrealized_pnl_usdt"])
        self.assertLess(record["total_net_pnl_usdt"], 0.0)
        self.assertGreater(record["fees_paid_usdt"], 0.0)
        self.assertEqual([], validate_record(record))
        close_event = next(event for event in reversed(self.events) if event["event_type"] == "record_closed")
        self.assertAlmostEqual(record["total_net_pnl_usdt"], close_event["final_total_net_pnl_usdt"])

    def test_funding_sign_uses_net_position(self):
        record = self.build()
        record["lots"] = [{"lot_id": "long", "side": "LONG", "quantity": 2.0, "entry_price": 100.0,
                           "entry_fill_id": "f"}]
        apply_funding(record, 0.001, 100.0, NOW + 1000, self.emit)
        self.assertAlmostEqual(-0.2, record["funding_pnl_usdt"])
        record["lots"] = [{"lot_id": "short", "side": "SHORT", "quantity": 2.0, "entry_price": 100.0,
                           "entry_fill_id": "f2"}]
        apply_funding(record, 0.001, 100.0, NOW + 2000, self.emit)
        self.assertAlmostEqual(0.0, record["funding_pnl_usdt"])

    def test_two_hard_blocked_epochs_force_mark_to_market_close(self):
        state = new_state()
        record = self.build()
        state["active"].append(record)
        blocked = candidate()
        blocked["grid_eligible"] = False
        blocked["reason"] = "atr_explosive_8.2pct"
        document = candidates_doc(blocked)
        sync_candidate_status(state, document, NOW + 1000, config(), self.emit)
        self.assertEqual("active", record["status"])
        sync_candidate_status(state, document, NOW + 2000, config(), self.emit)
        self.assertEqual("closed", record["status"])
        self.assertEqual("candidate_policy:atr_explosive_8.2pct", record["close_reason"])
        self.assertEqual([], validate_record(record))

    def test_gap_is_visible_and_snapshot_invariants_are_clean(self):
        state = new_state()
        record = self.build()
        state["active"].append(record)
        process_trade(record, {
            "t": 10, "p": "96", "q": "1", "T": NOW + 1000, "E": NOW + 1000,
            "m": False,
        }, config(), self.emit)
        process_trade(record, {
            "t": 12, "p": "96", "q": "1", "T": NOW + 2000, "E": NOW + 2000,
            "m": False,
        }, config(), self.emit)
        self.assertEqual("degraded_gap", record["data_quality"])
        self.assertTrue(any(event["event_type"] == "trade_gap" for event in self.events))
        snapshot = performance_snapshot(state, NOW + 3000)
        self.assertEqual([], snapshot["invariant_errors"])

    def test_record_gap_degradation_is_aggregated_into_read_model_quality(self):
        state = new_state()
        healthy = self.build()
        degraded = self.build()
        degraded["symbol"] = "GAPUSDT"
        degraded["data_quality"] = "degraded_unrecovered_gap"
        degraded["gap_count"] = 2
        state["active"] = [healthy, degraded]
        state["data_quality"] = {
            "status": "ok_trade_ws_mark_rest",
            "transport_status": "ok_trade_ws_mark_rest",
            "gap_count": 0,
        }
        quality = summarize_data_quality(state)
        self.assertEqual("degraded_record_gaps", quality["status"])
        self.assertEqual(["GAPUSDT"], quality["degraded_symbols"])
        self.assertEqual(2, quality["record_gap_count"])


if __name__ == "__main__":
    unittest.main()
