import unittest

from research_lab.alpha_program_v1.cpc_portfolio_ownership import project_owned_positions


def reservation(state="OPEN"):
    return {"candidate_id": "candidate", "reference": "reserve",
            "state": state, "risk_usdt": "1.5"}


def artifact():
    return {
        "candidate": {"candidate_id": "candidate"},
        "execution_plan": {"execution_id": "execution", "plan_hash": "plan",
                           "symbol": "AUSDT", "side": "long"},
        "protection_plan": {
            "execution_id": "execution", "execution_plan_hash": "plan",
            "stop_request": {"newClientOrderId": "sl"},
            "target_request": {"newClientOrderId": "tp"},
        },
    }


class CPCPortfolioOwnershipTests(unittest.TestCase):
    def test_projects_exact_guard_claim(self):
        result = project_owned_positions(
            active_reservations=[reservation()],
            artifacts_by_candidate={"candidate": artifact()})
        self.assertEqual("READY", result["status"])
        self.assertEqual(["sl", "tp"], result["claims"][0]["protection_client_ids"])

    def test_missing_artifact_or_non_open_state_fails_closed(self):
        missing = project_owned_positions(
            active_reservations=[reservation()], artifacts_by_candidate={})
        self.assertEqual("UNAVAILABLE", missing["status"])
        pending = project_owned_positions(
            active_reservations=[reservation("SUBMITTING")],
            artifacts_by_candidate={"candidate": artifact()})
        self.assertEqual("reservation_not_protected_open", pending["errors"][0]["reason"])

    def test_mismatched_protection_identity_fails_closed(self):
        bad = artifact()
        bad["protection_plan"]["execution_plan_hash"] = "other"
        result = project_owned_positions(
            active_reservations=[reservation()],
            artifacts_by_candidate={"candidate": bad})
        self.assertEqual("artifact_identity_or_protection_invalid",
                         result["errors"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
