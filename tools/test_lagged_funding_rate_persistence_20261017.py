import unittest
from tools.check_lagged_funding_rate_persistence_20261017 import assess


def plan(side='short'):
    return dict(candidate='fixed',symbol='AAAUSDT',side=side,entry_ms=100,exit_ms=200,lag_funding_rate='.002',
                eligible_for_execution=False,runtime_authority='NONE',execution_authority='NONE')


class RatePersistenceTest(unittest.TestCase):
    def test_short_receives_positive_rate(self):
        result=assess([plan()],[dict(symbol='AAAUSDT',timestamp=150,funding_rate='.003')])
        self.assertEqual(result['conditional_mean_receiver_rate_bps'],'30.000')
        self.assertFalse(result['actual_funding_cash_computed'])

    def test_long_can_pay_after_sign_reversal_no_side_flip(self):
        result=assess([plan('long')],[dict(symbol='AAAUSDT',timestamp=150,funding_rate='.003')])
        self.assertEqual(result['negative_paying_rate_count'],1)
        self.assertEqual(result['rows'][0]['side'],'long')

    def test_missing_is_unknown_not_zero(self):
        result=assess([plan()],[])
        self.assertIsNone(result['conditional_mean_receiver_rate_bps'])
        self.assertEqual(result['quality_counts'],{'NO_OBSERVED_PAYMENT_UNKNOWN':1})

    def test_exact_boundary_unknown(self):
        result=assess([plan()],[dict(symbol='AAAUSDT',timestamp=100,funding_rate='.003')])
        self.assertEqual(result['quality_counts'],{'BOUNDARY_TIMING_UNKNOWN':1})

    def test_multiple_payments_not_silently_summed(self):
        result=assess([plan()],[dict(symbol='AAAUSDT',timestamp=t,funding_rate='.003') for t in (140,160)])
        self.assertEqual(result['quality_counts'],{'MULTIPLE_OBSERVED_PAYMENTS':1})
        self.assertEqual(len(result['rows'][0]['observed_payments']),2)


if __name__=='__main__':unittest.main()
