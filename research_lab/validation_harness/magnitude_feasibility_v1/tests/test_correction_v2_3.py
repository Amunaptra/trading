from __future__ import annotations

import inspect
import json
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import pandas as pd
import pyarrow as pa

from research_lab.validation_harness.magnitude_feasibility_v1 import (
    correction_v2_3 as correction,
)
from research_lab.validation_harness.magnitude_feasibility_v1 import (
    create_correction_implementation_seal_v2_3 as seal_generator,
)


def ledger_row(**overrides: object) -> dict[str, object]:
    old = {
        "open": "10",
        "high": "12",
        "low": "9",
        "close": "11",
        "volume": "100",
    }
    final = {
        "open": "10",
        "high": "12.5",
        "low": "8.5",
        "close": "11.5",
        "volume": "110",
    }
    value: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": "1h",
        "open_time": 1000,
        "is_path": True,
        "is_funding_mark": False,
        "old_ohlcv": json.dumps(old, separators=(",", ":"), sort_keys=True),
        "final_ohlcv": json.dumps(
            final, separators=(",", ":"), sort_keys=True
        ),
        "old_close_time": 1999,
        "final_close_time": 1999,
        "old_quote_volume": "1050",
        "final_quote_volume": "1160",
        "old_trade_count": 20,
        "final_trade_count": 22,
        "old_taker_buy_base": "55",
        "final_taker_buy_base": "60",
        "old_taker_buy_quote": "575",
        "final_taker_buy_quote": "630",
        "classification": "PROVISIONAL_MONOTONIC",
        "source": "rest",
        "request_id": "a" * 64,
        "raw_sha256": "b" * 64,
        "stamp": correction.STAMP,
    }
    value.update(overrides)
    return value


