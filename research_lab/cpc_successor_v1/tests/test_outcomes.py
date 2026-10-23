from __future__ import annotations

import unittest

from research_lab.cpc_successor_v1.outcomes import label_outcome


def snapshot(side="long"):
    return {
        "schema_version": "CPCSuccessorSetupSnapshotV1", "snapshot_id": "s1",
        "symbol": "BTCUSDT", "side": side, "evidence_frozen_at_ms": 1_000_000,
        "movement": {"risk_distance": 2.0},
        "economics": {"entry_vwap": 100.0, "gross_target_r": 2.0, "round_trip_cost_r": 0.1},
        "runtime_authority": "NONE", "execution_authority": "NONE",
    }


def event(at, price, seq):
    return {"symbol": "BTCUSDT", "source": "binance_usdm_public_markPrice_1s",
            "event_time_ms": at, "sequence_id": seq, "price": price}


class OutcomeTests(unittest.TestCase):
    def test_long_target_is_sequential_and_cost_adjusted(self):
        rows = [event(1_001_000, 101, 1), event(1_002_000, 104, 2)]
        result = label_outcome(snapshot=snapshot(), price_events=rows)
        self.assertEqual(result["outcome"], "TARGET")
        self.assertEqual(result["gross_r"], 2.0)
        self.assertEqual(result["estimated_net_r_ex_funding"], 1.9)

    def test_short_stop_is_directionally_correct(self):
        rows = [event(1_001_000, 101, 1), event(1_002_000, 102, 2)]
        result = label_outcome(snapshot=snapshot("short"), price_events=rows)
        self.assertEqual(result["outcome"], "STOP")
        self.assertEqual(result["gross_r"], -1.0)

    def test_initial_gap_fails_closed(self):
        result = label_outcome(snapshot=snapshot(), price_events=[event(1_006_000, 104, 1)])
        self.assertEqual(result["reason_codes"], ["initial_price_event_gap"])

    def test_inter_event_gap_fails_closed_before_target(self):
        rows = [event(1_001_000, 101, 1), event(1_062_000, 104, 2)]
        result = label_outcome(snapshot=snapshot(), price_events=rows)
        self.assertEqual(result["reason_codes"], ["inter_event_gap"])

    def test_open_horizon_is_not_labeled(self):
        rows = [event(1_001_000, 100.5, 1), event(1_002_000, 100.6, 2)]
        result = label_outcome(snapshot=snapshot(), price_events=rows)
        self.assertEqual(result["reason_codes"], ["outcome_horizon_not_closed"])


if __name__ == "__main__":
    unittest.main()
