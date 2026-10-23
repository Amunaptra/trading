import unittest
from decimal import Decimal
from tools.summarize_successor_uncapped_tail_units import summarize_units


class UnitTest(unittest.TestCase):
    def test_r_is_not_price_return(self):
        rows=[dict(side='long',symbol='X',reference=100,stop=99.99,signal_close_time=1,
                   capped=dict(r='2'),uncapped=dict(r='100'))]
        result=summarize_units(rows,'long','uncapped')
        self.assertEqual(Decimal(result['mean_gross_return_fraction']),Decimal('0.01'))
        self.assertEqual(Decimal(result['mean_gross_basis_points']),Decimal('100'))

    def test_common_known(self):
        rows=[dict(side='short',symbol='X',reference=100,stop=110,signal_close_time=1,
                   capped=dict(r=None),uncapped=dict(r='20'))]
        self.assertEqual(summarize_units(rows,'short','uncapped')['common_known'],0)


if __name__=='__main__':unittest.main()
