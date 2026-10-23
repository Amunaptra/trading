from decimal import Decimal as D
import unittest
from tools.screen_lagged_funding_prices_20261017 import evaluate


def fixture(side='short'):
    plan=dict(candidate='fixed',symbol='AAAUSDT',side=side,entry_ms=300000,exit_ms=900000,
              eligible_for_execution=False,runtime_authority='NONE',execution_authority='NONE')
    rate=dict(candidate='fixed',symbol='AAAUSDT',side=side,quality='ONE_OBSERVED_TARGET',
              observed_payments=[dict(timestamp=600001,funding_rate='.002')])
    prices={('AAAUSDT',t):[dict(open_time=t,close_time=t+299999,open=p)]
            for t,p in [(300000,'100'),(600000,'100'),(900000,'90')]}
    return [plan],[rate],prices


class PriceScreenTest(unittest.TestCase):
    def test_linear_short_fixed_quantity_not_reciprocal(self):
        row=evaluate(*fixture())['rows'][0]['returns']['5']
        self.assertEqual(D(row['price']),D('.1'))
        self.assertEqual(D(row['funding_proxy']),D('.002'))
        self.assertEqual(D(row['friction']),D('.00095'))
        self.assertEqual(D(row['net_proxy']),D('.10105'))

    def test_long_pays_positive_funding_and_price_loss(self):
        row=evaluate(*fixture('long'))['rows'][0]['returns']['5']
        self.assertEqual(D(row['net_proxy']),D('-.10295'))

    def test_missing_open_is_not_next_available_fill(self):
        plans,rates,prices=fixture();prices.pop(('AAAUSDT',300000))
        result=evaluate(plans,rates,prices)
        self.assertEqual(result['quality_counts'],{'PRICE_UNAVAILABLE':1})
        self.assertIsNone(result['rows'][0]['returns'])

    def test_duplicate_open_is_unknown_not_last_wins(self):
        plans,rates,prices=fixture();prices[('AAAUSDT',300000)]*=2
        result=evaluate(plans,rates,prices)
        self.assertEqual(result['rows'][0]['missing_or_invalid_prices'][0]['reason'],'DUPLICATE_PRICE')

    def test_missing_funding_keeps_selected_identity(self):
        plans,rates,prices=fixture();rates[0]['quality']='NO_OBSERVED_PAYMENT_UNKNOWN';rates[0]['observed_payments']=[]
        result=evaluate(plans,rates,prices)
        self.assertEqual(result['selected_count'],1)
        self.assertEqual(result['scenarios']['5']['observed_candidates'],0)
        self.assertFalse(result['promotion_eligible'])

    def test_payment_price_proxy_has_explicit_quantity_basis(self):
        plans,rates,prices=fixture();prices[('AAAUSDT',600000)][0]['open']='120'
        row=evaluate(plans,rates,prices)['rows'][0]['returns']['5']
        self.assertEqual(D(row['funding_proxy']),D('.0024'))


if __name__=='__main__':unittest.main()
