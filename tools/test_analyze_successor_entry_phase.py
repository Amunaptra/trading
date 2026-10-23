import copy
import unittest

from tools.analyze_successor_entry_phase import FIVE, analyze, measure


def sample():
    bars = [dict(close_time=(i+1)*FIVE-1, open=100, high=102, low=99, close=101) for i in range(12)]
    end = 13*FIVE-1
    bars.append(dict(close_time=end, open=101, high=104, low=100, close=103))
    return dict(candidate='fixture', symbol='TESTUSDT', side='long', outcome='stop', net='-1',
        causal_pre_bars=bars, pattern=dict(decision_time=12*FIVE-1, signal_close_time=end,
            frozen_breakout_level=102, signal_reference=103, risk_distance=3,
            entry_extension_r=1/3, first_breakout_close_time=end, route='CLOSED_5M_BREAKOUT'))


class PhaseTests(unittest.TestCase):
    def test_wider_stop_changes_r_not_price_phase(self):
        row = sample()
        a = measure(row)
        row['pattern'].update(risk_distance=6, entry_extension_r=1/6)
        b = measure(row)
        self.assertAlmostEqual(a['reconstructed_extension_r'], 2*b['reconstructed_extension_r'])
        for k in ('distance_past_level_pct', 'distance_past_level_base_range',
                  'base_directional_return_pct', 'origin_to_entry_directional_pct'):
            self.assertEqual(a[k], b[k])

    def test_future_bar_not_used(self):
        row = sample()
        before = measure(row)
        row['causal_pre_bars'].append(dict(close_time=14*FIVE-1, open=103, high=999, low=1, close=3))
        self.assertEqual(before, measure(row))

    def test_gap_is_unknown_not_zero(self):
        row = sample()
        row['causal_pre_bars'].pop(3)
        result = analyze(dict(rows=[row]))
        self.assertEqual([], result['rows'])
        self.assertEqual('incomplete_frozen_base', result['unavailable'][0]['reason'])

    def test_identity_and_geometry_fail(self):
        for mutation in ('duplicate', 'level', 'ohlc'):
            row = copy.deepcopy(sample())
            if mutation == 'duplicate':
                row['causal_pre_bars'].append(row['causal_pre_bars'][0])
            elif mutation == 'level':
                row['pattern']['frozen_breakout_level'] = 99
            else:
                row['causal_pre_bars'][0]['low'] = 999
            with self.assertRaises(ValueError):
                measure(row)

    def test_outcome_summary_preserves_cash(self):
        result = analyze(dict(rows=[sample(), sample()]))
        self.assertEqual('-2', result['stats'][0]['net'])
        self.assertFalse(result['threshold_search'])
        self.assertEqual(0, result['exchange_requests'])


if __name__ == '__main__':
    unittest.main()
