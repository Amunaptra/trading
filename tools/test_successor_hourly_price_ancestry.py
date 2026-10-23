from copy import deepcopy
import unittest
from tools.audit_successor_hourly_price_ancestry import measure,FIVE,HOUR


class AncestryTests(unittest.TestCase):
    def fixture(self,side='long'):
        decision=6*HOUR-1;signal=decision+FIVE
        bars=[dict(close_time=i*FIVE-1,received_at_ms=i*FIVE,open=100,high=101,low=99,close=100) for i in range(1,75)]
        for b in bars:
            if b['close_time']>decision-HOUR:
                b.update(open=102 if side=='long' else 98,high=103 if side=='long' else 99,
                         low=101 if side=='long' else 97,close=102 if side=='long' else 98)
        bars[72].update(high=105 if side=='long' else 99,low=101 if side=='long' else 95,close=104 if side=='long' else 96)
        return dict(candidate='c',symbol='X',side=side,outcome='stop',net='-1',causal_pre_bars=bars,
            conflicting_close_times=[],pattern=dict(decision_time=decision,signal_close_time=signal,
                as_of_ms=signal+1,first_breakout_close_time=signal,frozen_breakout_level=103 if side=='long' else 97,
                route='CLOSED_5M_BREAKOUT'))

    def test_untraded_old_cross_both_sides(self):
        for side in ('long','short'):
            r=measure(self.fixture(side))
            self.assertTrue(r['observed_surviving_earlier_hour_cross'])
            self.assertEqual(r['earlier_hourly_crossings'][0]['age_at_signal_minutes'],60)

    def test_failure_is_not_continuity(self):
        row=self.fixture();row['causal_pre_bars'][65].update(open=100,high=101,low=99,close=100)
        self.assertEqual(measure(row)['earlier_hourly_crossings'][0]['state'],'OLD_LEVEL_FAILED')

    def test_gap_is_unknown(self):
        row=self.fixture();row['causal_pre_bars'].pop(55)
        self.assertEqual(measure(row)['classification'],'UNKNOWN_INCOMPLETE_HISTORY')

    def test_future_invisible_and_input_immutable(self):
        row=self.fixture();copy=deepcopy(row);r=measure(row)
        self.assertEqual(row,copy)
        row['causal_pre_bars'][-1].update(close=10000,high=10000)
        self.assertEqual(measure(row),r)

    def test_price_conflict_is_unknown(self):
        row=self.fixture();row['conflicting_close_times']=[row['pattern']['decision_time']-13*FIVE]
        self.assertEqual(measure(row)['classification'],'UNKNOWN_INCOMPLETE_HISTORY')

    def test_cutoff_rejects_post_received_prices(self):
        row=self.fixture();row['causal_pre_bars'][55]['received_at_ms']=10**15
        with self.assertRaises(ValueError):measure(row)


if __name__=='__main__':unittest.main()
