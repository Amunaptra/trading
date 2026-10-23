from copy import deepcopy
import unittest
from decimal import Decimal as D
from tools.test_successor_latest_cash_execution import fixture
from tools.analyze_successor_latest_cash_execution import inspect
from tools.analyze_successor_admission_cost_reconciliation import reconcile
from research_lab.cpc_successor_v1.signal_plan_v2 import digest


def inputs():
    row, owner = fixture()
    plan = owner['intent']['successor_signal_plan']
    old_suffix = plan['plan_hash'][:12]
    plan['estimated_public_cost_r'] = '.15'
    plan['plan_hash'] = digest({k:v for k,v in plan.items() if k != 'plan_hash'})
    row['plan_hash'] = plan['plan_hash']
    owner['binding']['signal_plan_hash'] = plan['plan_hash']
    owner['binding']['binding_hash'] = digest({k:v for k,v in owner['binding'].items() if k != 'binding_hash'})
    for order in owner['protection_history']:
        order['clientAlgoId'] = order['clientAlgoId'].replace(old_suffix, plan['plan_hash'][:12])
    owner['exit_orders'][0]['clientOrderId'] = owner['protection_history'][0]['clientAlgoId']
    owner['cost_allowance_usdt'] = '2'
    review = dict(actual_new_count=1, rows=[inspect(row, owner)])
    snapshot = dict(new_rows=[row], new_owners={row['successor_candidate_id']:owner}, captured_at='fixture')
    return review, snapshot


class CostTests(unittest.TestCase):
    def test_stored_allowance_and_public_cost_are_distinct(self):
        review, snapshot = inputs()
        result = reconcile(review, snapshot)
        r = result['rows'][0]
        self.assertEqual(D(r['public_total_cost_estimate_at_filled_quantity']), D('1.5'))
        self.assertFalse(r['commission_exceeds_stored_allowance'])
        self.assertFalse(result['actual_total_slippage_cost_reconciled'])

    def test_overrun_is_not_silently_dropped(self):
        review, snapshot = inputs()
        next(iter(snapshot['new_owners'].values()))['cost_allowance_usdt'] = '.5'
        self.assertEqual(reconcile(review, snapshot)['groups']['ALL']['commission_exceeds_stored_allowance'], 1)

    def test_missing_duplicate_and_tampered_cash_rejected(self):
        for kind in ('missing', 'duplicate', 'tampered'):
            review, snapshot = inputs()
            if kind == 'missing':
                del next(iter(snapshot['new_owners'].values()))['cost_allowance_usdt']
            elif kind == 'duplicate':
                review['rows'].append(deepcopy(review['rows'][0]));review['actual_new_count'] = 2
            else:
                review['rows'][0]['net'] = '999'
            with self.assertRaises((ValueError, KeyError)):
                reconcile(review, snapshot)

    def test_nonfinite_allowance_rejected(self):
        review, snapshot = inputs()
        next(iter(snapshot['new_owners'].values()))['cost_allowance_usdt'] = 'NaN'
        with self.assertRaises(ValueError):
            reconcile(review, snapshot)


if __name__ == '__main__':
    unittest.main()
