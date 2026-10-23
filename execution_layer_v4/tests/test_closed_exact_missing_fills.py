from copy import deepcopy
import unittest
from execution_layer_v4 import sync_closed_trades_once as m


class MissingExitFillTests(unittest.TestCase):
    def setUp(self):
        self.hint = {'orderId': 2}
        self.fill = dict(id=7, orderId=2, symbol='ETHUSDT', side='SELL', time=2000,
                         qty='.04', price='2491.11', realizedPnl='-.0052',
                         commission='.03985776', commissionAsset='USDT')

    def verify(self, fills, side='long'):
        return m.verified_missing_exit_fills(fills, self.hint, 'ETHUSDT', side, m.dec('.04'), 1000, 3000)

    def test_exact_full_authenticated_fill(self):
        self.assertEqual(self.verify([self.fill]), [self.fill])

    def test_identity_window_quantity_and_accounting_fail_closed(self):
        for key, value in [('id',None),('orderId',3),('symbol','OTHER'),('side','BUY'),
                           ('time',999),('time',3000),('qty','.02'),('price','0'),
                           ('realizedPnl',None),('commission',None),('commissionAsset',None)]:
            with self.subTest(key=key,value=value):
                self.assertEqual(self.verify([dict(self.fill, **{key:value})]), [])

    def test_duplicate_and_missing_payload_rejected(self):
        for fills in (None, {}, [], [self.fill, self.fill], [None]):
            self.assertEqual(self.verify(fills), [])

    def test_multi_fill_and_zero_pnl_preserve_costs(self):
        first=dict(self.fill, qty='.02', realizedPnl='0')
        second=dict(self.fill, id=8, qty='.02')
        fills=[first,second]
        before=deepcopy(fills)
        self.assertEqual(self.verify(fills), before)
        self.assertEqual(fills, before)

    def test_short_requires_buy(self):
        self.assertEqual(self.verify([self.fill], side='short'), [])
        fill=dict(self.fill,side='BUY')
        self.assertEqual(self.verify([fill],side='short'),[fill])
