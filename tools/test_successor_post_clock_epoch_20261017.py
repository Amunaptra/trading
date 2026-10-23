import copy
import json
from pathlib import Path
import unittest

from tools.analyze_successor_post_clock_epoch_20261017 import analyze

CAPTURE = Path(__file__).resolve().parents[1] / 'data_lake/research/successor_post_clock_epoch_20261017_v1/capture_v1.json'


class EpochCashTest(unittest.TestCase):
    def setUp(self):
        self.capture = json.loads(CAPTURE.read_text())

    def test_all_owners_and_excluded_cash_are_preserved(self):
        result = analyze(self.capture)
        self.assertEqual(result['all_post_repair_account_cash']['count'], 8)
        self.assertEqual(result['all_post_repair_account_cash']['net_excluding_funding'], '-0.49853764')
        self.assertEqual(result['clean_diagnostic']['net_excluding_funding'], '-2.88301043')
        self.assertEqual(result['excluded_diagnostic']['net_excluding_funding'], '2.38447279')
        incident = [r for r in result['rows'] if not r['evaluation_eligible']]
        self.assertEqual(len(incident), 1)
        self.assertEqual(incident[0]['symbol'], 'DUSKUSDT')
        self.assertEqual(incident[0]['execution_incident']['stage'], 'VERIFY_CONSERVED_OWNED_EXITS')

    def test_duplicate_owner_rejected(self):
        self.capture['owners'][1] = copy.deepcopy(self.capture['owners'][0])
        with self.assertRaisesRegex(ValueError, 'duplicate_owner'):
            analyze(self.capture)

    def test_entry_identity_drift_rejected(self):
        self.capture['owners'][0]['owner']['signal_plan']['symbol'] = 'OTHERUSDT'
        with self.assertRaisesRegex(ValueError, 'source_owner_identity'):
            analyze(self.capture)

    def test_exit_quantity_drift_rejected(self):
        owner = self.capture['owners'][0]['owner']
        exits = owner.get('exit_orders') or [owner['exit_order']]
        exits[0]['executedQty'] = '0'
        with self.assertRaisesRegex(ValueError, 'exit_quantity_conservation'):
            analyze(self.capture)

    def test_net_cash_drift_rejected(self):
        self.capture['owners'][0]['canonical']['net_pnl_usdt'] = '999'
        with self.assertRaisesRegex(ValueError, 'actual_cash_identity'):
            analyze(self.capture)


if __name__ == '__main__':
    unittest.main()
