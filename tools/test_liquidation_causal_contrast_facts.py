import unittest
from tools.build_liquidation_causal_contrast_facts import coverage_bound,amount_known,tail_rank,oi_group


class ContrastFactTests(unittest.TestCase):
    def test_coverage_publication_not_interval_end(self):
        self.assertEqual(coverage_bound([(0,500,700),(500,1000,1200)],0,1000),1200)

    def test_gap_is_unknown(self):
        self.assertIsNone(coverage_bound([(0,500,700),(501,1000,1200)],0,1000))

    def test_later_redundant_proof_does_not_erase_old_availability(self):
        self.assertEqual(coverage_bound([(0,1000,1100),(0,1000,9999)],0,1000),1100)

    def test_future_event_not_in_asof_amount(self):
        self.assertEqual(amount_known([100,300],[5.,15.],200),5.)

    def test_missing_history_not_synthetic_zero(self):
        self.assertIsNone(tail_rank([],1))
        self.assertEqual(tail_rank([0,1],1),1.)

    def test_quantity_not_relabelled_from_value(self):
        self.assertEqual(oi_group(dict(quantity=100,value=1000),dict(quantity=101,value=900)),'VALUE_ONLY_DOWN')
        self.assertEqual(oi_group(dict(quantity=100,value=1000),dict(quantity=99,value=1100)),'NET_Q_DOWN')

    def test_unknown_oi_stays_unknown(self):
        self.assertEqual(oi_group(None,dict(quantity=99,value=1100)),'UNKNOWN_OI')


if __name__=='__main__':unittest.main()
