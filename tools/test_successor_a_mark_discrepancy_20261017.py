import json
from pathlib import Path
import unittest
from tools.analyze_successor_a_mark_discrepancy_20261017 import analyze

PACK=Path(__file__).resolve().parents[1]/'data_lake/research/successor_post_clock_epoch_20261017_v1'


class AMarkDiscrepancyTest(unittest.TestCase):
    def setUp(self):
        self.epoch=json.loads((PACK/'capture_v1.json').read_text())
        self.public=json.loads((PACK/'public_mark_observations_v1.json').read_text())
        self.demo=json.loads((PACK/'a_demo_mark_transport_v2.json').read_text())

    def run_analysis(self):return analyze(self.epoch,self.public,self.demo)

    def test_real_venue_difference_and_no_protection_failure_claim(self):
        result=self.run_analysis()
        self.assertEqual((result['paired_minutes'],result['differing_ohlc_minutes']),(72,72))
        self.assertEqual((result['public_pre_first_pl_stop_touch_minutes'],result['demo_pre_first_pl_stop_touch_minutes']),(4,0))
        self.assertEqual(result['whole_window_overinclusive_demo_mark_min'],'0.10869548')
        self.assertTrue(result['whole_window_history_min_above_owned_initial_stop'])
        self.assertTrue(result['sampled_mae_consistent_with_demo_history'])
        self.assertEqual(result['actual_demo_net'],'0.80891910')
        self.assertFalse(result['missed_demo_stop_established'])

    def test_wrong_venue_not_allowed(self):
        self.demo['market_environment']='binance_usdm_public'
        with self.assertRaisesRegex(ValueError,'declared_A_mark_transport_required'):self.run_analysis()

    def test_missing_minute_not_neutralized(self):
        self.demo['bars'].pop()
        with self.assertRaisesRegex(ValueError,'missing_minute_grid'):self.run_analysis()

    def test_changed_clock_window_refused(self):
        self.demo['start_ms']-=60000
        with self.assertRaisesRegex(ValueError,'same_owned_clock_window'):self.run_analysis()

    def test_changed_protection_basis_refused(self):
        owner=next(r for r in self.epoch['owners'] if r['canonical']['symbol']=='AUSDT')['owner']
        next(r for r in owner['protection_history'] if r['clientAlgoId'].startswith('v4stop_'))['workingType']='CONTRACT_PRICE'
        with self.assertRaisesRegex(ValueError,'actual_mark_trigger_required'):self.run_analysis()


if __name__=='__main__':unittest.main()
