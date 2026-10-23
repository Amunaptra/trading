from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_lab.validation_harness.magnitude_feasibility_v1 import (
    production_public_fetch_v2_1 as fetch_v2_1,
    production_public_merge_v2_1 as merge_v2_1,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_common_v2 import (
    ResponseContractViolation,
    ResumeValidationError,
    UnresolvedSeriesFailure,
    canonical_json_bytes,
    canonical_sha256,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_common_v2_1 import (
    FETCH_ROOT_REL,
    FUNDING_FETCH_REPORT_REL,
    V2_FETCH_ROOT_REL,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_fetch_v2 import (
    HttpArtifact,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_merge_v2_1 import (
    funding_frame_for_symbol,
    typed_empty_funding_frame,
)


class FakeStore:
    async def append_validated(self, *args, **kwargs) -> None:
        return None


class FakeClient:
    def __init__(self, artifacts: list[HttpArtifact]) -> None:
        self.artifacts = list(artifacts)
        self.store = FakeStore()

    async def get(self, **kwargs) -> HttpArtifact:
        if not self.artifacts:
            raise AssertionError("unexpected request")
        return self.artifacts.pop(0)


def funding_artifact(body: bytes) -> HttpArtifact:
    return HttpArtifact(
        request_id="request",
        source_host="fapi.binance.com",
        source_path="/fapi/v1/fundingRate",
        request_params={},
        status=200,
        body=body,
        response_sha256="response",
        raw_path=Path("unused"),
        resumed=False,
    )


class ProductionPublicV2_1Tests(unittest.IsolatedAsyncioTestCase):
    def _write_json(self, path: Path, value: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(value, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def test_carry_manifest_rejects_funding_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact = root / "raw.bin"
            artifact.write_bytes(b"funding")
            ledger = root / "ledger.jsonl"
            ledger.write_bytes(b"{}\n")
            manifest = {
                "selection_unit_count": 1,
                "funding_artifact_count": 0,
                "artifacts": [
                    {
                        "path": "raw.bin",
                        "kind": "rest_funding",
                        "sha256": hashlib.sha256(b"funding").hexdigest(),
                    }
                ],
                "ledger_projection": {
                    "path": "ledger.jsonl",
                    "sha256": hashlib.sha256(b"{}\n").hexdigest(),
                    "funding_row_count": 0,
                },
            }
            manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
            manifest_path = root / "carry.json"
            self._write_json(manifest_path, manifest)
            digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            with (
                patch.object(merge_v2_1, "EXPECTED_SELECTION_UNITS", 1),
                patch.object(
                    merge_v2_1,
                    "build_kline_carry_manifest",
                    return_value=(manifest_path, digest),
                ),
                self.assertRaises(ResponseContractViolation),
            ):
                merge_v2_1.verify_carry_manifest(
                    root, implementation_seal_sha256="seal"
                )

    def test_funding_reconciliation_rejects_bound_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fetch_root = root / FETCH_ROOT_REL
            plan = {
                "funding_symbols": ["BTCUSDT"],
            }
            plan["plan_payload_sha256"] = canonical_sha256(plan)
            self._write_json(fetch_root / "fetch_plan.json", plan)
            report = {
                "implementation_seal_sha256": "seal",
                "funding_symbols": 1,
                "unresolved_series_failures": 0,
                "observed_empty_symbols": [],
                "old_v2_funding_reuse": "FORBIDDEN",
                "results": [
                    {
                        "symbol": "BTCUSDT",
                        "page_requests": 1,
                        "rows": 1,
                        "observed_empty_rule_a": False,
                        "terminal": "short_page_empty_probe",
                    }
                ],
            }
            report["report_payload_sha256"] = canonical_sha256(report)
            self._write_json(root / FUNDING_FETCH_REPORT_REL, report)
            marker = {
                "kind": "rest_funding",
                "request_id": "request",
                "http_status": 200,
                "request": {
                    "request_params": {
                        "symbol": "BTCUSDT",
                        "startTime": "1000",
                        "endTime": "2999",
                    }
                },
            }
            self._write_json(
                fetch_root / "markers/http/request.complete.json", marker
            )
            body = json.dumps(
                [{"fundingTime": 1500, "fundingRate": "0.0001"}]
            ).encode()
            contract = {
                "window": {
                    "start_inclusive": "1970-01-01T00:00:01Z",
                    "end_exclusive": "1970-01-01T00:00:02Z",
                }
            }
            with (
                patch.object(merge_v2_1, "EXPECTED_FUNDING_SYMBOLS", 1),
                patch.object(merge_v2_1, "OBSERVED_EMPTY_SYMBOLS", frozenset()),
                patch.object(
                    merge_v2_1,
                    "_load_http_marker",
                    return_value=(marker, body),
                ),
                self.assertRaisesRegex(
                    ResponseContractViolation, "funding end bound drift"
                ),
            ):
                merge_v2_1.verify_funding_fetch(
                    root,
                    contract,
                    implementation_seal_sha256="seal",
                )

    def test_completion_plan_hash_drift_fails_closed(self) -> None:
        units = [
            {
                "symbol": "AERGOUSDT",
                "timeframe": timeframe,
                "utc_day": f"2026-01-{index + 1:02d}",
            }
            for timeframe, count in (("15m", 51), ("1h", 47))
            for index in range(count)
        ]
        plan = {"selection_units": units}
        completion = {
            "schema_version": "BoundedAergoCompletionPlanV2_1",
            "stamp": "NOT_PROMOTION_ELIGIBLE",
            "implementation_seal_sha256": "seal",
            "v2_fetch_plan_file_sha256": (
                fetch_v2_1.EXPECTED_V2_FETCH_PLAN_FILE_SHA256
            ),
            "units": units,
        }
        completion["plan_payload_sha256"] = canonical_sha256(completion)
        validated = fetch_v2_1.validate_completion_plan(
            completion,
            plan,
            implementation_seal_sha256="seal",
        )
        self.assertEqual(len(validated["units"]), 98)
        completion["units"][0]["utc_day"] = "2099-01-01"
        with self.assertRaises(ResumeValidationError):
            fetch_v2_1.validate_completion_plan(
                completion,
                plan,
                implementation_seal_sha256="seal",
            )

    def test_marker_state_accepts_only_exact_bounded_complement(self) -> None:
        units = [
            {"symbol": "BTCUSDT", "timeframe": "15m", "utc_day": "2026-01-01"},
            {"symbol": "BTCUSDT", "timeframe": "1h", "utc_day": "2026-01-01"},
            {"symbol": "AERGOUSDT", "timeframe": "15m", "utc_day": "2026-01-01"},
            {"symbol": "AERGOUSDT", "timeframe": "1h", "utc_day": "2026-01-01"},
        ]
        plan = {"selection_units": units}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            marker_root = root / V2_FETCH_ROOT_REL / "markers" / "days"
            marker_root.mkdir(parents=True)
            for payload in units[:2]:
                path = marker_root / (
                    f"{canonical_sha256(payload)}.complete.json"
                )
                path.write_bytes(
                    canonical_json_bytes(
                        {"unit": payload, "source": "rest", "rows": 1}
                    )
                    + b"\n"
                )
            with (
                patch.object(fetch_v2_1, "EXPECTED_SELECTION_UNITS", 4),
                patch.object(fetch_v2_1, "EXPECTED_PRECOMPLETION_UNITS", 2),
                patch.object(
                    fetch_v2_1,
                    "EXPECTED_AERGO_COMPLETION",
                    {"15m": 1, "1h": 1},
                ),
            ):
                state = fetch_v2_1.marker_state(root, plan)
            self.assertEqual(state["state"], "PRECOMPLETION")
            self.assertEqual(len(state["missing"]), 2)

            completed = units[2]
            path = marker_root / (
                f"{canonical_sha256(completed)}.complete.json"
            )
            path.write_bytes(
                canonical_json_bytes(
                    {"unit": completed, "source": "rest", "rows": 1}
                )
                + b"\n"
            )
            with (
                patch.object(fetch_v2_1, "EXPECTED_SELECTION_UNITS", 4),
                patch.object(fetch_v2_1, "EXPECTED_PRECOMPLETION_UNITS", 2),
                patch.object(
                    fetch_v2_1,
                    "EXPECTED_AERGO_COMPLETION",
                    {"15m": 1, "1h": 1},
                ),
            ):
                partial = fetch_v2_1.marker_state(
                    root, plan, completion_units=units[2:]
                )
            self.assertEqual(partial["state"], "BOUNDED_PARTIAL")
            self.assertEqual(len(partial["missing"]), 1)

    async def test_exact_observed_empty_symbol_is_rule_a(self) -> None:
        result = await fetch_v2_1.fetch_funding_symbol_v2_1(
            FakeClient([funding_artifact(b"[]")]),
            "FISUSDT",
            {"rest_funding_pagination": {"maximum_pages_per_symbol": 4, "limit": 1000}},
            window_start_ms=1,
            window_end_exclusive_ms=100,
        )
        self.assertTrue(result.observed_empty_rule_a)
        self.assertEqual(result.rows, 0)
        self.assertEqual(result.page_requests, 1)
        self.assertEqual(
            result.terminal, "observed_empty_rule_A_uncovered"
        )

    async def test_nonsealed_empty_symbol_fails_closed(self) -> None:
        with self.assertRaises(UnresolvedSeriesFailure):
            await fetch_v2_1.fetch_funding_symbol_v2_1(
                FakeClient([funding_artifact(b"[]")]),
                "BTCUSDT",
                {
                    "rest_funding_pagination": {
                        "maximum_pages_per_symbol": 4,
                        "limit": 1000,
                    }
                },
                window_start_ms=1,
                window_end_exclusive_ms=100,
            )

    async def test_nonempty_funding_short_page_requires_empty_probe(self) -> None:
        first = json.dumps(
            [{"fundingTime": 10, "fundingRate": "0.0001"}]
        ).encode()
        result = await fetch_v2_1.fetch_funding_symbol_v2_1(
            FakeClient([funding_artifact(first), funding_artifact(b"[]")]),
            "BTCUSDT",
            {"rest_funding_pagination": {"maximum_pages_per_symbol": 4, "limit": 1000}},
            window_start_ms=1,
            window_end_exclusive_ms=100,
        )
        self.assertFalse(result.observed_empty_rule_a)
        self.assertEqual(result.rows, 1)
        self.assertEqual(result.page_requests, 2)
        self.assertEqual(result.terminal, "short_page_empty_probe")

    def test_typed_empty_funding_schema(self) -> None:
        frame = typed_empty_funding_frame()
        self.assertEqual(
            list(frame.columns), ["timestamp", "funding_rate", "symbol"]
        )
        self.assertEqual(str(frame.dtypes["timestamp"]), "int64")
        self.assertEqual(str(frame.dtypes["funding_rate"]), "float64")
        self.assertEqual(str(frame.dtypes["symbol"]), "string")
        self.assertTrue(frame.empty)

    def test_observed_empty_raw_rows_cannot_be_discarded(self) -> None:
        with self.assertRaises(ResponseContractViolation):
            funding_frame_for_symbol(
                "FISUSDT",
                [{"fundingTime": 10, "fundingRate": "0.0001"}],
            )


if __name__ == "__main__":
    unittest.main()
