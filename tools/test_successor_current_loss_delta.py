import copy
import json
from pathlib import Path
import unittest
from tools.analyze_successor_current_loss_delta import analyze


class CurrentDeltaTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        stage = Path('/tmp/successor_impulse_origin_20261010')
        base = stage if stage.exists() else root/'research_lab/reports'
        self.snapshot = json.loads((base/'successor_current_loss_delta_20261011T2010_v2.json').read_bytes())
        self.baseline = json.loads((base/'successor_same_asof_risk_204_20261011_v2.json').read_bytes())

    def test_complete_delta_money_identity(self):
        r = analyze(self.snapshot, self.baseline)
        self.assertEqual((r['total_count'], r['new_count']), (206, 2))
        self.assertEqual(r['new_net'], '1.51474912')
        self.assertEqual(r['total_net'], '-46.58298894')
        self.assertEqual({x['outcome'] for x in r['new_rows']}, {'profit_lock'})

    def test_duplicate_or_missing_membership_rejected(self):
        for change in ('duplicate', 'missing_owner'):
            s = copy.deepcopy(self.snapshot)
            if change == 'duplicate':
                s['new_rows'].append(s['new_rows'][0])
            else:
                del s['new_owners'][s['new_rows'][0]['successor_candidate_id']]
            with self.assertRaises(ValueError):
                analyze(s, self.baseline)

    def test_owner_identity_and_fill_rejected(self):
        for key in ('plan_hash', 'fill_verified', 'avgPrice'):
            s = copy.deepcopy(self.snapshot)
            owner = s['new_owners'][s['new_rows'][0]['successor_candidate_id']]
            if key == 'plan_hash': owner['intent']['source_plan'][key] = 'bad'
            elif key == 'fill_verified': owner['intent'][key] = False
            else: owner['entry_order'][key] = '1'
            with self.assertRaises(ValueError): analyze(s, self.baseline)

    def test_drift_or_bad_net_rejected(self):
        for key in ('baseline_changes', 'native_sha256', 'new_net'):
            s = copy.deepcopy(self.snapshot)
            s[key] = ['changed'] if key == 'baseline_changes' else 'bad'
            with self.assertRaises((ValueError, ArithmeticError)): analyze(s, self.baseline)
        s = copy.deepcopy(self.snapshot)
        s['new_rows'][0]['commission_usdt'] = '0'
        with self.assertRaisesRegex(ValueError, 'net_adjustment'): analyze(s, self.baseline)


if __name__ == '__main__':
    unittest.main()
