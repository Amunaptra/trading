"""Independent review regressions for Claude's bounded OI correction."""
import itertools
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.oi_destruction_measurement_v1 import (
    build_oi_destruction_report,
    index_oi_by_exact_timestamp,
    measure_oi_destruction,
)


def row(period=900_000, receipt=960_000, value="100", source="a"):
    return dict(symbol="BTCUSDT", period_end_ms=period,
                received_at_ms=receipt, sum_open_interest_value=value,
                source_observation_sha256=source)


class IndependentOiReview(unittest.TestCase):
    def test_invalid_cutoff_never_bypasses_filter(self):
        for cutoff in (True, None, -1, float("nan"), float("inf"), 1_920_000.5):
            with self.subTest(cutoff=cutoff), self.assertRaises(ValueError):
                index_oi_by_exact_timestamp([row()], "BTCUSDT", as_of_ms=cutoff)

    def test_builder_rejects_invalid_cutoff_before_integer_cast(self):
        with tempfile.TemporaryDirectory() as folder:
            for cutoff in (True, -1, float("nan"), float("inf"), 1_920_000.5):
                with self.subTest(cutoff=cutoff), self.assertRaises(ValueError):
                    build_oi_destruction_report(Path(folder), ["BTCUSDT"], as_of_ms=cutoff)

    def test_bad_period_is_not_truncated_or_crashed(self):
        for period in (None, True, "bad", 900_000.5, float("nan"), float("inf"), -1):
            with self.subTest(period=period):
                self.assertEqual({}, index_oi_by_exact_timestamp(
                    [row(period=period)], "BTCUSDT", as_of_ms=2_000_000))

    def test_receipt_changes_evidence_hash(self):
        first = [row(), row(1_800_000, 1_920_000, "90")]
        second = [row(), row(1_800_000, 1_930_000, "90")]
        results = [measure_oi_destruction(
            index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=2_000_000),
            "BTCUSDT", bin_start_ms=900_000, bin_end_ms=1_800_000)
            for rows in (first, second)]
        self.assertEqual([1_920_000, 1_930_000], [r["knowledge_time"] for r in results])
        self.assertNotEqual(results[0]["observation_sha256"], results[1]["observation_sha256"])

    def test_all_permutations_preserve_as_of_and_conflict(self):
        rows = [row(receipt=960_000, source="z"), row(receipt=960_000, source="a"),
                row(receipt=1_000_000, value="90"), row(receipt=1_100_000)]
        for permutation in itertools.permutations(rows):
            early = index_oi_by_exact_timestamp(permutation, "BTCUSDT", as_of_ms=999_999)
            self.assertEqual("a", early[900_000]["source_observation_sha256"])
            late = index_oi_by_exact_timestamp(permutation, "BTCUSDT", as_of_ms=1_100_000)
            self.assertTrue(late[900_000]["conflict"])


if __name__ == "__main__":
    unittest.main()
