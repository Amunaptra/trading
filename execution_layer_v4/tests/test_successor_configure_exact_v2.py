"""Fresh exact configuration, no redundant POSTs and no write retry/fallback."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway


def config(symbol='ETHUSDT',margin='ISOLATED',leverage=20):
    return dict(ok=True,data=[dict(symbol=symbol,marginType=margin,leverage=leverage)])


class ExactConfigureTests(unittest.TestCase):
    def gateway(self,values):
        gateway=DemoGateway.__new__(DemoGateway)
        gateway.pool=ThreadPoolExecutor(max_workers=7)
        self.addCleanup(gateway.pool.shutdown,wait=True)
        gateway.client=SimpleNamespace(demo_get=Mock(side_effect=values),
            set_margin_type=Mock(return_value=dict(ok=True,data={})),
            set_leverage=Mock(return_value=dict(ok=True,data={})))
        return gateway

    def test_already_correct_fresh_read_no_configuration_posts(self):
        g=self.gateway([config()]);result=g.configure('ETHUSDT',20)
        self.assertEqual(result['status'],'VERIFIED_ALREADY_CONFIGURED')
        self.assertEqual(result['configuration_writes'],0)
        g.client.demo_get.assert_called_once_with('/fapi/v1/symbolConfig',{'symbol':'ETHUSDT'})
        g.client.set_margin_type.assert_not_called();g.client.set_leverage.assert_not_called()

    def test_both_wrong_only_one_post_each_then_readback(self):
        g=self.gateway([config(margin='CROSSED',leverage='10'),config()])
        result=g.configure('ETHUSDT',20)
        self.assertEqual(result['configuration_writes'],2)
        self.assertEqual(result['authenticated_config_reads'],2)
        g.client.set_margin_type.assert_called_once_with('ETHUSDT','ISOLATED')
        g.client.set_leverage.assert_called_once_with('ETHUSDT',20)

    def test_only_leverage_changes(self):
        g=self.gateway([config(leverage=10),config()]);g.configure('ETHUSDT',20)
        g.client.set_margin_type.assert_not_called();g.client.set_leverage.assert_called_once()

    def test_only_margin_changes(self):
        g=self.gateway([config(margin='CROSSED'),config()]);g.configure('ETHUSDT',20)
        g.client.set_leverage.assert_not_called();g.client.set_margin_type.assert_called_once()

    def test_initial_read_failure_never_writes_or_uses_cached_success(self):
        g=self.gateway([config(),dict(ok=False,error=dict(code='ConnectionError'))])
        g.configure('ETHUSDT',20)
        with self.assertRaisesRegex(ValueError,'ConnectionError'):g.configure('ETHUSDT',20)
        g.client.set_margin_type.assert_not_called();g.client.set_leverage.assert_not_called()

    def test_rejected_configuration_ack_is_not_success_or_retried(self):
        g=self.gateway([config(leverage=10)])
        g.client.set_leverage.return_value=dict(ok=False,error=dict(code=-1007))
        with self.assertRaisesRegex(ValueError,'-1007'):g.configure('ETHUSDT',20)
        g.client.set_leverage.assert_called_once();self.assertEqual(g.client.demo_get.call_count,1)

    def test_lost_settings_ack_never_resubmitted(self):
        g=self.gateway([config(leverage=10)]);g.client.set_leverage.side_effect=TimeoutError('controlled')
        with self.assertRaises(TimeoutError):g.configure('ETHUSDT',20)
        g.client.set_leverage.assert_called_once();self.assertEqual(g.client.demo_get.call_count,1)

    def test_ack_without_matching_readback_is_rejected(self):
        g=self.gateway([config(leverage=10),config(leverage=10)])
        with self.assertRaisesRegex(ValueError,'not_verified'):g.configure('ETHUSDT',20)

    def test_malformed_duplicate_wrong_symbol_or_unknown_values_never_write(self):
        cases=[dict(ok=True,data=None),dict(ok=True,data=[None]),config(symbol='XRPUSDT'),
            dict(ok=True,data=config()['data']*2),config(margin='UNKNOWN'),config(leverage=True),
            config(leverage='20.0'),config(leverage=-1),config(leverage=126)]
        for value in cases:
            with self.subTest(value=value):
                g=self.gateway([value])
                with self.assertRaises(ValueError):g.configure('ETHUSDT',20)
                g.client.set_margin_type.assert_not_called();g.client.set_leverage.assert_not_called()

    def test_concurrent_symbols_remain_exact_and_independent(self):
        g=self.gateway([]);barrier=threading.Barrier(2)
        def read(path,params):
            barrier.wait(timeout=2)
            return config(symbol=params['symbol'])
        g.client.demo_get.side_effect=read
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda symbol:g.configure(symbol,20),('ETHUSDT','TRXUSDT')))
        self.assertEqual([r['symbol'] for r in results],['ETHUSDT','TRXUSDT'])
        g.client.set_margin_type.assert_not_called();g.client.set_leverage.assert_not_called()

    def test_target_operator_range_checked_before_network(self):
        g=self.gateway([])
        for leverage in (4,21,True,'20'):
            with self.assertRaises(ValueError):g.configure('ETHUSDT',leverage)
        g.client.demo_get.assert_not_called()

    def test_unconfigured_demo_zero_requires_both_writes_and_exact_readback(self):
        g=self.gateway([config(margin='CROSSED',leverage=0),config()])
        out=g.configure('ETHUSDT',20)
        self.assertEqual(out['configuration_writes'],2)
        g.client.set_margin_type.assert_called_once_with('ETHUSDT','ISOLATED')
        g.client.set_leverage.assert_called_once_with('ETHUSDT',20)
        self.assertEqual(g.client.demo_get.call_count,2)

    def test_zero_isolated_still_requires_leverage_write(self):
        g=self.gateway([config(leverage='0'),config()])
        out=g.configure('ETHUSDT',20)
        self.assertEqual(out['configuration_writes'],1)
        g.client.set_leverage.assert_called_once_with('ETHUSDT',20)
        g.client.set_margin_type.assert_not_called()

    def test_zero_readback_never_grants_entry_or_retries_setting_write(self):
        g=self.gateway([config(leverage=0),config(leverage=0)])
        with self.assertRaisesRegex(ValueError,'demo_symbol_config_invalid'):
            g.configure('ETHUSDT',20)
        g.client.set_leverage.assert_called_once()
        self.assertEqual(g.client.demo_get.call_count,2)


if __name__=='__main__':unittest.main()
