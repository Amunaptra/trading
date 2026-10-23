import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.cpc_acceptance import (
    ReservationLedger, estimate_cost_acceptance,
)


class CostAcceptanceTests(unittest.TestCase):
    def inputs(self):
        return dict(
            draft_id="draft-1", candidate_id="candidate-1",
            geometry={"draft_id": "draft-1", "candidate_id": "candidate-1",
                      "symbol": "BTCUSDT", "entry_anchor": "100", "stop": "99", "quantity": "1"},
            commission={"execution_environment": "binance_futures_demo", "symbol": "BTCUSDT",
                        "taker_rate": "0.0004", "source_ref": "account-commission:BTCUSDT",
                        "observed_at_ms": 9_900},
            quote={"execution_environment": "binance_futures_demo", "symbol": "BTCUSDT",
                   "best_bid": "99.99", "best_ask": "100.01", "observed_at_ms": 9_950},
            max_cost_r="0.25", adverse_slippage_band_bp="5", max_demo_spread_bp="20",
            now_ms=10_000,
            max_quote_age_ms=2_000,
            max_commission_age_ms=86_400_000,
        )

    def test_estimate_is_bounded_and_bound_to_content(self):
        result = estimate_cost_acceptance(**self.inputs())
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertTrue(result["reference"].startswith("cpc-cost:"))
        self.assertEqual(result["estimate"]["label"], "ESTIMATED_NOT_REALIZED")
        self.assertEqual(result["estimate"]["estimated_total_cost_usdt"], "0.2")
        self.assertEqual(result["estimate"]["estimated_cost_r"], "0.2")

    def test_missing_actual_commission_evidence_rejects(self):
        args = self.inputs()
        del args["commission"]["source_ref"]
        result = estimate_cost_acceptance(**args)
        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(result["reason"], "commission_source_ref_missing")

    def test_stale_quote_and_cost_above_cap_reject(self):
        args = self.inputs()
        args["quote"]["observed_at_ms"] = 1
        self.assertEqual(estimate_cost_acceptance(**args)["reason"], "quote_not_current")
        args = self.inputs()
        args["max_cost_r"] = "0.1"
        self.assertEqual(estimate_cost_acceptance(**args)["reason"], "estimated_cost_exceeds_max_cost_r")

    def test_demo_spread_cap_is_inclusive_and_independent_of_stop_risk(self):
        args = self.inputs()
        args["geometry"]["stop"] = "98"
        args["quote"].update(best_bid="99.9", best_ask="100.1")
        self.assertEqual(estimate_cost_acceptance(**args)["status"], "ACCEPTED")
        args["quote"].update(best_bid="99.89", best_ask="100.11")
        result = estimate_cost_acceptance(**args)
        self.assertEqual(result["reason"], "demo_spread_exceeds_maximum")
        self.assertGreater(float(result["estimate"]["measured_demo_spread_bp"]), 20)

    def test_commission_is_symbol_venue_and_freshness_bound(self):
        args = self.inputs()
        args["commission"]["symbol"] = "ETHUSDT"
        self.assertEqual(estimate_cost_acceptance(**args)["reason"], "commission_symbol_mismatch")
        args = self.inputs()
        args["commission"]["execution_environment"] = "binance_mainnet"
        self.assertEqual(estimate_cost_acceptance(**args)["reason"], "commission_not_demo")
        args = self.inputs()
        args["commission"]["observed_at_ms"] = 1
        args["max_commission_age_ms"] = 100
        self.assertEqual(estimate_cost_acceptance(**args)["reason"], "commission_not_current")


class ReservationLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "reservations.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def reserve(self, ledger, candidate="candidate-1", geometry="hash-1", risk="1"):
        return ledger.reserve(draft_id="draft-1", candidate_id=candidate,
                              geometry_hash=geometry, risk_usdt=risk,
                              max_positions=2, total_risk_usdt="2", accepted_at_ms=10_000)

    def test_restart_and_exact_duplicate_are_idempotent(self):
        first = self.reserve(ReservationLedger(self.path))
        second = self.reserve(ReservationLedger(self.path))
        self.assertEqual(first["status"], "ACCEPTED")
        self.assertEqual(first["reference"], second["reference"])
        self.assertEqual(second["state"], "RESERVED")

    def test_candidate_content_conflict_rejects(self):
        ledger = ReservationLedger(self.path)
        self.reserve(ledger)
        result = self.reserve(ledger, geometry="different")
        self.assertEqual(result["reason"], "candidate_reservation_conflict")

    def test_position_and_total_risk_caps_include_unknown(self):
        ledger = ReservationLedger(self.path)
        first = self.reserve(ledger, risk="1.5")
        ledger.transition(reference=first["reference"], draft_id="draft-1",
                          candidate_id="candidate-1", to_state="UNKNOWN", at_ms=10_001)
        result = self.reserve(ledger, candidate="candidate-2", geometry="hash-2", risk="1")
        self.assertEqual(result["reason"], "total_risk_usdt_exceeded")

    def test_release_before_submission_and_reconciled_release_after(self):
        ledger = ReservationLedger(self.path)
        pre = self.reserve(ledger)
        released = ledger.transition(reference=pre["reference"], draft_id="draft-1",
                                     candidate_id="candidate-1", to_state="RELEASED", at_ms=10_001)
        self.assertEqual(released["state"], "RELEASED")
        repeated = self.reserve(ledger)
        self.assertEqual(repeated["status"], "REJECTED")
        self.assertEqual(repeated["reason"], "candidate_already_released")

        submitted = self.reserve(ledger, candidate="candidate-2", geometry="hash-2")
        ledger.transition(reference=submitted["reference"], draft_id="draft-1",
                          candidate_id="candidate-2", to_state="SUBMITTING", at_ms=10_002)
        with self.assertRaisesRegex(ValueError, "successful_exchange_reconciliation_required"):
            ledger.transition(reference=submitted["reference"], draft_id="draft-1",
                              candidate_id="candidate-2", to_state="RELEASED", at_ms=10_003)
        released = ledger.transition(
            reference=submitted["reference"], draft_id="draft-1", candidate_id="candidate-2",
            to_state="RELEASED", at_ms=10_004,
            reconciliation={"status": "SUCCESS", "reference": "exchange-reconcile:1",
                            "observed_at_ms": 10_004, "candidate_id": "candidate-2",
                            "has_open_exposure": False})
        self.assertEqual(released["state"], "RELEASED")

    def test_submitting_duplicate_is_not_fresh_accepted_evidence(self):
        ledger = ReservationLedger(self.path)
        row = self.reserve(ledger)
        ledger.transition(reference=row["reference"], draft_id="draft-1",
                          candidate_id="candidate-1", to_state="SUBMITTING", at_ms=10_010)
        repeated = self.reserve(ledger)
        self.assertEqual(repeated["status"], "REJECTED")
        self.assertEqual(repeated["reason"], "reservation_not_submittable")

    def test_transition_time_and_reconciliation_proof_are_monotonic(self):
        ledger = ReservationLedger(self.path)
        row = self.reserve(ledger)
        ledger.transition(reference=row["reference"], draft_id="draft-1",
                          candidate_id="candidate-1", to_state="SUBMITTING", at_ms=10_010)
        with self.assertRaisesRegex(ValueError, "transition_time_not_monotonic"):
            ledger.transition(reference=row["reference"], draft_id="draft-1",
                              candidate_id="candidate-1", to_state="UNKNOWN", at_ms=10_009)
        with self.assertRaisesRegex(ValueError, "reconciliation_evidence_mismatch"):
            ledger.transition(
                reference=row["reference"], draft_id="draft-1", candidate_id="candidate-1",
                to_state="RELEASED", at_ms=10_020,
                reconciliation={"status": "SUCCESS", "reference": "stale-flat-proof",
                                "observed_at_ms": 10_005, "candidate_id": "candidate-1",
                                "has_open_exposure": False})

    def test_transition_checks_ownership(self):
        ledger = ReservationLedger(self.path)
        row = self.reserve(ledger)
        with self.assertRaisesRegex(ValueError, "reservation_ownership_mismatch"):
            ledger.transition(reference=row["reference"], draft_id="wrong",
                              candidate_id="candidate-1", to_state="SUBMITTING", at_ms=10_001)

    def test_accepted_selection_is_durable_and_idempotent(self):
        ledger = ReservationLedger(self.path)
        reservation = self.reserve(ledger)
        first = ledger.accept_selection(
            candidate_id="candidate-1", symbol="btcusdt", decision_time_ms=9_000,
            accepted_at_ms=10_000, reservation_reference=reservation["reference"])
        replay = ReservationLedger(self.path).accept_selection(
            candidate_id="candidate-1", symbol="BTCUSDT", decision_time_ms=9_000,
            accepted_at_ms=10_001, reservation_reference=reservation["reference"])
        self.assertEqual(first["candidate_id"], replay["candidate_id"])
        self.assertEqual({"BTCUSDT": 9_000}, ledger.last_selected())

    def test_selection_requires_owned_active_reservation(self):
        ledger = ReservationLedger(self.path)
        reservation = self.reserve(ledger)
        ledger.transition(reference=reservation["reference"], draft_id="draft-1",
                          candidate_id="candidate-1", to_state="RELEASED", at_ms=10_001)
        with self.assertRaisesRegex(ValueError, "selection_reservation_not_active"):
            ledger.accept_selection(
                candidate_id="candidate-1", symbol="BTCUSDT", decision_time_ms=9_000,
                accepted_at_ms=10_002, reservation_reference=reservation["reference"])

    def test_active_reservations_expose_recovery_symbol(self):
        ledger = ReservationLedger(self.path)
        reservation = self.reserve(ledger)
        ledger.accept_selection(
            candidate_id="candidate-1", symbol="BTCUSDT", decision_time_ms=9_000,
            accepted_at_ms=10_000, reservation_reference=reservation["reference"])
        active = ledger.active_reservations()
        self.assertEqual(("BTCUSDT", "RESERVED"), (active[0]["symbol"], active[0]["state"]))


if __name__ == "__main__":
    unittest.main()
