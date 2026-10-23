import unittest
from tools.analyze_successor_short_cluster import breadth,pressure


def receipt(symbol,open_,close,at):
    return dict(receipt=dict(symbol=symbol,open=open_,close=close,received_at_ms=at))


class ClusterTests(unittest.TestCase):
    def test_future_receipt_not_available_to_entry_context(self):
        rows=[receipt('BTCUSDT','100','101',11),receipt('ETHUSDT','100','99',20)]
        known=breadth(rows,15)
        self.assertEqual((known['observed_symbols'],known['up'],known['down']),(1,1,0))
        self.assertEqual(breadth(rows)['observed_symbols'],2)

    def test_missing_btc_not_silently_flat(self):
        self.assertIsNone(breadth([receipt('ETHUSDT','100','99',11)],15)['btc_bar_return_bp'])

    def test_exact_breadth_and_even_median(self):
        r=breadth([receipt('BTCUSDT','100','102',11),receipt('ETHUSDT','100','99',11)])
        self.assertEqual(r['median_bar_return_bp'],'50.00')
        self.assertEqual((r['up'],r['down']), (1,1))

    def test_duplicate_symbol_rejected(self):
        with self.assertRaises(ValueError):breadth([receipt('BTCUSDT','100','101',1)]*2)

    def test_pressure_opposed_aligned_and_missing(self):
        def b(delta):return dict(quality='OK',values=dict(quote_volume='100',signed_quote_delta=delta))
        self.assertEqual(pressure([b('-20')])['alignment'],'ALIGNED')
        self.assertEqual(pressure([b('20')])['alignment'],'OPPOSED')
        self.assertEqual(pressure([dict(quality='MISSING')])['state'],'UNKNOWN')
        self.assertEqual(pressure([])['state'],'UNKNOWN')

    def test_weighted_multi_bar_pressure_not_sign_vote(self):
        rows=[dict(quality='OK',values=dict(quote_volume='100',signed_quote_delta='-90')),
            dict(quality='OK',values=dict(quote_volume='10',signed_quote_delta='5'))]
        self.assertEqual(pressure(rows)['aligned_short_fraction'],'0.7727272727272727272727272727')


if __name__=='__main__':unittest.main()
