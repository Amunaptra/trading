"""Legacy invariants retained; the old wick-only admission test is replaced."""
import unittest
from research_lab.cpc_successor_v1.tests import test_entry_window_v2 as legacy
from tools.test_successor_semantic_planner import staged_builder,CANDIDATE_POLICY


def load_tests(loader,tests,pattern):
    class CandidateLegacyTests(legacy.EntryWindowV2Tests):
        def setUp(self):
            self.original=legacy.build_entry_window
            self.original_policy=legacy.POLICY
            legacy.build_entry_window=staged_builder()
            legacy.POLICY=CANDIDATE_POLICY
        def tearDown(self):
            legacy.build_entry_window=self.original
            legacy.POLICY=self.original_policy
    # Deliberately changed contract, replaced by explicit semantic tests, not
    # silently skipped. All OTHER legacy admission invariants still execute.
    methods=[m for m in loader.getTestCaseNames(CandidateLegacyTests)
        if m!='test_current_wick_retest_and_closed_reclaim']
    return unittest.TestSuite(CandidateLegacyTests(m) for m in methods)

if __name__=='__main__':unittest.main()
