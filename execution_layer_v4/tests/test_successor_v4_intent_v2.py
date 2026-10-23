import copy
from decimal import Decimal
import unittest
from unittest.mock import patch

from execution_layer_v4.tests.test_successor_demo_binding_v2 import fixture
from execution_layer_v4.src.successor_demo_binding_v2 import prepare_demo_binding
from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent, same_exchange_entry_price
from research_lab.cpc_successor_v1.signal_plan_v2 import digest


def verified_fixture(side='long', partial=False):
    args = fixture(side)[2]
    binding = prepare_demo_binding(**args)['binding']
    request = binding['entry_request']
    quantity = Decimal(request['quantity']) / (2 if partial else 1)
    order = dict(symbol=request['symbol'], side=request['side'], type='LIMIT', timeInForce='IOC',
        status='EXPIRED' if partial else 'FILLED', orderId=123, positionSide='BOTH',
        clientOrderId=request['newClientOrderId'], origQty=request['quantity'],
        executedQty=str(quantity), avgPrice=request['price'])
    position = dict(symbol=request['symbol'], positionSide='BOTH', entryPrice=request['price'],
                    positionAmt=str(quantity*(1 if side=='long' else -1)))
    return dict(signal_plan=args['signal_plan'], binding=binding, order=order,
                position=position, submitted_at_ms=args['now_ms'])


