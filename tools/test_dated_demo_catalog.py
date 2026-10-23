import unittest
from tools.probe_dated_demo_catalog import summarize


class DemoCatalogTests(unittest.TestCase):
    def test_perpetual_is_not_dated(self):
        p=dict(serverTime=1,symbols=[dict(symbol='BTCUSDT',baseAsset='BTC',quoteAsset='USDT',contractType='PERPETUAL')])
        self.assertEqual(summarize(p)['btc_eth_dated_instruments'],[])

    def test_metadata_never_proves_execution_authority(self):
        p=dict(serverTime=1,symbols=[dict(symbol='BTCUSDT_261225',baseAsset='BTC',quoteAsset='USDT',contractType='CURRENT_QUARTER',status='TRADING')])
        result=summarize(p)
        self.assertEqual(len(result['btc_eth_dated_instruments']),1)
        self.assertFalse(result['paired_execution_supported'])
        self.assertFalse(result['account_permissions_verified'])

    def test_error_response_not_absence(self):
        with self.assertRaisesRegex(ValueError,'exchange_metadata_schema'):
            summarize(dict(code=-1000,msg='error'))


if __name__=='__main__':
    unittest.main()
