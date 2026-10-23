import unittest

from research_lab.alpha_program_v1.cpc_portfolio_allocator import allocate_portfolio


POLICY = {
    "max_positions": 8,
    "total_risk_usdt": "9",
    "max_direction_risk_usdt": "6",
    "max_correlation_cluster_positions": 2,
    "max_correlation_cluster_risk_usdt": "3",
    "correlation_threshold_abs": 0.80,
}


def candidate(symbol, side="long", risk="1.5", score=0.9):
    return {"symbol": symbol, "side": side, "risk_usdt": risk,
            "selector_score": score}


class CPCPortfolioAllocatorTests(unittest.TestCase):
    def test_multiple_candidates_can_be_allocated(self):
        rows = [candidate("AUSDT"), candidate("BUSDT", "short"), candidate("CUSDT")]
        corr = {"AUSDT|BUSDT": 0.2, "AUSDT|CUSDT": 0.3, "BUSDT|CUSDT": -0.1}
        result = allocate_portfolio(candidates=rows, active_positions=[],
                                    policy=POLICY, correlations=corr)
        self.assertEqual("ALLOCATED", result["status"])
        self.assertEqual(3, len(result["accepted"]))

    def test_direction_budget_is_enforced(self):
        rows = [candidate(f"S{i}USDT") for i in range(5)]
        corr = {_key(left["symbol"], right["symbol"]): 0.1
                for index, left in enumerate(rows) for right in rows[index + 1:]}
        result = allocate_portfolio(candidates=rows, active_positions=[],
                                    policy=POLICY, correlations=corr)
        self.assertEqual(4, len(result["accepted"]))
        self.assertEqual("direction_risk_usdt_exceeded", result["rejected"][0]["allocation_reason"])

    def test_correlation_cluster_and_missing_evidence_fail_closed(self):
        rows = [candidate("AUSDT"), candidate("BUSDT"), candidate("CUSDT")]
        result = allocate_portfolio(
            candidates=rows, active_positions=[], policy=POLICY,
            correlations={"AUSDT|BUSDT": 0.9, "AUSDT|CUSDT": 0.9, "BUSDT|CUSDT": 0.9})
        self.assertEqual(2, len(result["accepted"]))
        self.assertEqual("correlation_cluster_positions_exceeded",
                         result["rejected"][0]["allocation_reason"])
        missing = allocate_portfolio(candidates=rows[:2], active_positions=[],
                                     policy=POLICY, correlations={})
        self.assertEqual(1, len(missing["accepted"]))
        self.assertEqual("correlation_evidence_missing", missing["rejected"][0]["allocation_reason"])

    def test_existing_positions_consume_capacity_and_duplicate_symbol_rejects(self):
        active = [candidate("AUSDT", risk="1.5")]
        result = allocate_portfolio(
            candidates=[candidate("AUSDT"), candidate("BUSDT", "short")],
            active_positions=active, policy=POLICY,
            correlations={"AUSDT|BUSDT": 0.1})
        self.assertEqual(["BUSDT"], [row["symbol"] for row in result["accepted"]])
        self.assertEqual("symbol_already_exposed", result["rejected"][0]["allocation_reason"])

    def test_correlation_clusters_are_transitive(self):
        policy = {**POLICY, "max_correlation_cluster_positions": 2,
                  "max_correlation_cluster_risk_usdt": "9"}
        rows = [candidate("AUSDT"), candidate("BUSDT"), candidate("CUSDT")]
        result = allocate_portfolio(
            candidates=rows, active_positions=[], policy=policy,
            correlations={"AUSDT|BUSDT": 0.9, "AUSDT|CUSDT": 0.1,
                          "BUSDT|CUSDT": 0.9})
        self.assertEqual(["AUSDT", "BUSDT"],
                         [row["symbol"] for row in result["accepted"]])
        self.assertEqual("correlation_cluster_positions_exceeded",
                         result["rejected"][0]["allocation_reason"])

    def test_invalid_active_portfolio_fails_closed(self):
        result = allocate_portfolio(
            candidates=[candidate("BUSDT")],
            active_positions=[{"symbol": "AUSDT", "side": "long", "risk_usdt": None}],
            policy=POLICY, correlations={"AUSDT|BUSDT": 0.1})
        self.assertEqual("REJECTED", result["status"])
        self.assertEqual("active_portfolio_invalid", result["reason"])


def _key(left, right):
    return "|".join(sorted((left, right)))


if __name__ == "__main__":
    unittest.main()
