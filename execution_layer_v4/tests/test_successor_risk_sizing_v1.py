"""Per-trade risk-ceiling sizing: additive-only, can only cap notional down."""
from decimal import Decimal
import unittest

from execution_layer_v4.src.successor_risk_sizing_v1 import compute_capped_notional


class NarrowStopUnchangedTests(unittest.TestCase):
    def test_narrow_stop_leaves_selected_notional_unchanged(self):
        # RLC-like stop distance: 0.63% -> risk-limited notional (2/0.0063≈317)
        # is far above the selected 100, so the cap never binds.
        result = compute_capped_notional('100', '100', '99.37', '2.0')
        self.assertEqual(result, Decimal('100'))


class WideStopCappedTests(unittest.TestCase):
    def test_wide_stop_caps_notional_to_risk_ceiling(self):
        # GTC-like stop distance: 6.61% -> risk-limited notional = 2/0.0661.
        result = compute_capped_notional('100', '100', '93.39', '2.0')
        expected = Decimal('2.0') / (Decimal('6.61') / Decimal('100'))
        self.assertEqual(result, min(Decimal('100'), expected))
        self.assertLess(result, Decimal('100'))

    def test_capped_notional_times_stop_pct_approximately_equals_ceiling(self):
        result = compute_capped_notional('100', '100', '93.39', '2.0')
        stop_pct = Decimal('6.61') / Decimal('100')
        self.assertAlmostEqual(float(result * stop_pct), 2.0, places=6)

    def test_short_side_wide_stop_also_caps(self):
        # Short: stop ABOVE entry. Same 6.61% distance, opposite direction.
        result = compute_capped_notional('100', '100', '106.61', '2.0')
        self.assertLess(result, Decimal('100'))


class InvalidInputTests(unittest.TestCase):
    def test_zero_stop_distance_raises(self):
        with self.assertRaises(ValueError) as ctx:
            compute_capped_notional('100', '100', '100', '2.0')
        self.assertEqual(str(ctx.exception), 'stop_distance_must_be_nonzero')

    def test_nonpositive_entry_raises(self):
        with self.assertRaises(ValueError) as ctx:
            compute_capped_notional('100', '0', '99', '2.0')
        self.assertEqual(str(ctx.exception), 'entry_reference_must_be_positive')


if __name__ == '__main__':
    unittest.main()
