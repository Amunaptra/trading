import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_lab.alpha_program_v1.cpc_acceptance import ReservationLedger
from research_lab.alpha_program_v1.cpc_queue import produce_cpc_queue_document
from research_lab.alpha_program_v1.tests.test_cpc_demo_decision import TIME, eligible, fixture
from research_lab.alpha_program_v1.tests.test_cpc_execution_contract import card


def inputs(path):
    snapshot = fixture()
    snapshot.update(decision_time=TIME, runtime_authority="NONE")
    row = eligible(snapshot["rows"][0])
    row["close"] = 100.0
    symbol = row["symbol"]
    policy = {**card(), "automatic_execution_enabled": True,
              "entry_execution_model": "bounded_marketable_ioc",
              "max_entry_adverse_band_bp": "5", "max_demo_spread_bp": "20",
              "max_quote_age_ms": 2_000,
              "max_commission_age_ms": 86_400_000}
    # This fixture needs enough cost headroom; the cap remains explicit policy.
    policy["max_cost_r"] = "0.2"
    return dict(
        feature_snapshot=snapshot,
        quote={"symbol": symbol, "execution_environment": "binance_futures_demo",
               "public_environment": "binance_usdm_public", "public_price": "100",
               "best_bid": "100", "best_ask": "100",
               "public_observed_at_ms": TIME + 1_000, "demo_observed_at_ms": TIME + 1_000,
               "observed_at_ms": TIME + 1_000},
        commission={"symbol": symbol, "execution_environment": "binance_futures_demo",
                    "taker_rate": "0.0004", "source_ref": "actual-account-rate:fixture",
                    "observed_at_ms": TIME + 500},
        symbol_rules={"symbol": symbol, "tick_size": "0.01", "step_size": "0.001",
                      "min_qty": "0.001", "max_qty": "100", "min_notional": "1"},
        approved_policy=policy, reservation_ledger=ReservationLedger(path),
        now_ms=TIME + 1_000, last_selected={}, enabled=True)


class CPCQueueProducerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "reservations.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def test_real_chain_produces_registered_ready_document(self):
        args = inputs(self.path)
        snapshot = args["feature_snapshot"]
        result = produce_cpc_queue_document(**args)
        self.assertEqual(result["status"], "READY")
        document = result["queue_document"]
        self.assertEqual(document["runtime_authority"], "NONE")
        self.assertEqual(snapshot["runtime_authority"], "NONE")
        self.assertEqual(document["execution_authority"], "CPC_DEMO_ADAPTER")
        self.assertEqual(document["registered_plan"]["entry_execution_model"],
                         "bounded_marketable_ioc")
        self.assertTrue(document["registered_plan"]["tradeable"])
        self.assertEqual(document["evidence"]["cost_acceptance"]["status"], "ACCEPTED")
        self.assertEqual(document["evidence"]["portfolio_reservation"]["status"], "ACCEPTED")
        self.assertTrue(document["registered_plan"]["portfolio_reservation_reference"].startswith(
            "cpc-reservation:"))

    def test_both_explicit_enablement_flags_are_required(self):
        args = inputs(self.path)
        args["enabled"] = False
        result = produce_cpc_queue_document(**args)
        self.assertEqual((result["status"], result["failed_step"]), ("REJECTED", "authorization"))
        args = inputs(self.path)
        args["approved_policy"]["automatic_execution_enabled"] = False
        self.assertEqual(produce_cpc_queue_document(**args)["failed_step"], "authorization")

    def test_natural_decision_not_caller_diagnostic_candidate(self):
        args = inputs(self.path)
        # A forged diagnostic selection is ignored; decide() sees no eligible symbol.
        args["feature_snapshot"]["diagnostic_candidate"] = {"symbol": "FAKEUSDT"}
        for name in ("multi_horizon_momentum_rank", "relative_btc_12_rank",
                     "relative_universe_12_rank"):
            args["feature_snapshot"]["rows"][0][name] = 0.0
        result = produce_cpc_queue_document(**args)
        self.assertEqual((result["status"], result["failed_step"]), ("REJECTED", "decision"))

    def test_actual_commission_failure_stops_before_reservation(self):
        args = inputs(self.path)
        args["commission"]["source_ref"] = ""
        result = produce_cpc_queue_document(**args)
        self.assertEqual(result["failed_step"], "cost_acceptance")
        args = inputs(self.path)
        args["commission"]["source_ref"] = "actual-account-rate:fixed"
        self.assertEqual(produce_cpc_queue_document(**args)["status"], "READY")

    def test_cooldown_and_stale_quote_report_actual_failed_step(self):
        args = inputs(self.path)
        symbol = args["feature_snapshot"]["rows"][0]["symbol"]
        args["last_selected"] = {symbol: TIME}
        self.assertEqual(produce_cpc_queue_document(**args)["failed_step"], "decision")
        args = inputs(self.path)
        args["quote"]["demo_observed_at_ms"] = TIME - 10_000
        self.assertEqual(produce_cpc_queue_document(**args)["failed_step"], "geometry")

    def test_registration_failure_releases_only_reserved_capacity(self):
        args = inputs(self.path)
        ledger = args["reservation_ledger"]
        with patch("research_lab.alpha_program_v1.cpc_queue.register_cpc_v4_source_plan",
                   return_value=(None, ["forced_registration_failure"])):
            result = produce_cpc_queue_document(**args)
        self.assertEqual(result["failed_step"], "v4_registration")
        # Same terminal candidate cannot be reserved/executed again.
        repeated = produce_cpc_queue_document(**inputs(self.path))
        self.assertEqual(repeated["failed_step"], "portfolio_reservation")
        self.assertIn("candidate_already_released", repeated["reasons"])
        self.assertIsNotNone(ledger)


if __name__ == "__main__":
    unittest.main()
