from decimal import Decimal
import unittest
from tools.select_successor_capacity_symbols import select


class SelectorTests(unittest.TestCase):
    def fixture(self):
        symbols=['FIX%dUSDT'%i for i in range(14)]
        info=dict(symbols=[dict(symbol=s,status='TRADING',contractType='PERPETUAL',
            filters=[dict(filterType='MIN_NOTIONAL',notional='5')]) for s in symbols])
        quotes=[dict(symbol=s,bidPrice='100',askPrice='100.1',bidQty='2',askQty='2') for s in symbols]
        return info,quotes,set(symbols)

    def test_full_scope_keeps_membership_and_original_spread_and_depth(self):
        info,quotes,members=self.fixture()
        members.remove('FIX0USDT');quotes[1]['askPrice']='102';quotes[2]['bidQty']='.1'
        result=select(info,quotes,members,Decimal(20),full_scope=True)
        self.assertEqual(10,len(result))
        self.assertTrue(all(r['symbol'] not in {'FIX0USDT','FIX1USDT','FIX2USDT'} for r in result))

    def test_full_scope_does_not_admit_inactive_or_high_minimum(self):
        info,quotes,members=self.fixture()
        info['symbols'][0]['status']='PENDING_TRADING'
        info['symbols'][1]['filters'][0]['notional']='100'
        result=select(info,quotes,members,Decimal(20),full_scope=True)
        self.assertNotIn('FIX0USDT',{r['symbol'] for r in result})
        self.assertNotIn('FIX1USDT',{r['symbol'] for r in result})

    def test_default_major_fixture_pool_is_unchanged(self):
        with self.assertRaisesRegex(ValueError,'fewer_than_ten'):
            select(*self.fixture(),Decimal(20))

    def test_not_enough_compatible_symbols_is_not_filled_with_bad_quotes(self):
        info,quotes,members=self.fixture()
        for row in quotes[:5]:row['askPrice']='110'
        with self.assertRaisesRegex(ValueError,'fewer_than_ten'):
            select(info,quotes,members,Decimal(20),full_scope=True)


if __name__=='__main__':unittest.main()
