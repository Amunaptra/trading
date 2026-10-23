import unittest
from tools.inventory_successor_native_selection import Inventory,identity
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity

class SelectionTests(unittest.TestCase):
    def event(self):
        return dict(kind='PATTERN_EVALUATION',symbol='BTCUSDT',close_time=299999,recorded_at_ms=300002,
                    results={'long':dict(status='WAIT_GEOMETRY',pattern_observed=True,work_close_time=299999)},market_admission='NO_STRUCTURALLY_ADMISSIBLE_WINDOW')
    def test_exact_native_identity(self):
        self.assertEqual(identity('BTCUSDT','short',299999),candidate_identity('BTCUSDT','short',299999))
    def test_wait_controls_retained_and_deduplicated(self):
        x=Inventory();x.visit(self.event());x.visit(self.event());r=x.export()
        self.assertEqual(len(r['patterns']),1);self.assertEqual(r['same_evaluation_duplicates'],1)
        self.assertEqual(r['pattern_observed_counts'],{'long_WAIT_GEOMETRY':1})
    def test_changed_evaluation_not_silently_selected(self):
        x=Inventory();x.visit(self.event());e=self.event();e['results']['long']['status']='ENTRY_WINDOW_OBSERVED'
        with self.assertRaisesRegex(ValueError,'changed_evaluation'):x.visit(e)
    def test_clock_filter_does_not_change_event_denominator(self):
        x=Inventory({599999});x.visit(self.event());r=x.export()
        self.assertEqual(r['patterns'],[])
        self.assertEqual(r['event_counts'],{'PATTERN_EVALUATION':1})

if __name__=='__main__':unittest.main()