class OverlayGoldenTests(unittest.TestCase):
    def test_strict_ledger_mapping_is_golden(self) -> None:
        parsed = correction.parse_ledger_overlay_row(ledger_row())
        self.assertEqual(parsed["final"]["high"], "12.5")
        self.assertEqual(parsed["old"]["taker_buy_base"], "55")
        self.assertTrue(parsed["is_path"])
        self.assertFalse(parsed["is_funding_mark"])

    def test_unknown_or_missing_json_field_fails(self) -> None:
        for payload in (
            {"open": "10"},
            {
                "open": "10",
                "high": "12",
                "low": "9",
                "close": "11",
                "volume": "100",
                "extra": "forbidden",
            },
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(correction.CorrectionContractError):
                    correction.parse_ledger_overlay_row(
                        ledger_row(
                            old_ohlcv=json.dumps(
                                payload, separators=(",", ":"), sort_keys=True
                            )
                        )
                    )

    def test_non_monotonic_or_unstamped_row_fails(self) -> None:
        for overrides in (
            {"classification": "FINAL_EXACT"},
            {"classification": "SOURCE_CONFLICT_NON_MONOTONIC"},
            {"stamp": "PROMOTION_ELIGIBLE"},
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaises(correction.CorrectionContractError):
                    correction.parse_ledger_overlay_row(
                        ledger_row(**overrides)
                    )

    def test_funding_mark_close_time_change_fails(self) -> None:
        with self.assertRaises(correction.CorrectionContractError):
            correction.parse_ledger_overlay_row(
                ledger_row(
                    is_path=False,
                    is_funding_mark=True,
                    final_close_time=2000,
                )
            )

    def test_role_scoped_overlay_is_not_visible_to_membership(self) -> None:
        base = pd.DataFrame(
            [
                {
                    "open_time": 1000,
                    "open": 10.0,
                    "high": 12.0,
                    "low": 9.0,
                    "close": 11.0,
                    "volume": 100.0,
                    "close_time": 1999,
                    "quote_volume": 1050.0,
                    "trade_count": 20.0,
                    "taker_buy_base": 55.0,
                    "taker_buy_quote": 575.0,
                }
            ]
        )
        parsed = correction.parse_ledger_overlay_row(ledger_row())
        overlay_map = {correction._overlay_map_key(parsed): parsed}
        membership = correction.apply_role_scoped_overlay(
            base,
            overlay_map,
            symbol="BTCUSDT",
            timeframe="1h",
            role="membership",
        )
        outcome = correction.apply_role_scoped_overlay(
            base,
            overlay_map,
            symbol="BTCUSDT",
            timeframe="1h",
            role="outcome_path",
        )
        self.assertEqual(float(membership.iloc[0]["high"]), 12.0)
        self.assertEqual(float(outcome.iloc[0]["high"]), 12.5)
        self.assertEqual(float(membership.iloc[0]["taker_buy_base"]), 55.0)
        self.assertEqual(float(outcome.iloc[0]["taker_buy_base"]), 60.0)
        self.assertEqual(float(base.iloc[0]["high"]), 12.0)

    def test_unapproved_composite_role_fails(self) -> None:
        with self.assertRaises(correction.CorrectionContractError):
            correction.apply_role_scoped_overlay(
                pd.DataFrame(),
                {},
                symbol="BTCUSDT",
                timeframe="1h",
                role="candidate_feature",
            )


class LeakageAndBoundaryTests(unittest.TestCase):
    def test_old_paired_outcomes_are_gated_until_compute_complete(self) -> None:
        gate = correction.OldOutcomeReadGate()
        with self.assertRaises(correction.CorrectionContractError):
            gate.read_parquet(Path("forbidden.parquet"))
        gate.mark_complete()
        with mock.patch.object(
            correction.pq, "read_table", return_value=pa.table({"x": [1]})
        ) as reader:
            table = gate.read_parquet(Path("allowed.parquet"))
        self.assertEqual(table.num_rows, 1)
        reader.assert_called_once()

    def test_network_is_fail_closed(self) -> None:
        with correction.network_forbidden():
            with self.assertRaises(correction.CorrectionContractError):
                urllib.request.urlopen("https://example.invalid")

    def test_corrected_compute_requires_implementation_seal_sha(self) -> None:
        with self.assertRaises(
            correction.CorrectionContractError
        ), tempfile.TemporaryDirectory() as temp:
            correction.verify_implementation_seal(Path(temp), "")

    def test_fresh_compute_has_no_old_attempt_state_parameter(self) -> None:
        parameters = inspect.signature(correction._compute_fresh).parameters
        self.assertNotIn("old_attempts", parameters)
        self.assertNotIn("old_included", parameters)
        self.assertNotIn("old_market_regime", parameters)
        source = inspect.getsource(correction._compute_fresh)
        self.assertNotIn("OLD_RUN_REL", source)
        self.assertNotIn("paired_outcomes", source)

    def test_frozen_compute_reuse_map_has_transitive_sources(self) -> None:
        required = {
            (
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/__init__.py"
            ),
            (
                "research_lab/validation_harness/"
                "alpha_discovery_v1/__init__.py"
            ),
            (
                "research_lab/validation_harness/"
                "alpha_discovery_v1/metrics_core.py"
            ),
        }
        self.assertTrue(
            required.issubset(correction.FROZEN_SOURCE_SHA256.keys())
        )
        source = inspect.getsource(correction._load_frozen_compute)
        self.assertIn("block_bootstrap_mean_ci", source)
        self.assertIn("replay_side is not replay_side", source)

    def test_path_funding_and_both_exposure_roles_are_golden(self) -> None:
        attempts = pd.DataFrame(
            [
                {
                    "cohort": "15m_to_1h",
                    "symbol": symbol,
                    "decision_time": 999,
                    "included": True,
                }
                for symbol in ("PATH", "MARK", "BOTH")
            ]
        )
        records = [
            {
                "symbol": "PATH",
                "timeframe": "15m",
                "open_time": 1000,
                "is_path": True,
                "is_funding_mark": False,
            },
            {
                "symbol": "MARK",
                "timeframe": "1h",
                "open_time": 0,
                "is_path": False,
                "is_funding_mark": True,
            },
            {
                "symbol": "BOTH",
                "timeframe": "15m",
                "open_time": 1000,
                "is_path": True,
                "is_funding_mark": False,
            },
            {
                "symbol": "BOTH",
                "timeframe": "1h",
                "open_time": 0,
                "is_path": False,
                "is_funding_mark": True,
            },
        ]
        overlay_map = {
            correction._overlay_map_key(record): record for record in records
        }

        def funding_loader(symbol: str) -> pd.DataFrame:
            if symbol == "PATH":
                return pd.DataFrame()
            return pd.DataFrame({"timestamp": [2000]})

        def one_hour_loader(_: str) -> pd.DataFrame:
            return pd.DataFrame({"open_time": [0], "close_time": [999]})

        actual = correction._derive_exposure_from_frames(
            attempts,
            overlay_map,
            funding_loader=funding_loader,
            one_hour_loader=one_hour_loader,
        ).set_index("symbol")
        self.assertEqual(
            (
                bool(actual.loc["PATH", "path_exposed"]),
                bool(actual.loc["PATH", "funding_mark_exposed"]),
            ),
            (True, False),
        )
        self.assertEqual(
            (
                bool(actual.loc["MARK", "path_exposed"]),
                bool(actual.loc["MARK", "funding_mark_exposed"]),
            ),
            (False, True),
        )
        self.assertEqual(
            (
                bool(actual.loc["BOTH", "path_exposed"]),
                bool(actual.loc["BOTH", "funding_mark_exposed"]),
            ),
            (True, True),
        )


class DigestAndParityTests(unittest.TestCase):
    def test_canonical_jsonl_digest_matches_independent_arithmetic(self) -> None:
        frame = pd.DataFrame(
            [
                {
                    "cohort": "b",
                    "symbol": "Y",
                    "decision_time": 2,
                    "included": False,
                },
                {
                    "cohort": "a",
                    "symbol": "X",
                    "decision_time": 1,
                    "included": True,
                },
            ]
        )
        expected = correction.hashlib.sha256(
            b'["a","X",1]\n["b","Y",2]\n'
        ).hexdigest()
        actual = correction.ordered_jsonl_digest(
            frame, ("cohort", "symbol", "decision_time")
        )
        self.assertEqual(actual, expected)

    def _paired_table(self, value: float) -> pa.Table:
        return pa.Table.from_pylist(
            [
                {
                    "cohort": "15m_to_1h",
                    "symbol": "BTCUSDT",
                    "decision_time": 1,
                    "metric": value,
                    "label": "timeout",
                }
            ],
            schema=pa.schema(
                [
                    ("cohort", pa.string()),
                    ("symbol", pa.string()),
                    ("decision_time", pa.int64()),
                    ("metric", pa.float64()),
                    ("label", pa.string()),
                ]
            ),
        )

    def test_unaffected_parity_accepts_ieee_exact(self) -> None:
        table = self._paired_table(0.25)
        correction.assert_unaffected_arrow_parity(table, table, set())

    def test_unaffected_parity_rejects_float_bit_drift(self) -> None:
        with self.assertRaises(correction.CorrectionContractError):
            correction.assert_unaffected_arrow_parity(
                self._paired_table(0.25),
                self._paired_table(0.25000000000000006),
                set(),
            )

    def test_positive_and_negative_zero_are_distinct(self) -> None:
        with self.assertRaises(correction.CorrectionContractError):
            correction.assert_unaffected_arrow_parity(
                self._paired_table(0.0),
                self._paired_table(-0.0),
                set(),
            )

    def test_nan_is_forbidden_even_when_both_sides_nan(self) -> None:
        with self.assertRaises(correction.CorrectionContractError):
            correction.assert_unaffected_arrow_parity(
                self._paired_table(float("nan")),
                self._paired_table(float("nan")),
                set(),
            )

    def test_schema_or_column_order_drift_fails(self) -> None:
        old = self._paired_table(0.25)
        new = pa.table(
            {
                "symbol": ["BTCUSDT"],
                "cohort": ["15m_to_1h"],
                "decision_time": [1],
                "metric": [0.25],
                "label": ["timeout"],
            }
        )
        with self.assertRaises(correction.CorrectionContractError):
            correction.assert_unaffected_arrow_parity(old, new, set())


class SealGeneratorTests(unittest.TestCase):
    def test_pinned_floor_contains_code_tests_reviews_and_frozen_sources(self) -> None:
        pinned = {path.as_posix() for path in seal_generator.PINNED}
        self.assertIn(seal_generator.CURRENT_CODE_REL.as_posix(), pinned)
        self.assertIn(seal_generator.GENERATOR_REL.as_posix(), pinned)
        self.assertIn(seal_generator.TEST_REL.as_posix(), pinned)
        self.assertIn(seal_generator.PRE_RUN_REVIEW_REL.as_posix(), pinned)
        self.assertTrue(
            set(correction.FROZEN_SOURCE_SHA256).issubset(pinned)
        )

    def test_pre_run_review_requires_all_zero_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "review.json"
            passing = {
                "schema_version": (
                    "ProductionPublicCorrectionImplementationReviewV2_3"
                ),
                "stamp": correction.STAMP,
                "verdict": "PASS_PRE_RUN",
                "finding_counts": {
                    "blocker": 0,
                    "high": 0,
                    "medium": 0,
                    "low": 0,
                },
            }
            path.write_text(json.dumps(passing), encoding="utf-8")
            self.assertEqual(
                seal_generator._verify_review(path)["verdict"],
                "PASS_PRE_RUN",
            )
            passing["finding_counts"]["low"] = 1
            path.write_text(json.dumps(passing), encoding="utf-8")
            with self.assertRaises(correction.CorrectionContractError):
                seal_generator._verify_review(path)

    def test_seal_generator_refuses_existing_corrected_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / correction.CORRECTED_RUN_REL).mkdir(parents=True)
            with mock.patch.object(
                seal_generator, "verify_operator_scope", return_value={}
            ):
                with self.assertRaises(correction.CorrectionContractError):
                    seal_generator.build(root)

    def test_compute_rejects_runtime_dependency_drift(self) -> None:
        seal = {
            "schema_version": (
                "ProductionPublicCorrectionImplementationSealV2_3"
            ),
            "status": "FROZEN_BEFORE_CORRECTED_COMPUTE",
            "authority": correction.AUTHORITY,
            "stamp": correction.STAMP,
            "operator_seal_sha256": (
                correction.EXPECTED_OPERATOR_SEAL_SHA256
            ),
            "files": {},
            "runtime_dependencies": {
                "python": "0.0.0",
                "numpy": "0",
                "pandas": "0",
                "pyarrow": "0",
                "pyyaml": "0",
            },
        }
        with mock.patch.object(
            correction, "_verify_exact_file"
        ), mock.patch.object(
            correction, "load_json", return_value=seal
        ), mock.patch.object(
            correction, "_verify_canonical_signature"
        ), mock.patch.object(
            correction, "IMPLEMENTATION_REQUIRED_FILES", ()
        ):
            with self.assertRaisesRegex(
                correction.CorrectionContractError,
                "runtime dependency drift",
            ):
                correction.verify_implementation_seal(Path("."), "sealed")


if __name__ == "__main__":
    unittest.main()
