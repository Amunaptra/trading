import json
import tempfile
import unittest
from pathlib import Path

from execution_layer_v4.sync_closed_trades_once import (
    label_algo_row, label_normal_exit_order, load_cpc_runtime_intents,
)


class CPCClosedTradeProjectionTests(unittest.TestCase):
    def test_cpc_exit_ids_have_canonical_outcomes(self):
        self.assertEqual("stop", label_algo_row(
            {"clientAlgoId": "cpcsl_example", "orderType": "STOP_MARKET"}, {}))
        self.assertEqual("tp1", label_algo_row(
            {"clientAlgoId": "cpctp_example", "orderType": "TAKE_PROFIT_MARKET"}, {}))
        self.assertEqual("protective_market_close", label_normal_exit_order(
            {"clientOrderId": "cpcx_example", "type": "MARKET"}))

    def test_artifact_projects_to_canonical_intent_shape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts = root / "research_lab" / "runtime" / "cpc_artifacts"
            artifacts.mkdir(parents=True)
            artifact = {
                "intent": {"created_at_ms": 1_700_000_000_000, "symbol": "BTCUSDT",
                           "side": "SHORT", "alpha_plan": {"desired_entry_zone": {
                               "min_price": "99", "max_price": "101"}}},
                "execution_plan": {"symbol": "BTCUSDT", "side": "short",
                                   "plan_hash": "a" * 64,
                                   "entry_request": {"price": "100"},
                                   "protection_spec": {"invalidation_price": "102",
                                                       "pre_fill_target_price": "96"}},
            }
            (artifacts / "candidate.json").write_text(json.dumps(artifact), encoding="utf-8")

            rows = load_cpc_runtime_intents(root)

            self.assertEqual(1, len(rows))
            self.assertEqual("cpc_alpha_program_v1", rows[0]["engine"])
            self.assertEqual("100", rows[0]["source_plan"]["original_entry"])
            self.assertEqual("a" * 64, rows[0]["plan_hash"])


if __name__ == "__main__":
    unittest.main()
