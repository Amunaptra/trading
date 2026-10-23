import copy
import unittest
from tools.replay_successor_event_range import measure,analyze
from tools.test_successor_event_range import stream,FIVE


def fixture():
    bars=stream()
    return dict(candidate='test',symbol='TESTUSDT',side='long',conflicting_close_times=[],
        causal_pre_bars=bars,pattern={'signal_close_time':bars[8]['close_time']})


class DiscoveryReplayTests(unittest.TestCase):
    def test_future_and_outcome_changes_cannot_select_discovery(self):
        row=fixture();expected=measure(row)
        self.assertTrue(expected['same_side_cross_at_original_signal'])
        row.update(outcome='tp1',net='999')
        row['causal_pre_bars'][-1].update(high=999,close=800)
        self.assertEqual(expected,measure(row))
        self.assertTrue(expected['restart_equivalent'])

    def test_conflict_and_gap_are_unknown_not_negative_trade(self):
        row=fixture();row['conflicting_close_times']=[row['pattern']['signal_close_time']]
        self.assertEqual(analyze({'rows':[row]})['comparables'],0)
        row=fixture();row['causal_pre_bars'].pop(3)
        result=analyze({'rows':[row]})
        self.assertEqual(result['comparables'],0);self.assertEqual(result['unavailable'][0]['reason'],'bar_gap_or_reorder')

    def test_original_hour_decision_and_stop_do_not_control_discovery(self):
        row=fixture();expected=measure(row)
        row['pattern'].update(decision_time=12*FIVE-1,stop_price=1,risk_distance=999)
        self.assertEqual(expected,measure(row))
        self.assertFalse(analyze({'rows':[row]})['economic_validation'])

if __name__=='__main__':unittest.main()