class SuccessorV4IntentTests(unittest.TestCase):
    def test_br_authenticated_multi_price_fill_mean_not_blanket_tolerance(self):
        order=dict(executedQty='222',cumQuote='98.7608200')
        self.assertTrue(same_exchange_entry_price('0.44486855855855856','0.4448686',entry_order=order))
        self.assertFalse(same_exchange_entry_price('0.44486855855855856','0.4448686'))
        self.assertFalse(same_exchange_entry_price('0.44487855855855856','0.4448686',entry_order=order))
        self.assertFalse(same_exchange_entry_price('0.44486855855855856','0.4448686',entry_order=dict(order,cumQuote='98.77')))
        self.assertFalse(same_exchange_entry_price('0.44486855855855856','0.4448',entry_order=order))

    def test_multi_fill_full_and_partial_both_sides_preserve_summary_and_geometry(self):
        for side in ('long','short'):
            for partial in (False,True):
                args=verified_fixture(side,partial)
                summary=Decimal(args['order']['avgPrice']);qty=Decimal(args['order']['executedQty'])
                # Weighted mean of differently priced fills; order avg rounds
                # to seven decimal places while position retains precision.
                weighted=summary+Decimal('0.00000004144144144')
                args['order'].update(avgPrice=format(summary,'.7f'),cumQuote=str(weighted*qty))
                args['position']['entryPrice']=str(weighted)
                # Preserve IOC economics by moving a long weighted mean below
                # the limit, a short weighted mean above it.
                if side=='long':
                    weighted=summary-Decimal('0.00000004144144144')
                    args['order']['cumQuote']=str(weighted*qty)
                    args['position']['entryPrice']=str(weighted)
                result=build_verified_fill_intent(**args)
                self.assertEqual(result['status'],'VERIFIED_FILL_INTENT_READY',result)
                self.assertEqual(result['intent']['entry_price'],args['order']['avgPrice'])
                self.assertEqual(result['intent']['source_plan']['stop'],args['signal_plan']['stop_price'])

    def test_actual_velvet_entry_representation_noise_not_price_mismatch(self):
        self.assertTrue(same_exchange_entry_price('0.06971999999999999','0.0697200'))
        self.assertFalse(same_exchange_entry_price('0.06971','0.0697200'))
        for side in ('long','short'):
            args=verified_fixture(side)
            exact=Decimal(args['order']['avgPrice'])
            args['position']['entryPrice']=str(exact*(1-Decimal('1e-15')))
            out=build_verified_fill_intent(**args)
            self.assertEqual(out['status'],'VERIFIED_FILL_INTENT_READY',out)
            self.assertEqual(Decimal(out['intent']['entry_price']),exact)
            args['position']['positionAmt']='999'
            self.assertEqual(build_verified_fill_intent(**args)['status'],'REJECTED')

    def test_both_sides_full_partial_fixed_original_geometry(self):
        for side in ('long', 'short'):
            for partial in (False,True):
                args = verified_fixture(side,partial); before = copy.deepcopy(args)
                result = build_verified_fill_intent(**args)
                self.assertEqual(result['status'], 'VERIFIED_FILL_INTENT_READY', result)
                intent = result['intent']; plan = intent['source_plan']
                self.assertEqual(plan['stop'], args['signal_plan']['stop_price'])
                self.assertEqual(plan['tp1'], args['signal_plan']['target_price'])
                self.assertIsNone(plan['tp2']); self.assertEqual(plan['partial_tp1_pct'],1)
                self.assertEqual(plan['engine'], 'cpc_successor_entry_v2')
                self.assertEqual(plan['timeframe'], '5m'); self.assertEqual(args,before)

    def test_ack_zero_fill_nonterminal_and_position_mismatch_rejected(self):
        changes = [lambda a:a['order'].update(status='NEW'),
            lambda a:a['order'].update(executedQty='0'),
            lambda a:a['order'].update(clientOrderId='old_cpc'),
            lambda a:a['order'].update(positionSide='LONG'),
            lambda a:a['position'].update(positionAmt='999'),
            lambda a:a['position'].update(entryPrice='1'),
            lambda a:a['order'].update(orderId=None),
            lambda a:a['order'].update(type='MARKET')]
        for change in changes:
            args = verified_fixture(); change(args)
            self.assertEqual(build_verified_fill_intent(**args)['status'],'REJECTED')

    def test_no_expiry_renewal_or_recomputed_target(self):
        args = verified_fixture(); args['submitted_at_ms'] = args['signal_plan']['expires_at_ms']
        self.assertEqual(build_verified_fill_intent(**args)['status'],'REJECTED')
        args = verified_fixture(); args['binding']['protection_spec']['target_price'] = '999'
        args['binding']['binding_hash'] = digest({k:v for k,v in args['binding'].items() if k!='binding_hash'})
        self.assertEqual(build_verified_fill_intent(**args)['reason'],'successor_original_geometry_changed')

    def test_existing_v4_protection_and_lifecycle_accept_new_owner_no_io(self):
        from execution_layer_v4 import lifecycle_reconcile_once as lifecycle
        from execution_layer_v4 import protect_position_once as protection
        for side in ('long','short'):
            args = verified_fixture(side)
            intent = build_verified_fill_intent(**args)['intent']
            plan = lifecycle.normalize_intent_plan(intent)
            self.assertEqual(plan['engine'], 'cpc_successor_entry_v2')
            self.assertEqual(plan['entry'], args['position']['entryPrice'])
            protective = protection.protection_plan(intent, {})
            self.assertEqual(str(protective['stop_loss']['stopPrice']), args['signal_plan']['stop_price'])
            self.assertEqual(str(protective['take_profit_1']['stopPrice']), args['signal_plan']['target_price'])
            self.assertEqual(protective['take_profit_1']['partial_pct'], 1)
            matched = dict(position=args['position'], side=side)
            with patch.object(protection, 'load_symbol_rules', return_value={args['position']['symbol']:
                              dict(step_size=Decimal('.001'), min_qty=Decimal('.001'))}):
                qty1,qty2 = protection.split_tp_quantities({},intent,matched)
            self.assertEqual(Decimal(qty1),abs(Decimal(args['position']['positionAmt'])))
            self.assertEqual(Decimal(qty2),0)
            orders = [dict(symbol=args['position']['symbol'],clientAlgoId=protective['stop_loss']['newClientOrderId'])]
            self.assertEqual(lifecycle.find_order_bound_intent_plan(args['position'],[plan],orders),plan)


if __name__ == '__main__': unittest.main()
