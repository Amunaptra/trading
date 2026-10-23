from unittest import TestCase
from tools.capture_successor_context_arrival import classify


class ContextArrivalTests(TestCase):
    def test_late_raw_hour_is_not_software_readiness_failure(self):
        self.assertEqual(classify(True,1000,1001),'WAIT_CONTEXT_RAW_HOUR_ARRIVED_LATER')

    def test_raw_presence_does_not_claim_full_1600_bar_context(self):
        self.assertEqual(classify(True,1000,999),'WAIT_CONTEXT_RAW_HOUR_PRESENT_FULL_READINESS_UNKNOWN')
        self.assertEqual(classify(True,1000,1000),'WAIT_CONTEXT_RAW_HOUR_PRESENT_FULL_READINESS_UNKNOWN')

    def test_missing_cache_row_does_not_prove_historical_absence(self):
        self.assertEqual(classify(True,1000,None),'RAW_LATEST_HOUR_NOT_IN_CURRENT_CACHE')

    def test_nonwait_late_row_kept_as_contradiction_for_investigation(self):
        self.assertEqual(classify(False,1000,1001),'NONWAIT_RAW_HOUR_ARRIVED_LATER_REQUIRES_INVESTIGATION')
