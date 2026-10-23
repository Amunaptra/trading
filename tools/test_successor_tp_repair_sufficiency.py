import copy
import json
from pathlib import Path
import unittest
from tools.analyze_successor_tp_repair_sufficiency import analyze

ROOT = Path(__file__).resolve().parents[1]


class SufficiencyTests(unittest.TestCase):
    def setUp(self):
        self.g = json.loads((ROOT/'research_lab/reports/successor_payoff_geometry_20261010_v1.json').read_bytes())
        self.a = json.loads((ROOT/'research_lab/reports/successor_tp_price_basis_exchange_audit_20261011_v2.json').read_bytes())

    def test_full_known_cohort_remains_negative(self):
        r = analyze(self.g, self.a)
        self.assertEqual(r['groups'][0]['optimistic_net_usdt'], '-11.59457455000000000000000000')
        self.assertEqual(len(r['rows']), 95)
        self.assertEqual(r['unknown_owner_count'], 5)

    def test_corrected_all_100_stored_owners_are_retained(self):
        geometry = json.loads((ROOT/'research_lab/reports/successor_payoff_geometry_20261011_v2.json').read_bytes())
        result = analyze(geometry, self.a)
        self.assertEqual(len(result['rows']),100)
        self.assertEqual(result['unknown_owner_count'],0)
        from decimal import Decimal
        self.assertLess(Decimal(result['groups'][0]['optimistic_net_usdt']),0)

    def test_no_change_to_stops_or_profit_lock(self):
        for row in analyze(self.g, self.a)['rows']:
            if row['outcome'] != 'tp1':
                self.assertEqual(row['optimistic_net_usdt'], row['actual_net_usdt'])
                self.assertEqual(row['optimistic_tp_only_uplift_usdt'], '0')

    def test_original_inputs_unchanged(self):
        before = copy.deepcopy((self.g, self.a))
        analyze(self.g, self.a)
        self.assertEqual((self.g, self.a), before)

    def test_missing_or_duplicate_denominator_rejected(self):
        for alter in ('missing', 'duplicate'):
            changed = copy.deepcopy(self.g)
            if alter == 'missing': changed['rows'].pop()
            else: changed['rows'][1] = changed['rows'][0]
            with self.assertRaises(ValueError): analyze(changed, self.a)

    def test_wrong_or_unproven_exchange_link_rejected(self):
        for key, value in (('symbol', 'WRONGUSDT'), ('state', 'LINK_UNPROVEN')):
            changed = copy.deepcopy(self.a); changed['rows'][0][key] = value
            with self.assertRaises(ValueError): analyze(self.g, changed)


if __name__ == '__main__':
    unittest.main()
