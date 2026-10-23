import unittest

from tools.extract_successor_phase_windows import choose_visible


def receipt(at, close=10):
    return dict(received_at_ms=at, open=10, high=11, low=9, close=close)


class ReceiptTests(unittest.TestCase):
    def test_late_rest_not_causal(self):
        self.assertEqual((None, False), choose_visible([receipt(101)], 100))

    def test_first_visible_receipt_preserved(self):
        selected, conflict = choose_visible([receipt(95), receipt(90)], 100)
        self.assertEqual(90, selected['received_at_ms'])
        self.assertFalse(conflict)

    def test_price_conflict_explicit(self):
        self.assertTrue(choose_visible([receipt(90), receipt(95, 9)], 100)[1])

    def test_late_different_price_not_causal_conflict(self):
        self.assertFalse(choose_visible([receipt(90), receipt(101, 9)], 100)[1])


if __name__ == '__main__':
    unittest.main()
