from copy import deepcopy
from decimal import Decimal as D
from unittest import TestCase
from tools.analyze_successor_realized_exit_economics import analyze
from tools.analyze_successor_latest_cash_execution import inspect
from tools.test_successor_latest_cash_execution import fixture


class EconomicsTests(TestCase):
    def review(self):
        row,owner=fixture()
        return dict(actual_new_count=1,rows=[inspect(row,owner)])

    def test_exact_recorded_cost_and_stop_risk_identity(self):
        out=analyze(self.review(),300000)
        self.assertEqual(D(out['groups']['ALL']['net']),D('-11'))
        self.assertEqual(D(out['groups']['ALL']['net_r_sum']),D('-1.1'))
        self.assertIsNone(out['groups']['ALL']['implied_breakeven_if_same_magnitudes_repeat'])
        self.assertEqual(D(out['groups']['ALL']['risk_return_weighting_identity_term']),D(0))

    def test_favorable_fill_not_called_adverse_loss(self):
        review=self.review();r=review['rows'][0];r.update(gross='-9',net='-10')
        out=analyze(review,300000)
        self.assertEqual(D(out['rows'][0]['adverse_exit_vs_trigger_usdt']),D('-1'))
        self.assertFalse(out['exit_gap_latency_or_basis_causality_proved'])

    def test_duplicate_or_unmatched_cash_not_accepted(self):
        review=self.review();review['rows'].append(deepcopy(review['rows'][0]));review['actual_new_count']=2
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze(review,300000)
        review=self.review();review['rows'][0]['canonical_order_cash_exact']=False
        with self.assertRaisesRegex(ValueError,'owned_order_cash'):analyze(review,300000)

    def test_net_mismatch_not_hidden(self):
        review=self.review();review['rows'][0]['net']='0'
        with self.assertRaisesRegex(ValueError,'recorded_net_identity'):analyze(review,300000)
