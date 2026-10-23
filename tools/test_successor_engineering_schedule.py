import unittest
from tools.test_successor_parallel_demo import scheduled_engineering_close


class EngineeringScheduleTests(unittest.TestCase):
    def test_real_close_and_precheck_headroom_at_every_edge(self):
        for now in (0, 269999, 270000, 299999, 300000, 1791554095521):
            close = scheduled_engineering_close(now)
            self.assertEqual(close % 300000, 0)
            self.assertGreaterEqual(close-now, 30000)
            self.assertLessEqual(close-now, 330000)

    def test_prechecks_near_close_select_next_close_not_expired_window(self):
        self.assertEqual(scheduled_engineering_close(295000), 600000)


if __name__ == '__main__':
    unittest.main()
