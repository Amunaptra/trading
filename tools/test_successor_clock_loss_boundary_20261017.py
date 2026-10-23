"""Accounting/identity tests, not an economic validation of an entry policy."""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import unittest
from tools.analyze_successor_clock_loss_boundary_20261017 import partition


class ClockLossBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.capture=json.loads(Path('data_lake/research/successor_claim_quote_age_20261017_v1/capture.json').read_bytes())
        cls.snapshot=json.loads(Path('data_lake/research/successor_funding_loss_join_20261017_v1/closures_snapshot.json').read_bytes())

    def test_complete_partition_cash_and_outcomes(self):
        before=deepcopy(self.capture)
        out=partition(self.capture,self.snapshot)
        self.assertEqual(out['full']['count'],357)
        groups=out['groups']
        self.assertEqual(sum(g['count'] for g in groups.values()),357)
        self.assertEqual(sum(Decimal(g['net_excluding_funding']) for g in groups.values()),
                         Decimal(out['full']['net_excluding_funding']))
        self.assertEqual(len({cid for g in groups.values() for cid in g['candidate_ids']}),357)
        self.assertEqual(before,self.capture)

    def test_unknown_is_not_fresh_or_expired(self):
        out=partition(self.capture,self.snapshot)
        self.assertEqual(out['groups']['UNKNOWN_LEGACY_CLOCK']['count'],18)
        self.assertEqual(out['actual_post_age'],'NOT_ARCHIVED')
        self.assertEqual(out['forward_repair_effect'],'NOT_ESTIMATED')

    def test_corrupt_cash_rejected(self):
        snapshot=deepcopy(self.snapshot)
        snapshot['new_rows'][0]['commission_usdt']='12345'
        with self.assertRaisesRegex(ValueError,'canonical_cash_identity'):
            partition(self.capture,snapshot)

    def test_duplicate_owner_rejected(self):
        capture=deepcopy(self.capture)
        capture['rows'][1]=deepcopy(capture['rows'][0])
        with self.assertRaisesRegex(ValueError,'complete_unique_cohort'):
            partition(capture,self.snapshot)


if __name__=='__main__':
    unittest.main()
