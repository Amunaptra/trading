import copy
import random
import unittest

from research_lab.alpha_program_v1.cpc_demo_decision import COOLDOWN_MS
from research_lab.alpha_program_v1.cpc_portfolio_decision import decide_candidate_pool
from research_lab.alpha_program_v1.tests.test_cpc_demo_decision import TIME, eligible, fixture


class CPCPortfolioDecisionTests(unittest.TestCase):
    def test_all_eligible_symbols_are_ranked_not_only_top1(self):
        snapshot = fixture()
        eligible(snapshot["rows"][0], 0.9)
        eligible(snapshot["rows"][1], 0.85)
        eligible(snapshot["rows"][2], 0.8)
        result = decide_candidate_pool(snapshot, decision_time=TIME, last_selected={})
        self.assertEqual("CANDIDATE_POOL", result["status"])
        self.assertEqual(3, len(result["candidates"]))
        self.assertEqual([1, 2, 3], [row["pool_rank"] for row in result["candidates"]])

    def test_cooldown_removes_only_that_symbol(self):
        snapshot = fixture()
        first = eligible(snapshot["rows"][0], 0.9)["symbol"]
        second = eligible(snapshot["rows"][1], 0.8)["symbol"]
        result = decide_candidate_pool(
            snapshot, decision_time=TIME,
            last_selected={first: TIME - COOLDOWN_MS + 1})
        self.assertEqual([second], [row["symbol"] for row in result["candidates"]])
        self.assertEqual(1, result["counts"]["cooldown"])

    def test_bad_atr_removes_only_affected_symbol(self):
        snapshot = fixture()
        eligible(snapshot["rows"][0], 0.9)["atr14"] = 0
        second = eligible(snapshot["rows"][1], 0.8)["symbol"]
        result = decide_candidate_pool(snapshot, decision_time=TIME, last_selected={})
        self.assertEqual([second], [row["symbol"] for row in result["candidates"]])

    def test_deterministic_under_input_permutation_and_no_mutation(self):
        snapshot = fixture()
        eligible(snapshot["rows"][0], 0.9)
        eligible(snapshot["rows"][1], 0.8)
        before = copy.deepcopy(snapshot)
        expected = decide_candidate_pool(snapshot, decision_time=TIME, last_selected={})
        self.assertEqual(before, snapshot)
        random.Random(9).shuffle(snapshot["rows"])
        actual = decide_candidate_pool(snapshot, decision_time=TIME, last_selected={})
        self.assertEqual(expected["candidates"], actual["candidates"])


if __name__ == "__main__":
    unittest.main()
