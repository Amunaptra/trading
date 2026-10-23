from decimal import Decimal as D
from unittest import TestCase
from execution_layer_v4.profit_lock_mirror_once import usdt_profit_lock_candidate


class FeeProfileTests(TestCase):
    def compute(self,profile='5m',fees=None,scalar=None):
        cfg=dict(enabled=True,fee_buffer_usdt_by_timeframe=fees or {})
        if scalar is not None:cfg['fee_buffer_usdt']=scalar
        plan=dict(symbol='TESTUSDT',engine='cpc_successor_entry_v2',timeframe=profile,initial_stop='99',stop='99')
        return usdt_profit_lock_candidate(dict(profit_lock_mirror=dict(usdt_profit_lock=cfg)),plan,
            'long',D(100),D('101.25'),D(99),D(1),D('0.0001'))

    def test_missing_timeframe_uses_configured_default_not_zero(self):
        result=self.compute(fees={'default':'0.08'})
        self.assertEqual(D(result['fee_buffer_usdt']),D('0.08'))
        self.assertFalse(result['active'])  # 1.25 gross - .08 < existing1.20 net trigger

    def test_explicit_zero_not_replaced_by_default(self):
        result=self.compute(fees={'5m':'0','default':'0.08'})
        self.assertEqual(D(result['fee_buffer_usdt']),D(0));self.assertTrue(result['active'])

    def test_explicit_timeframe_retains_priority(self):
        result=self.compute(profile='1h',fees={'1h':'0.10','default':'0.08'},scalar='0.20')
        self.assertEqual(D(result['fee_buffer_usdt']),D('0.10'))

    def test_legacy_scalar_and_absent_config_remain_supported(self):
        self.assertEqual(D(self.compute(scalar='0.12')['fee_buffer_usdt']),D('0.12'))
        self.assertEqual(D(self.compute()['fee_buffer_usdt']),D(0))
