from copy import deepcopy
from decimal import Decimal as D
import unittest
from tools.successor_entry_cash_identity import verify


class EntryCashIdentityTests(unittest.TestCase):
    def fixture(self):
        order=dict(executedQty='132.4',avgPrice='0.11376639',cumQuote='15.06267000',status='EXPIRED')
        row=dict(qty='132.4',entry_price=str(D(order['cumQuote'])/D(order['executedQty'])))
        return row,order

    def test_partial_expired_exact_cash_vwap_is_valid(self):
        r,o=self.fixture();p=verify(r,o)
        self.assertEqual(p['canonical_basis'],'EXECUTED_QUOTE_VWAP')
        self.assertTrue(p['order_summary_differs_from_exact_vwap'])

    def test_explicit_quantized_canonical_legacy_is_distinguished(self):
        r,o=self.fixture();r['entry_price']=o['avgPrice']
        self.assertEqual(verify(r,o)['canonical_basis'],'QUANTIZED_ORDER_SUMMARY')

    def test_actual_wrong_cash_price_qty_not_hidden_by_epsilon(self):
        for key,value in (('cumQuote','15.2'),('avgPrice','1'),('executedQty','1')):
            r,o=self.fixture();o[key]=value
            with self.assertRaises(ValueError):verify(r,o)
        r,o=self.fixture();r['entry_price']='0.113766391'
        with self.assertRaises(ValueError):verify(r,o)

    def test_zero_unknown_nonfinite_unfilled_rejected(self):
        for key,value in (('executedQty','0'),('cumQuote','NaN'),('avgPrice','Infinity')):
            r,o=self.fixture();o[key]=value
            with self.assertRaises(ValueError):verify(r,o)


if __name__=='__main__':unittest.main()
