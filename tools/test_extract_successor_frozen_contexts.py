import copy
import unittest

from tools.extract_successor_frozen_contexts import select_context


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(side='long', pattern=dict(as_of_ms=100, regime_context={'confidence': .5}))
        self.context = dict(receipt_cutoff_ms=90, structures=dict(long=dict(
            regime={'confidence': .5}, movement={'impulse_age_bars': 2}, source_bridge={'as_of_ms': 90})))

    def test_late_restart_cannot_replace_causal_context(self):
        late = copy.deepcopy(self.context)
        late['receipt_cutoff_ms'] = 101
        selected, conflict, count = select_context([late, self.context], self.row)
        self.assertEqual(90, selected['receipt_cutoff_ms'])
        self.assertFalse(conflict)
        self.assertEqual(1, count)

    def test_metadata_refresh_is_not_semantic_conflict(self):
        refresh = copy.deepcopy(self.context)
        refresh['receipt_cutoff_ms'] = 95
        refresh['structures']['long']['source_bridge']['as_of_ms'] = 95
        self.assertFalse(select_context([refresh, self.context], self.row)[1])

    def test_semantic_conflict_remains_explicit(self):
        altered = copy.deepcopy(self.context)
        altered['structures']['long']['movement']['impulse_age_bars'] = 3
        self.assertTrue(select_context([altered, self.context], self.row)[1])

    def test_missing_or_wrong_regime_not_inferred(self):
        self.row['pattern']['regime_context'] = {'confidence': .1}
        self.assertEqual((None, False, 0), select_context([self.context], self.row))


if __name__ == '__main__':
    unittest.main()
