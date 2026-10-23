import copy
import unittest
from tools.successor_protected_refresh_boundary import verified_boundary


class ProtectedRefreshBoundaryTests(unittest.TestCase):
    def case(self):
        stop=dict(symbol='TESTUSDT', algoId=1, clientAlgoId='stop_owned', orderType='STOP_MARKET',
                  triggerPrice='90', quantity='2', algoStatus='NEW', reduceOnly=True, side='SELL')
        target=dict(stop, algoId=2, clientAlgoId='target_owned', orderType='TAKE_PROFIT_MARKET', triggerPrice='120')
        row=dict(candidate_id='candidate', symbol='TESTUSDT', state='FILLED',
                 entry_order=dict(orderId=42, executedQty='2', side='BUY'), intent=dict(entry_order_id=42),
                 verified_protection=[stop, target])
        account=dict(environment='binance_futures_demo', exchange_writes=0, account_positions_count=1,
                     positions=[dict(symbol='TESTUSDT', positionAmt='2', isolated=True)],
                     protection_orders=[dict(symbol='TESTUSDT', orders=[copy.deepcopy(stop), copy.deepcopy(target)])])
        return [row], account

    def test_flat_still_valid(self):
        self.assertEqual(verified_boundary([],dict(environment='binance_futures_demo',exchange_writes=0,
            account_positions_count=0,positions=[])),[])

    def test_full_protected_owned_fill_valid(self):
        rows, account=self.case()
        proof=verified_boundary(rows,account,{'candidate'})
        self.assertEqual(proof[0]['stop_ids'],[1]);self.assertEqual(proof[0]['target_ids'],[2])

    def test_unknown_or_unprotected_reservation_fails(self):
        for state in ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN'):
            rows, account=self.case();rows[0]['state']=state
            with self.assertRaises(ValueError):verified_boundary(rows,account)
        rows, account=self.case();rows[0]['verified_protection']=[]
        with self.assertRaises(ValueError):verified_boundary(rows,account)

    def test_missing_stop_or_target_fails(self):
        for retained in (0,1):
            rows, account=self.case();account['protection_orders'][0]['orders']=[account['protection_orders'][0]['orders'][retained]]
            with self.assertRaises(ValueError):verified_boundary(rows,account)

    def test_foreign_or_new_position_fails(self):
        rows, account=self.case()
        with self.assertRaises(ValueError):verified_boundary([],account)
        with self.assertRaises(ValueError):verified_boundary(rows,account,set())

    def test_partial_exit_side_change_or_cross_margin_fails(self):
        for change in ({'positionAmt':'1'},{'positionAmt':'-2'},{'isolated':False}):
            rows, account=self.case();account['positions'][0].update(change)
            with self.assertRaises(ValueError):verified_boundary(rows,account)

    def test_safety_failures_and_intent_identity_are_not_ignored(self):
        for flag in ('recovery_failure','protection_verification_failed','emergency_exit_attempted'):
            rows, account=self.case();rows[0][flag]=True
            with self.assertRaises(ValueError):verified_boundary(rows,account)
        rows, account=self.case();rows[0]['intent']['entry_order_id']=99
        with self.assertRaises(ValueError):verified_boundary(rows,account)

    def test_matching_price_is_not_matching_ownership(self):
        for field,value in [('clientAlgoId','foreign'),('reduceOnly',False),('quantity','1'),('side','BUY')]:
            rows, account=self.case();account['protection_orders'][0]['orders'][0][field]=value
            with self.assertRaises(ValueError):verified_boundary(rows,account)


if __name__=='__main__':unittest.main()
