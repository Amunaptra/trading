from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.evaluate_basis_forward_prebuild_gate_v1 import (
    executable_positive_premium_bps,
    nearest_rank,
)


class BasisForwardPrebuildGateTest(unittest.TestCase):
    def test_executable_positive_premium_uses_perp_bid_and_spot_ask(self):
        observation = {
            "venues": {
                "perpetual": {"bbo": {"bid_price": "101"}},
                "spot": {"bbo": {"ask_price": "100"}},
            }
        }
        self.assertAlmostEqual(executable_positive_premium_bps(observation), 100.0)

    def test_nearest_rank_is_deterministic(self):
        self.assertEqual(nearest_rank([1.0, 4.0, 2.0, 3.0], 0.75), 3.0)

    def test_invalid_executable_price_fails(self):
        observation = {
            "venues": {
                "perpetual": {"bbo": {"bid_price": "0"}},
                "spot": {"bbo": {"ask_price": "100"}},
            }
        }
        with self.assertRaisesRegex(ValueError, "non-positive"):
            executable_positive_premium_bps(observation)


if __name__ == "__main__":
    unittest.main()
