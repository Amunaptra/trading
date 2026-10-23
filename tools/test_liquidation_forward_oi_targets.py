import unittest
from tools.index_liquidation_forward_oi_targets import causal_profile,HOUR


class OICausalProfileTests(unittest.TestCase):
    def test_backfill_not_known_before_receipt(self):
        result=causal_profile([(0,HOUR,100)],[0,HOUR-1,HOUR])
        self.assertEqual(result['no_known_observation'],2)
        self.assertEqual(result['known_observation'],1)

    def test_future_receipt_does_not_complete_prior_pair(self):
        rows=[(0,2*HOUR,100),(HOUR,HOUR+100,90)]
        self.assertEqual(causal_profile(rows,[HOUR+100]).get('exact_1h_pair_known',0),0)
        self.assertEqual(causal_profile(rows,[2*HOUR])['exact_1h_pair_known'],1)

    def test_freshness_not_inferred_from_receipt(self):
        result=causal_profile([(0,HOUR,100)],[HOUR])
        self.assertEqual(result['age_le_30m'],0)

    def test_exact_grid_not_interpolated(self):
        result=causal_profile([(300000,300001,100),(HOUR,HOUR+1,90)],[HOUR+1])
        self.assertEqual(result.get('exact_1h_pair_known',0),0)

    def test_zero_notional_not_positive_pair(self):
        result=causal_profile([(0,1,0),(HOUR,HOUR+1,90)],[HOUR+1])
        self.assertEqual(result['exact_1h_pair_known'],1)
        self.assertEqual(result['exact_1h_positive_pair_age_le30m'],0)


if __name__=='__main__':unittest.main()
