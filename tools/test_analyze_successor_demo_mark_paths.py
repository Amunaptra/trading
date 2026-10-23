import unittest

from tools.analyze_successor_demo_mark_paths import first_geometry_touch, emitted_geometry


class TouchTests(unittest.TestCase):
    def test_rounded_short_stop_touches_before_raw(self):
        bars = [dict(open_time=60000, close_time=119999, high=.07291, low=.0719)]
        self.assertEqual('NO_GEOMETRY_TOUCH_WITHIN_OBSERVED_WINDOW', first_geometry_touch(bars, 7000, side='short', stop=.07299, target=.070)['state'])
        self.assertEqual('INITIAL_STOP_FIRST_MARK_BAR', first_geometry_touch(bars, 7000, side='short', stop=.0729, target=.070)['state'])

    def test_duplicate_original_stop_is_unknown(self):
        row = dict(candidate='a', symbol='X', side='short')
        owner = dict(**row, stop_legs=[dict(client_algo_id='v4stop_a')]*2, target_legs=[])
        with self.assertRaisesRegex(ValueError, 'not_unique'):
            emitted_geometry(owner, row)

    def test_entry_partial_bar_cannot_be_ordered(self):
        row = dict(open_time=0, close_time=59999, high=15, low=8)
        result = first_geometry_touch([row], 7000, side='long', stop=9, target=14)
        self.assertEqual('ENTRY_PARTIAL_BAR_TOUCH_AMBIGUOUS', result['state'])

    def test_stop_target_same_bar_ambiguous(self):
        row = dict(open_time=60000, close_time=119999, high=15, low=8)
        result = first_geometry_touch([row], 7000, side='long', stop=9, target=14)
        self.assertEqual('SAME_BAR_SL_TP_AMBIGUOUS', result['state'])

    def test_short_direction(self):
        row = dict(open_time=60000, close_time=119999, high=12, low=9)
        result = first_geometry_touch([row], 7000, side='short', stop=11, target=8)
        self.assertEqual('INITIAL_STOP_FIRST_MARK_BAR', result['state'])

    def test_no_future_touch_is_not_win(self):
        row = dict(open_time=60000, close_time=119999, high=12, low=9)
        result = first_geometry_touch([row], 7000, side='long', stop=8, target=14)
        self.assertEqual('NO_GEOMETRY_TOUCH_WITHIN_OBSERVED_WINDOW', result['state'])


if __name__ == '__main__':
    unittest.main()
