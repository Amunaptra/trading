from __future__ import annotations

import unittest

from research_lab.scripts.evaluate_funding_carry_prebuild_gate_v1 import (
    evaluate_events,
    frozen_cost_fraction,
    match_cadence_hours,
    normalize_timestamp_ms,
)


class FundingCarryPrebuildGateTests(unittest.TestCase):
    def test_timestamp_microseconds_normalize_to_milliseconds(self) -> None:
        self.assertEqual(normalize_timestamp_ms(1_780_000_000_000_007), 1_780_000_000_000)

    def test_cadence_accepts_millisecond_jitter(self) -> None:
        self.assertEqual(match_cadence_hours(7.999998, (4.0, 8.0), 5.0), 8.0)
        self.assertIsNone(match_cadence_hours(7.8, (4.0, 8.0), 5.0))

    def test_frozen_cost_is_four_fill_total(self) -> None:
        contract = {
            "cost_and_legging_bound": {
                "fee_rates_fraction_of_notional": {
                    "spot_taker_each_fill": 0.001,
                    "perpetual_taker_each_fill": 0.0005,
                },
                "adverse_spread_slippage_each_fill": {
                    "spot": 0.0008,
                    "perpetual": 0.0008,
                },
            }
        }
        self.assertAlmostEqual(frozen_cost_fraction(contract)["full_base"], 0.0062)

    def test_three_positive_events_must_cover_cost(self) -> None:
        base = 1_780_000_000_000
        step = 8 * 3_600_000
        low = [(base + i * step + i, 0.0001) for i in range(3)]
        high = [(base + i * step + i, 0.0004) for i in range(3)]
        kwargs = {
            "allowed_cadence_hours": (4.0, 8.0),
            "tolerance_minutes": 5.0,
            "horizon_hours": 168,
            "full_cost_fraction": 0.0062,
            "fee_only_fraction": 0.003,
        }
        low_result = evaluate_events("LOW", low, **kwargs)
        high_result = evaluate_events("HIGH", high, **kwargs)
        self.assertEqual(low_result["full_cost_pass_windows"], 0)
        self.assertEqual(high_result["full_cost_pass_windows"], 1)
        self.assertEqual(high_result["independent_full_cost_pass_windows"], 1)


if __name__ == "__main__":
    unittest.main()
