"""Regression for actual SKR LIMIT6074 accepted / MARKETmax5000 rejected."""
from unittest import TestCase
from execution_layer_v4.successor_demo_gateway_v2 import protection_compatible_lot


class ProtectionLotTests(TestCase):
    def filters(self,**market):
        return dict(LOT_SIZE=dict(minQty='1',maxQty='50000',stepSize='1'),
            MARKET_LOT_SIZE=dict(minQty='1',maxQty='5000',stepSize='1',**market))

    def test_actual_skr_cap_is_market_not_limit(self):
        self.assertEqual(protection_compatible_lot(self.filters())['maxQty'],'5000')

    def test_binding_reduces_both_sides_without_moving_stop_target_or_deadline(self):
        from execution_layer_v4.tests.test_successor_demo_binding_v2 import fixture
        from execution_layer_v4.src.successor_demo_binding_v2 import prepare_demo_binding
        from decimal import Decimal
        for side in ('long','short'):
            args=fixture(side)[2];args['rules']['max_qty']='0.1'
            result=prepare_demo_binding(**args)
            self.assertEqual(result['status'],'DEMO_BINDING_DRAFT_READY',result)
            binding=result['binding']
            self.assertEqual(Decimal(binding['entry_request']['quantity']),Decimal('0.1'))
            self.assertEqual(binding['protection_spec']['stop_price'],args['signal_plan']['stop_price'])
            self.assertEqual(binding['protection_spec']['target_price'],args['signal_plan']['target_price'])
            self.assertEqual(binding['expires_at_ms'],args['signal_plan']['expires_at_ms'])

    def test_same_limits_stay_same(self):
        f=self.filters();f['MARKET_LOT_SIZE']=dict(f['LOT_SIZE'])
        self.assertEqual(protection_compatible_lot(f),f['LOT_SIZE'])

    def test_market_minimum_is_enforced(self):
        f=self.filters();f['MARKET_LOT_SIZE']['minQty']='20'
        self.assertEqual(protection_compatible_lot(f)['minQty'],'20')

    def test_common_step_uses_lcm_not_larger_step(self):
        f=self.filters();f['LOT_SIZE']['stepSize']='0.2';f['MARKET_LOT_SIZE']['stepSize']='0.3'
        self.assertEqual(protection_compatible_lot(f)['stepSize'],'0.6')

    def test_bounds_are_rounded_to_common_step(self):
        f=self.filters();f['LOT_SIZE'].update(minQty='1.1',stepSize='0.2')
        f['MARKET_LOT_SIZE'].update(maxQty='4.1',stepSize='0.3')
        r=protection_compatible_lot(f);self.assertEqual((r['minQty'],r['maxQty']),('1.2','3.6'))

    def test_missing_market_rules_fail_before_any_order(self):
        f=self.filters();f.pop('MARKET_LOT_SIZE')
        with self.assertRaisesRegex(ValueError,'protection_lot_required'):protection_compatible_lot(f)

    def test_invalid_rules_fail_closed(self):
        for value in ('NaN','Infinity','-1','0'):
            f=self.filters();f['MARKET_LOT_SIZE']['maxQty']=value
            with self.assertRaises(ValueError):protection_compatible_lot(f)

    def test_disjoint_bounds_fail_closed(self):
        f=self.filters();f['LOT_SIZE']['minQty']='6000'
        with self.assertRaises(ValueError):protection_compatible_lot(f)

    def test_step_precision_is_bounded(self):
        f=self.filters();f['MARKET_LOT_SIZE']['stepSize']='1e-30'
        with self.assertRaises(ValueError):protection_compatible_lot(f)
