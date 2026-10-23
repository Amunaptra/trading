import unittest

from tools.replay_successor_price_episodes import FIVE, replay


def series(closes, start=0):
    return [dict(close_time=start+(i+1)*FIVE-1, open=c, high=c+.1, low=c-.1, close=c)
            for i, c in enumerate(closes)]


class EpisodeTests(unittest.TestCase):
    def test_hour_boundary_does_not_reset_episode(self):
        bars = series([10]*12+[11, 12, 13])
        a = replay(bars, side='long', symbol='TESTUSDT', signal_close=bars[-1]['close_time'])
        shifted = series([10]*12+[11, 12, 13], start=10*FIVE)
        b = replay(shifted, side='long', symbol='TESTUSDT', signal_close=shifted[-1]['close_time'])
        self.assertEqual(10, a['episode_age_minutes'])
        self.assertEqual(a['episode_age_minutes'], b['episode_age_minutes'])
        self.assertEqual(a['phase_at_signal'], b['phase_at_signal'])

    def test_closed_retreat_not_directional_body_alone(self):
        bars = series([10]*12+[11, 12, 11.5, 11.7])
        row = replay(bars, side='long', symbol='TESTUSDT', signal_close=bars[-1]['close_time'])
        self.assertEqual('CORRECTION_NOT_YET_RESUMED_BEYOND_EXTREME', row['phase_at_signal'])
        bars += series([12.2], start=bars[-1]['close_time']+1)
        row = replay(bars, side='long', symbol='TESTUSDT', signal_close=bars[-1]['close_time'])
        self.assertEqual('CLOSED_RESUME_BEYOND_PRECORRECTION_EXTREME', row['phase_at_signal'])

    def test_long_short_symmetric(self):
        a = series([10]*12+[11, 12, 11.5, 12.2])
        b = [dict(close_time=r['close_time'], open=30-r['open'], close=30-r['close'],
                  high=30-r['low'], low=30-r['high']) for r in a]
        long = replay(a, side='long', symbol='TESTUSDT', signal_close=a[-1]['close_time'])
        short = replay(b, side='short', symbol='TESTUSDT', signal_close=b[-1]['close_time'])
        self.assertEqual(long['phase_at_signal'], short['phase_at_signal'])
        self.assertEqual(long['episode_age_minutes'], short['episode_age_minutes'])

    def test_closed_reentry_invalidates_episode(self):
        bars = series([10]*12+[11, 12, 10])
        row = replay(bars, side='long', symbol='TESTUSDT', signal_close=bars[-1]['close_time'])
        self.assertIsNone(row['active_episode'])
        self.assertEqual(1, row['prior_closed_invalidations'])

    def test_future_price_does_not_change_past_phase(self):
        bars = series([10]*12+[11, 12])
        end = bars[-1]['close_time']
        a = replay(bars, side='long', symbol='TESTUSDT', signal_close=end)
        bars += series([1], start=end+1)
        self.assertEqual(a, replay(bars, side='long', symbol='TESTUSDT', signal_close=end))

    def test_gap_is_not_silent_restart(self):
        bars = series([10]*12+[11, 12])
        bars.pop(3)
        with self.assertRaisesRegex(ValueError, 'not_contiguous'):
            replay(bars, side='long', symbol='TESTUSDT', signal_close=bars[-1]['close_time'])


if __name__ == '__main__':
    unittest.main()
