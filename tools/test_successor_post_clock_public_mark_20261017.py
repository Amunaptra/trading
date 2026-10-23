import copy
import json
from pathlib import Path
import unittest

from tools.analyze_successor_post_clock_public_mark_20261017 import analyze

PACK=Path(__file__).resolve().parents[1]/'data_lake/research/successor_post_clock_epoch_20261017_v1'


class PublicMarkBasisTest(unittest.TestCase):
    def setUp(self):
        self.epoch=json.loads((PACK/'capture_v1.json').read_text())
        self.prices=json.loads((PACK/'public_mark_observations_v1.json').read_text())
        self.native=json.loads((PACK/'source_analysis_v1.json').read_text())
        self.lasts=json.loads((PACK/'public_path_analysis_v1.json').read_text())

    def run_analysis(self):return analyze(self.epoch,self.prices,self.native,self.lasts)

    def test_all_eight_49_closes_and_winning_counterexample_preserved(self):
        result=self.run_analysis()
        self.assertEqual((result['owners'],result['total_mark_bars'],result['matched_5m_closes']),(8,267,49))
        self.assertEqual(result['stop_disagreement_closes'],0)
        a=next(r for r in result['rows'] if r['symbol']=='AUSDT')
        self.assertEqual(a['outcome'],'profit_lock')
        self.assertEqual(a['first_fully_held_reference_touch']['order'],'STOP_REFERENCE')
        self.assertEqual(next(r for r in result['rows'] if r['symbol']=='DUSKUSDT')['evaluation_eligible'],False)
        self.assertTrue(result['no_executable_public_pnl_computed'])

    def test_partial_acquisition_refused(self):
        self.prices['state']='STOPPED_UNAVAILABLE'
        with self.assertRaisesRegex(ValueError,'complete_unsigned_public_mark_epoch_required'):self.run_analysis()

    def test_wrong_endpoint_refused(self):
        self.prices['rows'][0]['cli_arguments'][2]='https://demo-fapi.binance.com/fapi/v1/markPriceKlines'
        with self.assertRaisesRegex(ValueError,'exact_fixed_case_request'):self.run_analysis()

    def test_missing_minute_refused(self):
        self.prices['rows'][0]['bars'].pop()
        with self.assertRaisesRegex(ValueError,'missing_minute_grid'):self.run_analysis()

    def test_wrong_trigger_basis_refused(self):
        for leg in self.epoch['owners'][0]['owner']['protection_history']:
            if leg['clientAlgoId'].startswith('v4stop_'):leg['workingType']='CONTRACT_PRICE'
        with self.assertRaisesRegex(ValueError,'original_trigger_basis_not_mark|original_protection_identity_conflict'):self.run_analysis()

    def test_source_risk_redefinition_refused(self):
        self.native['rows'][0]['reference']='0.1'
        with self.assertRaisesRegex(ValueError,'source_price_geometry_identity'):self.run_analysis()


if __name__=='__main__':unittest.main()
