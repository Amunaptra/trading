import unittest
from copy import deepcopy
from tools.analyze_successor_impulse_origin import measure
from tools.test_successor_impulse_origin import bar


class AnalysisTests(unittest.TestCase):
    def fixture(self):
        rows=[dict(bar(n),received_at_ms=3000000) for n in range(8)]
        return dict(candidate='a',symbol='X',side='long',outcome='stop',net='-1',
            conflicting_close_times=[],causal_pre_bars=rows,pattern=dict(signal_close_time=2399999,
                as_of_ms=3000000,route='CLOSED_5M_BREAKOUT',first_breakout_close_time=2399999,
                entry_extension_r=.2))

    def test_missing_origin_not_zero_age(self):
        result=measure(self.fixture())
        self.assertEqual(result['origin']['status'],'NO_CAUSAL_TWO_TURN_LEG_OBSERVED')
        self.assertNotIn('bars_since_origin',result['origin'])

    def test_future_receipt_conflict_gap_each_unknown(self):
        for mutation in ('receipt','conflict','gap'):
            r=self.fixture()
            if mutation=='receipt':r['causal_pre_bars'][0]['received_at_ms']=3000001
            if mutation=='conflict':r['conflicting_close_times']=[299999]
            if mutation=='gap':del r['causal_pre_bars'][2]
            with self.assertRaises(ValueError):measure(r)

    def test_change_stop_and_outcome_not_origin(self):
        r=self.fixture();before=measure(r);changed=deepcopy(r)
        changed.update(outcome='tp1',net='2')
        changed['pattern'].update(stop_price=90,entry_extension_r=.9)
        self.assertEqual(before['origin'],measure(changed)['origin'])

    def test_duplicate_clock_not_silently_collapsed(self):
        r=self.fixture();r['causal_pre_bars'].append(dict(r['causal_pre_bars'][0]))
        with self.assertRaisesRegex(ValueError,'duplicate'):measure(r)


if __name__=='__main__':unittest.main()
