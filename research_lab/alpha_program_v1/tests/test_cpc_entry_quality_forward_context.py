from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.cpc_entry_quality_forward_context import (
    CLOSED_TRADES_PATH,
    POSITIONS_PATH,
    RISK_HISTORY_PATH,
    capture_portfolio_risk_snapshot,
    receipt_aware_closed_trades,
    select_active_positions,
)


class ForwardContextTests(unittest.TestCase):
    def test_risk_snapshot_is_causal_and_uses_initial_plan_risk(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            path = root / POSITIONS_PATH
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "generated_at": "1970-01-01T00:00:01+00:00",
                "open_position_count": 1,
                "positions": [{
                    "position_open": True, "symbol": "AAAUSDT", "side": "long",
                    "position": {"positionAmt": "5"},
                    "plan_snapshot": {"entry": "10", "initial_stop": "9.5"},
                }],
            }), encoding="utf-8")
            status = capture_portfolio_risk_snapshot(root, captured_at_ms=1_100)
            self.assertEqual("OK", status["status"])
            self.assertTrue((root / RISK_HISTORY_PATH).is_file())
            missing, _ = select_active_positions(root, as_of_ms=1_099)
            self.assertIsNone(missing)
            positions, ref = select_active_positions(root, as_of_ms=1_200)
            self.assertEqual("2.5", positions[0]["risk_usdt"])
            self.assertIn("portfolio-risk-history", ref)

    def test_stale_risk_snapshot_is_not_reported_as_zero(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            path = root / POSITIONS_PATH
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "generated_at": "1970-01-01T00:00:01+00:00",
                "open_position_count": 0, "positions": [],
            }), encoding="utf-8")
            capture_portfolio_risk_snapshot(root, captured_at_ms=1_100)
            positions, ref = select_active_positions(root, as_of_ms=200_000)
            self.assertIsNone(positions)
            self.assertTrue(ref.startswith("stale:"))

    def test_short_position_uses_absolute_quantity(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            path = root / POSITIONS_PATH
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "generated_at": "1970-01-01T00:00:01+00:00",
                "open_position_count": 1,
                "positions": [{
                    "position_open": True, "symbol": "AAAUSDT", "side": "short",
                    "position": {"positionAmt": "-5"},
                    "plan_snapshot": {"entry": "10", "initial_stop": "10.5"},
                }],
            }), encoding="utf-8")
            capture_portfolio_risk_snapshot(root, captured_at_ms=1_100)
            positions, _ = select_active_positions(root, as_of_ms=1_200)
            self.assertEqual("2.5", positions[0]["risk_usdt"])

    def test_closed_trades_respect_both_close_and_receipt_cutoffs(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            path = root / CLOSED_TRADES_PATH
            path.parent.mkdir(parents=True)
            rows = [
                {"id": "known", "source_signal": "cpc_trade_intent", "side": "long",
                 "outcome": "stop", "closed_at": "1970-01-01T00:00:01+00:00",
                 "generated_at": "1970-01-01T00:00:02+00:00"},
                {"id": "late-receipt", "source_signal": "cpc_trade_intent", "side": "long",
                 "outcome": "stop", "closed_at": "1970-01-01T00:00:01+00:00",
                 "generated_at": "1970-01-01T00:00:04+00:00"},
                {"id": "future-close", "source_signal": "cpc_trade_intent", "side": "long",
                 "outcome": "stop", "closed_at": "1970-01-01T00:00:04+00:00",
                 "generated_at": "1970-01-01T00:00:02+00:00"},
                {"id": "other-engine", "engine": "other", "side": "long",
                 "outcome": "stop", "closed_at": "1970-01-01T00:00:01+00:00",
                 "generated_at": "1970-01-01T00:00:02+00:00"},
            ]
            path.write_text("".join(json.dumps(row) + "\n" for row in rows),
                            encoding="utf-8")
            selected, ref = receipt_aware_closed_trades(
                root, decision_time=3_000, as_of_ms=3_000)
            self.assertEqual(["known"], [row["id"] for row in selected])
            self.assertIn("receipt-aware", ref)

    def test_malformed_open_position_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            path = root / POSITIONS_PATH
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "generated_at": "1970-01-01T00:00:01+00:00",
                "open_position_count": 1,
                "positions": [{"position_open": True, "symbol": "AAAUSDT",
                               "side": "long", "position": {"positionAmt": "5"}}],
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                capture_portfolio_risk_snapshot(root, captured_at_ms=1_100)


if __name__ == "__main__":
    unittest.main()
