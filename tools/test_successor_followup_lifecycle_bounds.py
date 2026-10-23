from copy import deepcopy
from decimal import Decimal as D
import gzip
import json
import os
from pathlib import Path
import unittest

from tools.analyze_successor_entry_minute_bounds import analyze_lifecycle


class FollowupLifecycleBoundsTests(unittest.TestCase):
    def fixture(self):
        root = Path(__file__).resolve().parents[1]
        base = Path(os.environ.get('SUCCESSOR_FOLLOWUP_FIXTURES', str(root / 'research_lab/reports')))
        source = json.loads(gzip.decompress((base / 'successor_matched_followup_sources_20261015_v1.json.gz').read_bytes()))
        names = ['successor_current_loss_delta_20261015_matched_followup_v1.json',
                 'successor_followup_owned_excursions_20261015_v1.json',
                 'successor_followup_lifecycle_mark_20261015_v1.json']
        settings = Path(os.environ.get('SUCCESSOR_FOLLOWUP_SETTINGS', str(root / 'execution_layer_v4/config/settings.json')))
        return [source, *[json.loads((base / n).read_bytes()) for n in names], json.loads(settings.read_bytes())]

    def test_complete_owned_lifetime_excludes_all_ten_stops_without_input_mutation(self):
        values = self.fixture(); before = deepcopy(values)
        out = analyze_lifecycle(*values)
        self.assertEqual(values, before)
        self.assertEqual((out['measured'], out['stops'], out['stop_activation_exclusions']), (16,10,10))
        self.assertTrue(all(not r['missed_lock_proved'] for r in out['rows']))
        blur = next(r for r in out['rows'] if r['symbol'] == 'BLURUSDT')
        self.assertEqual(D(blur['favorable_cash_upper_bound']), D('1.25996000'))
        self.assertEqual(D(blur['activation_cash_floor']), D('1.28'))
        br = next(r for r in out['rows'] if r['symbol'] == 'BRUSDT')
        self.assertTrue(br['entry_cash_identity']['order_summary_differs_from_exact_vwap'])

    def test_equality_does_not_exclude_or_prove_missed_management(self):
        values = self.fixture()
        mark = next(r for r in values[3]['rows'] if r['symbol'] == 'AVAXUSDT')
        mark['bars'][0]['high'] = '10.0452'
        row = next(r for r in analyze_lifecycle(*values)['rows'] if r['symbol'] == 'AVAXUSDT')
        self.assertEqual(D(row['favorable_cash_upper_bound']), D(row['activation_cash_floor']))
        self.assertFalse(row['both_activation_paths_excluded'])
        self.assertFalse(row['missed_lock_proved'])

    def test_missing_minutes_are_not_a_complete_lifecycle_bound(self):
        values = self.fixture(); values[3]['rows'][0]['bars'].pop(1)
        with self.assertRaisesRegex(ValueError, 'complete_owned_minute_grid'):
            analyze_lifecycle(*values)

    def test_changed_canonical_cash_or_tier_cannot_be_silently_accepted(self):
        values = self.fixture(); values[0]['rows'][0]['cash']['entry_price'] = '999'
        with self.assertRaisesRegex(ValueError, 'canonical_cash_identity'):
            analyze_lifecycle(*values)
        values = self.fixture(); values[4]['profit_lock_mirror']['usdt_profit_lock']['tiers'] = [{'trigger_profit_usdt':'0.01'}]
        with self.assertRaisesRegex(ValueError, 'different_5m_activation_contract'):
            analyze_lifecycle(*values)


if __name__ == '__main__':
    unittest.main()
