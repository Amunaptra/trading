import unittest
from decimal import Decimal as D
from tools.analyze_successor_payoff_geometry import measure
from execution_layer_v4.src.protection_client_ids import protection_client_id


def fixture(side='long', outcome='tp1'):
    sign = 1 if side == 'long' else -1
    row = dict(successor_candidate_id='candidate', plan_hash='hash', symbol='TESTUSDT', side=side,
               outcome=outcome, net_pnl_usdt='3.8')
    plan = dict(plan_hash='hash', symbol='TESTUSDT', side=side, entry_reference='100',
                stop_price=str(100-sign), target_price=str(100+2*sign))
    close_side = 'SELL' if side=='long' else 'BUY'
    owner = dict(signal_plan=plan, intent={'source_plan':dict(plan)}, original_stop_price=plan['stop_price'],
        entry_order=dict(symbol='TESTUSDT',status='FILLED',side='BUY' if sign==1 else 'SELL',avgPrice='100',executedQty='2'),
        protection_history=[dict(clientAlgoId='v4stop_TESTUSDT_hash',symbol='TESTUSDT',side=close_side,quantity='2',triggerPrice=plan['stop_price']),
            dict(clientAlgoId='v4tp1_TESTUSDT_hash',symbol='TESTUSDT',side=close_side,quantity='2',triggerPrice=str(100+D('1.9')*sign))],
        exit_orders=[dict(orderId=1,clientOrderId='v4tp1_TESTUSDT_hash',symbol='TESTUSDT',status='FILLED',side=close_side,
                         avgPrice=str(100+D('1.8')*sign),executedQty='2')])
    return row, owner


class GeometryTests(unittest.TestCase):
    def test_unicode_exact_native_ids_recover_without_symbol_change(self):
        row,owner=fixture();symbol='币安人生USDT'
        row['symbol']=symbol
        for plan in (owner['signal_plan'],owner['intent']['source_plan']):plan['symbol']=symbol
        owner['entry_order']['symbol']=symbol
        for leg,prefix in zip(owner['protection_history'],('v4stop','v4tp1')):
            leg['symbol']=symbol;leg['clientAlgoId']=protection_client_id(prefix,symbol,'hash')
        owner['exit_orders'][0]['symbol']=symbol
        owner['exit_orders'][0]['clientOrderId']=protection_client_id('v4tp1',symbol,'hash')
        self.assertEqual(measure(row,owner)['symbol'],symbol)
        owner['protection_history'][0]['clientAlgoId']='v4stop_wrong_hash'
        with self.assertRaisesRegex(ValueError,'history_missing'):measure(row,owner)

    def test_legacy_exact_pair_and_single_exit_are_explicit(self):
        row,owner=fixture()
        owner['verified_protection']=owner.pop('protection_history')
        owner['exit_order']=owner.pop('exit_orders')[0]
        result=measure(row,owner)
        self.assertEqual(result['protection_evidence_basis'],'legacy_verified_protection')
        self.assertEqual(result['exit_evidence_basis'],'legacy_single_exit_order')
        owner['verified_protection'][0]['quantity']='1'
        with self.assertRaisesRegex(ValueError,'protection_identity'):measure(row,owner)

    def test_empty_modern_history_does_not_launder_legacy_pair(self):
        row,owner=fixture()
        owner['verified_protection']=owner['protection_history'];owner['protection_history']=[]
        with self.assertRaisesRegex(ValueError,'history_missing'):measure(row,owner)

    def test_long_short_decomposition(self):
        for side in ('long','short'):
            row, owner=fixture(side)
            result=measure(row,owner)
            self.assertEqual(D(result['target_rounding_loss_r']),D('.1'))
            self.assertEqual(D(result['tp_exit_vs_emitted_r']),D('.1'))
            self.assertEqual(D(result['gross_exit_r']),D('1.8'))
            self.assertEqual(D(result['accounting_drag_r']),D('-.1'))

    def test_identity_and_missing_history_fail(self):
        row,owner=fixture();owner['signal_plan']['symbol']='WRONG'
        with self.assertRaisesRegex(ValueError,'signal_identity'):measure(row,owner)
        row,owner=fixture();owner['protection_history'].pop()
        with self.assertRaisesRegex(ValueError,'history_missing'):measure(row,owner)

    def test_quantity_and_duplicate_fail(self):
        row,owner=fixture();owner['exit_orders'][0]['executedQty']='1'
        with self.assertRaisesRegex(ValueError,'quantity'):measure(row,owner)
        row,owner=fixture();owner['exit_orders']*=2
        with self.assertRaisesRegex(ValueError,'duplicate'):measure(row,owner)

    def test_weighted_partial_exits(self):
        row,owner=fixture()
        owner['exit_orders'][0]['executedQty']='1'
        other=dict(owner['exit_orders'][0],orderId=2,avgPrice='101.6')
        owner['exit_orders'].append(other)
        self.assertEqual(D(measure(row,owner)['gross_exit_r']),D('1.7'))

    def test_pl_uses_matched_exit_not_last_stop(self):
        row,owner=fixture(outcome='profit_lock')
        owner['exit_orders'][0]['clientOrderId']='v4pl_owned'
        owner['protection_history'].extend([
            dict(clientAlgoId='v4pl_owned',triggerPrice='101.7'),
            dict(clientAlgoId='v4pl_other',triggerPrice='101.9')])
        self.assertEqual(D(measure(row,owner)['pl_trigger_r']),D('1.7'))


if __name__=='__main__':unittest.main()
