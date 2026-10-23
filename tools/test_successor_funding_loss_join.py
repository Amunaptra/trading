import copy
import unittest

from execution_layer_v4.tests import test_successor_funding_projection as fixtures
from tools.analyze_successor_funding_loss_join import analyze


class FundingLossJoinTests(unittest.TestCase):
    def fixture(self):
        row, receipt, now = fixtures.FundingProjectionTests().fixture()
        row.update(evaluation_eligible=True, outcome='stop', side='long',
                   realized_pnl_usdt='2.1', commission_usdt='0.1')
        return [row], receipt, now

    def test_debit_exact_and_no_input_mutation(self):
        rows, receipt, now = self.fixture()
        before = copy.deepcopy((rows, receipt))
        result = analyze(rows, receipt, observation_asof_ms=now)
        self.assertEqual(result['summary']['whole_cohort_net_including_funding'], '1.9')
        self.assertEqual(result['summary']['verified_subset_funding_cash'], '-0.1')
        self.assertEqual((rows, receipt), before)
        self.assertEqual(result['exchange_requests'], 0)

    def test_credit_keeps_signed_income(self):
        rows, receipt, now = self.fixture()
        owner = receipt['owners'][0]
        owner.update(funding_cash_flow_usdt='0.3', funding_fee_usdt='-0.3')
        owner['transactions'][0]['income_usdt'] = '0.3'
        self.assertEqual(analyze(rows, receipt, observation_asof_ms=now)
                         ['summary']['whole_cohort_net_including_funding'], '2.3')

    def test_foreign_join_is_unknown_not_zero_even_with_old_projection(self):
        rows, receipt, now = self.fixture()
        rows[0].update(plan_hash='foreign', funding_reconciliation={'funding_cash_flow_usdt': '999'})
        result = analyze(rows, receipt, observation_asof_ms=now)
        self.assertEqual(result['summary']['unknown_count'], 1)
        self.assertIsNone(result['summary']['whole_cohort_net_including_funding'])
        self.assertIsNone(result['rows'][0]['funding_cash'])

    def test_duplicate_or_ineligible_cohort_rejected(self):
        rows, receipt, now = self.fixture()
        with self.assertRaisesRegex(ValueError, 'unique_canonical'):
            analyze(rows*2, receipt, observation_asof_ms=now)
        rows[0]['evaluation_eligible'] = False
        with self.assertRaisesRegex(ValueError, 'eligible_closed'):
            analyze(rows, receipt, observation_asof_ms=now)

    def test_cash_mismatch_and_nonexact_asof_rejected(self):
        rows, receipt, now = self.fixture()
        with self.assertRaisesRegex(ValueError, 'exact_frozen'):
            analyze(rows, receipt, observation_asof_ms=now+1)
        rows[0]['net_pnl_usdt'] = '999'
        with self.assertRaisesRegex(ValueError, 'canonical_cash'):
            analyze(rows, receipt, observation_asof_ms=now)

    def test_partial_or_duplicate_income_receipt_rejected(self):
        rows, receipt, now = self.fixture()
        receipt['query_complete'] = False
        with self.assertRaises(ValueError):
            analyze(rows, receipt, observation_asof_ms=now)
        receipt['query_complete'] = True
        receipt['owners'][0]['transactions'] *= 2
        with self.assertRaisesRegex(ValueError, 'unique_exact_income'):
            analyze(rows, receipt, observation_asof_ms=now)


if __name__ == '__main__':
    unittest.main()
