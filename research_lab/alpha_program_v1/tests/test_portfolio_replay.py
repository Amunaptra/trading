import unittest

import numpy as np

from research_lab.alpha_program_v1.portfolio_replay import _candidate_component, _portfolio_gate


class PortfolioReplayTest(unittest.TestCase):
    def test_aggregate_risk_fails_closed(self) -> None:
        positions = {
            f"S{index}": {"requested_risk_fraction": 0.0025, "side": "LONG"}
            for index in range(6)
        }
        candidate = {"symbol": "NEW", "requested_risk_fraction": 0.00125, "side": "SHORT"}
        pairs = {(left, right): np.array([0.0]) for left in [*positions, "NEW"] for right in [*positions, "NEW"] if left < right}
        self.assertEqual("MAX_AGGREGATE_RISK", _portfolio_gate(candidate, positions, pairs, 0))

    def test_correlation_component_is_transitive(self) -> None:
        pairs = {
            ("A", "B"): np.array([0.90]),
            ("A", "C"): np.array([0.10]),
            ("B", "C"): np.array([0.85]),
        }
        self.assertEqual({"A", "B", "C"}, _candidate_component("A", ["B", "C"], pairs, 0))

    def test_cluster_position_limit_rejects_third_member(self) -> None:
        positions = {
            "B": {"requested_risk_fraction": 0.00125, "side": "LONG"},
            "C": {"requested_risk_fraction": 0.00125, "side": "SHORT"},
        }
        candidate = {"symbol": "A", "requested_risk_fraction": 0.00125, "side": "LONG"}
        pairs = {
            ("A", "B"): np.array([0.90]),
            ("A", "C"): np.array([0.10]),
            ("B", "C"): np.array([0.85]),
        }
        self.assertEqual(
            "MAX_CORRELATION_CLUSTER_POSITIONS",
            _portfolio_gate(candidate, positions, pairs, 0),
        )


if __name__ == "__main__":
    unittest.main()
