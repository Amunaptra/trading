import importlib.util
import time
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "send_grid_v2_candidate_telegram_once.py"
SPEC = importlib.util.spec_from_file_location("candidate_telegram", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


def candidate(symbol: str, score: float) -> dict:
    return {
        "symbol": symbol,
        "grid_eligible": True,
        "status": "eligible",
        "scores": {"opportunity_score": score},
        "advice": {
            "grid_lower": 1.0,
            "grid_upper": 2.0,
            "grid_count": 4,
            "expected_net_step_pct": 1.2,
            "expected_net_per_roundtrip_usdt": 0.08,
            "margin_budget_usdt": 20,
            "suggested_leverage": 2,
            "suggested_notional_usdt": 40,
            "stop_lower": 0.9,
            "stop_upper": 2.1,
            "estimated_max_loss_usdt": 1.0,
        },
    }


def document(generated_at: str = "2026-07-14T10:00:00+00:00") -> dict:
    return {
        "schema_version": "grid_candidates_v2",
        "ok": True,
        "status": "degraded",
        "generated_at": generated_at,
        "universe_count": 94,
        "global_context": {"market_bias": "short", "breadth_state": "mixed", "regime_forecast": "watch"},
        "reason_summary": {"atr_too_low": 8},
        "candidates": [candidate("LOWUSDT", 0.4), candidate("HIGHUSDT", 0.9)],
    }


class CandidateTelegramTests(unittest.TestCase):
    def test_candidates_are_sorted_by_opportunity_score(self):
        self.assertEqual(["HIGHUSDT", "LOWUSDT"], [row["symbol"] for row in MODULE.eligible_candidates(document())])

    def test_each_new_generated_epoch_has_new_fingerprint(self):
        first = MODULE.epoch_fingerprint(document())
        second = MODULE.epoch_fingerprint(document("2026-07-14T10:15:00+00:00"))
        self.assertNotEqual(first, second)

    def test_message_is_human_readable_and_contains_all_candidates(self):
        chunks = MODULE.build_message_chunks(document(), 3800, 5)
        text = "\n".join(chunks)
        self.assertIn("YENİ TAVSİYELER", text)
        self.assertIn("HIGHUSDT", text)
        self.assertIn("LOWUSDT", text)
        self.assertIn("20 USDT", text)
        self.assertIn("oynaklik grid icin dusuk", text)

    def test_empty_eligible_epoch_is_reported(self):
        doc = document()
        doc["candidates"] = []
        text = "\n".join(MODULE.build_message_chunks(doc, 3800, 5))
        self.assertIn("uygun coin yok", text)

    def test_long_lists_split_below_telegram_limit(self):
        doc = document()
        doc["candidates"] = [candidate(f"COIN{i}USDT", 1 - i / 100) for i in range(20)]
        chunks = MODULE.build_message_chunks(doc, 1000, 5)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 1100 for chunk in chunks))


if __name__ == "__main__":
    unittest.main()
