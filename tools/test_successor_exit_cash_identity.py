import unittest
from tools.successor_exit_cash_identity import verify


class ExitCashTests(unittest.TestCase):
    def inputs(self):
        return (dict(symbol='COTIUSDT', side='short', qty='8731', realized_pnl_usdt='-0.62730800'),
                dict(executedQty='8731', cumQuote='99.3849730'),
                [dict(orderId=1, symbol='COTIUSDT', side='BUY', executedQty='8731',
                      cumQuote='100.0122810', avgPrice='0.0114548')])

    def test_rounded_average_does_not_change_cash(self):
        r, e, x = self.inputs()
        result = verify(r,e,x)
        self.assertEqual(result['gross_from_executed_cash'], '-0.6273080')
        self.assertTrue(result['orders'][0]['rounded_summary_differs'])

    def test_corrupt_cash_not_tolerated(self):
        r,e,x = self.inputs(); r['realized_pnl_usdt']='-0.62730799'
        with self.assertRaisesRegex(ValueError,'executed_cash_gross_identity'):
            verify(r,e,x)

    def test_wrong_side_rejected(self):
        r,e,x = self.inputs(); x[0]['side']='SELL'
        with self.assertRaisesRegex(ValueError,'exit_symbol_side'):
            verify(r,e,x)

    def test_wrong_summary_rejected(self):
        r,e,x = self.inputs(); x[0]['avgPrice']='0.0114549'
        with self.assertRaisesRegex(ValueError,'exit_average_inconsistent_with_cash'):
            verify(r,e,x)

    def test_duplicate_exit_rejected(self):
        r,e,x = self.inputs()
        with self.assertRaisesRegex(ValueError,'duplicate_exit_order'):
            verify(r,e,x+x)

    def test_missing_exit_rejected(self):
        r,e,x = self.inputs()
        with self.assertRaisesRegex(ValueError,'exit_quantity_conservation'):
            verify(r,e,[])


if __name__ == '__main__':
    unittest.main()
