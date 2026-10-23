import copy
import unittest
from tools.analyze_successor_base_anatomy import measure, analyze
from tools.test_analyze_successor_entry_phase import sample
from tools.analyze_successor_entry_phase import FIVE


def fixture():
    row=sample()
    earlier=[dict(close_time=(i+1)*FIVE-1,open=100,high=102,low=99,close=101) for i in range(-13,0)]
    row['causal_pre_bars']=earlier+row['causal_pre_bars']
    return row


class AnatomyTests(unittest.TestCase):
    def test_future_exclusion(self):
        row=fixture(); before=measure(row)
        row['causal_pre_bars'].append(dict(close_time=14*FIVE-1,open=1,high=999,low=1,close=99))
        self.assertEqual(before,measure(row))

    def test_risk_does_not_change_base_or_signal_price_anatomy(self):
        row=fixture(); a=measure(row)
        row['pattern'].update(risk_distance=6,entry_extension_r=1/6)
        b=measure(row)
        for key in ('base_range_over_prior_base','base_tr_over_prior_tr','signal_range_over_pre12_tr',
            'signal_adverse_wick_fraction','signal_favorable_close_location'):
            self.assertEqual(a[key],b[key])
        self.assertEqual(2*a['signal_stop_distance_over_pre12_tr'],b['signal_stop_distance_over_pre12_tr'])

    def test_missing_prior_window_is_unknown(self):
        result=analyze(dict(rows=[sample()]))
        self.assertEqual([],result['rows'])
        self.assertEqual('prior_base_history_missing',result['unavailable'][0]['reason'])

    def test_base_equal_volatility_ratios_are_one(self):
        r=measure(fixture())
        self.assertEqual(1,r['base_range_over_prior_base'])
        self.assertEqual(1,r['base_tr_over_prior_tr'])

    def test_causal_conflict_not_silently_accepted(self):
        row=fixture();row['conflicting_close_times']=[row['pattern']['signal_close_time']]
        with self.assertRaisesRegex(ValueError,'causal_price_conflict'):
            measure(row)

    def test_older_prior_ohlc_is_validated(self):
        row=fixture();row['causal_pre_bars'][0]['high']=float('inf')
        with self.assertRaisesRegex(ValueError,'prior_history_ohlc_invalid'):
            measure(row)

if __name__=='__main__': unittest.main()
