import unittest

from research_lab.alpha_program_v1.cpc_portfolio_plan import build_allocation_plan


POLICY = {
    "schema_version": "CPCPortfolioRiskApprovalCardV2",
    "approval_ref": "operator-test", "target_risk_usdt": "1.5",
    "max_positions": 8, "total_risk_usdt": "9",
    "max_direction_risk_usdt": "6",
    "max_correlation_cluster_positions": 2,
    "max_correlation_cluster_risk_usdt": "3",
    "correlation_threshold_abs": 0.8,
}


def pool():
    return {
        "version": "CPCDemoPortfolioDecisionV2", "status": "CANDIDATE_POOL",
        "snapshot_id": "snapshot", "decision_time": 100,
        "candidates": [
            {"candidate_id": "a", "symbol": "AUSDT", "side": "long", "pool_rank": 1},
            {"candidate_id": "b", "symbol": "BUSDT", "side": "short", "pool_rank": 2},
            {"candidate_id": "c", "symbol": "CUSDT", "side": "long", "pool_rank": 3},
        ],
    }


def correlations():
    return {
        "schema_version": "CPCPortfolioCorrelationEvidenceV1",
        "snapshot_id": "snapshot", "decision_time": 100, "evidence_id": "corr",
        "pairs": {"AUSDT|BUSDT": 0.1, "AUSDT|CUSDT": 0.2,
                  "BUSDT|CUSDT": 0.3},
    }


class CPCPortfolioPlanTests(unittest.TestCase):
    def test_builds_multi_candidate_non_executable_plan(self):
        result = build_allocation_plan(
            pool=pool(), correlations=correlations(), active_positions=[], policy=POLICY)
        self.assertEqual("ALLOCATION_READY", result["status"])
        self.assertFalse(result["executable"])
        self.assertEqual(3, len(result["allocation"]["accepted"]))
        self.assertTrue(result["allocation_plan_id"])

    def test_snapshot_mismatch_fails_closed(self):
        bad = {**correlations(), "snapshot_id": "other"}
        result = build_allocation_plan(
            pool=pool(), correlations=bad, active_positions=[], policy=POLICY)
        self.assertEqual("REJECTED", result["status"])

    def test_active_exposure_consumes_capacity(self):
        active = [{"symbol": "XUSDT", "side": "long", "risk_usdt": "7.5"}]
        corr = correlations()
        corr["pairs"].update({"AUSDT|XUSDT": 0.1, "BUSDT|XUSDT": 0.1,
                              "CUSDT|XUSDT": 0.1})
        result = build_allocation_plan(
            pool=pool(), correlations=corr, active_positions=active, policy=POLICY)
        self.assertEqual(1, len(result["allocation"]["accepted"]))
        self.assertEqual(2, len(result["allocation"]["rejected"]))


if __name__ == "__main__":
    unittest.main()
