import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location("submit_entry_once", ROOT / "submit_entry_once.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
try:
    SPEC.loader.exec_module(MODULE)
except ModuleNotFoundError:
    MODULE = None


class NoExchangeReads:
    def position_risk(self, symbol):
        raise AssertionError("terminal IOC ACK must not trigger position_risk")

    def open_orders(self, symbol):
        raise AssertionError("terminal IOC ACK must not trigger open_orders")


class SubmitAckDurabilityTest(unittest.TestCase):
    @unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
    def test_terminal_full_fill_ack_needs_no_follow_up_exchange_read(self):
        intent = {
            "symbol": "BNBUSDT",
            "side": "short",
            "entry_execution_model": "bounded_marketable_ioc",
            "orders": {"entry": {"quantity": "0.34", "newClientOrderId": "v4e_test"}},
        }
        response = {
            "ok": True,
            "data": {
                "status": "FILLED",
                "executedQty": "0.34",
                "origQty": "0.34",
            },
        }

        with mock.patch.object(MODULE, "intent_is_strategy_origin", return_value=True):
            outcome = MODULE.reconcile_ioc_submit_outcome(NoExchangeReads(), intent, response)

        self.assertEqual(outcome["classification"], "ioc_full_fill_ack_terminal")
        self.assertEqual(outcome["reconciliation_source"], "terminal_submit_ack")
        self.assertTrue(outcome["protection_required"])

    def test_ack_intent_is_written_before_optional_reconciliation(self):
        source = (ROOT / "submit_entry_once.py").read_text(encoding="utf-8")
        ack_block = source.index('if submit.get("ok") and ack_outcome.get("is_bounded_ioc"):')
        write_pos = source.index("append_jsonl(intent_path, intent)", ack_block)
        reconcile_pos = source.index("reconcile_ioc_submit_outcome(client, intent, submit)", ack_block)
        self.assertLess(write_pos, reconcile_pos)


if __name__ == "__main__":
    unittest.main()
