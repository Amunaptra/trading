import unittest

from tools.collect_successor_demo_mark_paths import validate_bars


class MarkTests(unittest.TestCase):
    def test_valid_closed_bar(self):
        self.assertEqual(1, len(validate_bars([[60_000, '10','11','9','10','0',119_999]],60_000,119_999,60_000)))

    def test_foreign_time_rejected(self):
        with self.assertRaises(ValueError):
            validate_bars([[0, '10','11','9','10','0',59_999]],60_000,119_999,60_000)

    def test_invalid_ohlc_rejected(self):
        with self.assertRaises(ValueError):
            validate_bars([[60_000, '10','11','20','10','0',119_999]],60_000,119_999,60_000)

    def test_duplicates_rejected(self):
        bar = [60_000, '10','11','9','10','0',119_999]
        with self.assertRaises(ValueError):
            validate_bars([bar,bar],60_000,119_999,60_000)


if __name__ == '__main__':
    unittest.main()
