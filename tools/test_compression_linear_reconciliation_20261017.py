from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import unittest
from tools.reconcile_compression_linear_return_20261017 import reconcile


class FrozenCorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=json.loads(Path('research_lab/reports/compression_reclaim_v1_exploratory_20260802.json').read_bytes())

    def test_whole_frozen_population_conserved_no_improvement_mined(self):
        before=deepcopy(self.source)
        result=reconcile(self.source)
        self.assertEqual(len(result['rows']),3*(796+309+243))
        self.assertEqual(len(result['groups']),9)
        for group in result['groups'].values():
            self.assertLessEqual(Decimal(group['corrected_mean_net_pct']),
                                 Decimal(group['legacy_mean_net_pct'])+Decimal('1e-12'))
        self.assertEqual(self.source,before)
        self.assertFalse(result['path_selection_replayed'])
        self.assertFalse(result['strategy_reopened'])

    def test_corrupt_geometry_return_refused(self):
        source=deepcopy(self.source)
        source['splits']['audit']['events'][0]['stop']*=1.01
        with self.assertRaisesRegex(ValueError,'original_geometry_and_return_mismatch'):
            reconcile(source)


if __name__=='__main__':unittest.main()
