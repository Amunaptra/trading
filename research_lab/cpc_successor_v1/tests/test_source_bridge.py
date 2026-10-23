from __future__ import annotations

import copy
import unittest

from research_lab.cpc_successor_v1.source_bridge import (
    build_structure_from_public_observations,
)
from research_lab.cpc_successor_v1.tests.test_causal_structure import bars


def observations() -> list[dict]:
    result = []
    for row in bars():
        result.append({
            **row,
            "schema_version": "BinanceUsdmClosedKline1hV1",
            "symbol": "BTCUSDT",
            "timeframe": "1h",
            "closed": True,
            "market_environment": "binance_usdm_public",
            "volume": 1_000,
            "trade_count": 100,
            "taker_buy_quote": row["quote_volume"] * 0.5,
            "requested_at_ms": row["close_time"] + 1,
            "received_at_ms": row["close_time"] + 2,
            "source_ref": f"ref-{row['close_time']}",
        })
    return result


class PublicSourceBridgeTest(unittest.TestCase):
    def test_identical_duplicate_receipt_is_canonicalized(self):
        rows = observations()
        duplicate = copy.deepcopy(rows[-1])
        duplicate["received_at_ms"] += 10
        duplicate["requested_at_ms"] += 10
        duplicate["source_ref"] += "-duplicate"
        rows.append(duplicate)
        decision = rows[-1]["close_time"]
        result = build_structure_from_public_observations(
            symbol="BTCUSDT",
            side="long",
            decision_time=decision,
            as_of_ms=duplicate["received_at_ms"],
            observations=rows,
        )
        self.assertIn(result["status"], {"EVIDENCE_READY", "EVIDENCE_PARTIAL"})
        self.assertEqual(len(rows), result["source_bridge"]["raw_observation_count"])
        self.assertEqual(1_600, result["source_bridge"]["canonical_bar_count"])
        self.assertEqual(0, result["source_bridge"]["conflict_count"])

    def test_untrusted_conflicting_duplicate_fails_closed(self):
        rows = observations()
        conflict = copy.deepcopy(rows[-1])
        # An open-price revision cannot be a legitimate settlement update;
        # CPC's canonicalizer must poison this event instead of choosing one.
        conflict["open"] *= 0.99
        conflict["low"] = min(conflict["low"], conflict["open"])
        conflict["received_at_ms"] += 10
        conflict["requested_at_ms"] += 10
        conflict["source_ref"] += "-conflict"
        rows.append(conflict)
        result = build_structure_from_public_observations(
            symbol="BTCUSDT",
            side="long",
            decision_time=conflict["close_time"],
            as_of_ms=conflict["received_at_ms"],
            observations=rows,
        )
        self.assertEqual("UNAVAILABLE", result["status"])
        self.assertIn("conflicting_receipt_in_required_window", result["quality_codes"])

    def test_receipt_after_asof_cannot_change_result(self):
        rows = observations()
        late = copy.deepcopy(rows[-1])
        late["received_at_ms"] += 100
        late["requested_at_ms"] += 100
        late["source_ref"] += "-late"
        late["close"] *= 1.02
        late["high"] = max(late["high"], late["close"])
        rows.append(late)
        as_of = rows[-2]["received_at_ms"]
        result = build_structure_from_public_observations(
            symbol="BTCUSDT",
            side="long",
            decision_time=late["close_time"],
            as_of_ms=as_of,
            observations=rows,
        )
        self.assertIn(result["status"], {"EVIDENCE_READY", "EVIDENCE_PARTIAL"})
        self.assertEqual(0, result["source_bridge"]["conflict_count"])


if __name__ == "__main__":
    unittest.main()
