from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.hyperliquid_explorer_recovery_probe import (
    FROZEN_HEIGHT,
    run_probe,
    select_samples,
    summarize_tx_detail,
)


def _tx(tif: str, suffix: str) -> dict:
    return {
        "hash": f"0x{suffix}",
        "block": FROZEN_HEIGHT,
        "error": None,
        "action": {"type": "order", "orders": [{"t": {"limit": {"tif": tif}}}]},
    }


class HyperliquidExplorerRecoveryProbeTest(unittest.TestCase):
    def test_selects_successful_alo_and_ioc_only(self):
        block = {
            "type": "blockDetails",
            "blockDetails": {
                "height": FROZEN_HEIGHT,
                "txs": [{**_tx("Ioc", "bad"), "error": "rejected"}, _tx("Alo", "a"), _tx("Ioc", "i")],
            },
        }
        self.assertEqual(select_samples(block), [{"tif": "Alo", "hash": "0xa"}, {"tif": "Ioc", "hash": "0xi"}])

    def test_summary_does_not_treat_action_as_fill_result(self):
        sample = {"tif": "Ioc", "hash": "0xi"}
        result = summarize_tx_detail(sample, {"type": "txDetails", "tx": _tx("Ioc", "i")})
        self.assertFalse(result["has_fill_result_payload"])
        self.assertEqual(result["transaction_keys"], ["action", "block", "error", "hash"])

    def test_probe_fails_reconstruction_without_fill_fields(self):
        block = {
            "type": "blockDetails",
            "blockDetails": {"height": FROZEN_HEIGHT, "txs": [_tx("Alo", "a"), _tx("Ioc", "i")]},
        }

        def post(payload):
            if payload["type"] == "blockDetails":
                return block
            suffix = payload["hash"][2:]
            tif = "Alo" if suffix == "a" else "Ioc"
            return {"type": "txDetails", "tx": _tx(tif, suffix)}

        result = run_probe(post)
        self.assertEqual(result["decision"], "INSUFFICIENT_FOR_FILL_ENVELOPE_RECONSTRUCTION")
        self.assertFalse(result["canonical"])
        self.assertFalse(result["invariants"]["fills_inferred_from_actions"])

    def test_probe_routes_available_fill_payload_to_review_not_pass(self):
        block = {
            "type": "blockDetails",
            "blockDetails": {"height": FROZEN_HEIGHT, "txs": [_tx("Alo", "a"), _tx("Ioc", "i")]},
        }

        def post(payload):
            if payload["type"] == "blockDetails":
                return block
            suffix = payload["hash"][2:]
            tif = "Alo" if suffix == "a" else "Ioc"
            return {"type": "txDetails", "tx": {**_tx(tif, suffix), "fills": []}}

        result = run_probe(post)
        self.assertEqual(result["decision"], "REVIEW_FILL_PAYLOAD_AVAILABLE")
        self.assertFalse(result["canonical"])


if __name__ == "__main__":
    unittest.main()
