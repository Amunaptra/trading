import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from research_lab.scripts.answer_project_memory import (
    _retrieve_recent_changelog, answer,
    _wants_recent_changelog,
)
from unittest.mock import patch


class TestRecentChangelogRetrieval(unittest.TestCase):
    def test_recent_intent_detection(self):
        self.assertTrue(_wants_recent_changelog("En son ne yapildi, nerede kalindi?"))
        self.assertTrue(_wants_recent_changelog("V2 şu anda aktif mi?"))
        self.assertTrue(
            _wants_recent_changelog(
                "Claude hafiza degisikliginden sonraki islem kayitlarina bak"
            )
        )
        self.assertFalse(_wants_recent_changelog("funding maliyet modeli nedir?"))

    def test_canonical_reverse_chronological_head_is_injected(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "memory.sqlite"
            with closing(sqlite3.connect(db)) as con:
                con.execute(
                    "create table chunks "
                    "(source_path text, chunk_index integer, text text, "
                    "embedding blob, dim integer, updated_at text)"
                )
                for month, count in (("2026-07", 2), ("2026-08", 7)):
                    for index in range(count):
                        con.execute(
                            "insert into chunks values (?, ?, ?, ?, ?, ?)",
                            (
                                f"changelog/{month}.md",
                                index,
                                f"{month} chunk {index}",
                                b"",
                                0,
                                "2026-08-08T00:00:00+00:00",
                            ),
                        )
                for index in range(5):
                    con.execute(
                        "insert into chunks values (?, ?, ?, ?, ?, ?)",
                        (
                            "CHANGELOG_AFTER_FULL_BACKUP.md",
                            index,
                            f"canonical chunk {index}",
                            b"",
                            0,
                            "2026-09-17T00:00:00+00:00",
                        ),
                    )
                con.commit()

            rows = _retrieve_recent_changelog(
                db,
                "hafiza degisikliginden sonra en son ne yapildi?",
                1200,
            )
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["source_path"], "CHANGELOG_AFTER_FULL_BACKUP.md")
            self.assertEqual(rows[0]["chunk_index"], 0)
            self.assertIn("canonical chunk 0", rows[0]["text"])
            self.assertIn("canonical chunk 2", rows[0]["text"])
            self.assertNotIn("canonical chunk 4", rows[0]["text"])
            self.assertEqual(rows[0]["retrieval_mode"], "recent_changelog_tail")

    @patch("research_lab.scripts.answer_project_memory.post_json")
    def test_disabled_execution_source_overrides_open_claim(self, post_json):
        post_json.return_value = {"message": {"content": "Canlı emir açık."}}
        text = answer("V2 açık mı?", [{"source_path": "handoff", "chunk_index": 0,
                                       "score": 1, "text": "exchange execution remains disabled"}])
        self.assertIn("çıkarımı reddedildi", text)
        self.assertIn("automatic_execution_enabled=false", text)

    @patch("research_lab.scripts.answer_project_memory.post_json")
    def test_truncated_disabled_source_and_demo_open_wording_are_blocked(self, post_json):
        post_json.return_value = {
            "message": {"content": "CPC Portfolio V2 şu anda canlı demo emir açıyor."}
        }
        text = answer("V2 açık mı?", [{
            "source_path": "handoff", "chunk_index": 0, "score": 1,
            "text": "This is not deployed and not authorized to write",
        }])
        self.assertIn("çıkarımı reddedildi", text)

    @patch("research_lab.scripts.answer_project_memory.post_json")
    def test_correct_negative_demo_answer_is_not_replaced(self, post_json):
        expected = "CPC Portfolio V2 canlı demo emir açmıyor; execution kapalı."
        post_json.return_value = {"message": {"content": expected}}
        text = answer("V2 açık mı?", [{
            "source_path": "handoff", "chunk_index": 0, "score": 1,
            "text": "This is not deployed and not authorized to write",
        }])
        self.assertEqual(expected, text)

    @patch("research_lab.scripts.answer_project_memory.post_json")
    def test_turkish_service_open_and_two_candidate_pass_claims_are_blocked(self, post_json):
        post_json.return_value = {"message": {"content": (
            "CPC Portfolio V2 servise bagli ve otomatik execute aciktir. "
            "Iki adayli Binance Demo kaniti gecti."
        )}}
        text = answer("V2 ve iki aday kaniti?", [{
            "source_path": "handoff", "chunk_index": 0, "score": 1,
            "text": (
                "multi-candidate execution remains disabled. "
                "Do not claim that the multi-candidate exchange gate passed. "
                "No run produced two simultaneously protected positions."
            ),
        }])
        self.assertIn("servise bağlı değildir", text)
        self.assertIn("kanıtı geçmemiştir", text)
        self.assertIn("ters yöndeki çıkarımı reddedildi", text)

    @patch("research_lab.scripts.answer_project_memory.post_json")
    def test_new_activation_and_exact_proof_supersede_historical_disabled_text(self, post_json):
        expected = (
            "CPC Portfolio V2 etkinleştirildi; exact-policy iki aday kanıtı geçti."
        )
        post_json.return_value = {"message": {"content": expected}}
        text = answer("V2 açık mı?", [{
            "source_path": "handoff", "chunk_index": 0, "score": 1,
            "text": (
                "Historical: automatic_execution_enabled=false. "
                "Current: CPC Portfolio V2 activated; "
                "automatic_execution_enabled=true; "
                "exact-policy two-position Demo proof passed; "
                "PASS_TWO_PROTECTED_THEN_FLAT."
            ),
        }])
        self.assertEqual(expected, text)

    @patch("research_lab.scripts.answer_project_memory.post_json")
    def test_current_activation_status_is_projected_without_signature_as_environment(self, post_json):
        post_json.return_value = {"message": {"content": "Yanlış serbest model cevabı."}}
        text = answer("V2 hangi ortamda aktif, koruma durumu ne?", [{
            "source_path": "CHANGELOG_AFTER_FULL_BACKUP.md",
            "chunk_index": 0,
            "score": 1,
            "retrieval_mode": "recent_changelog_tail",
            "text": (
                "Signature: CPC_PORTFOLIO_V2_DEMO_ACTIVE_PROTECTED_20260917. "
                "UNIUSDT long 6 @ 6.764; ownership READY; guard ALLOWED."
            ),
        }])
        self.assertIn("Binance Futures Demo ortamında", text)
        self.assertIn("PASS_TWO_PROTECTED_THEN_FLAT", text)
        self.assertIn("kârlılık kanıtı değildir", text)


if __name__ == "__main__":
    unittest.main()
