import asyncio
import csv
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from research_lab.validation_harness.magnitude_feasibility_v1 import (
    production_public_fetch_v2_1 as fetch_v2_1,
    production_public_merge_v2_1 as merge_v2_1,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_common_v2 import (
    ResponseContractViolation,
    canonical_sha256,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_fetch_v2 import (
    CSV_COLUMNS,
    DayResult,
    DayUnit,
    HttpArtifact,
)


class FakeDayClient:
    def __init__(self, artifacts: list[HttpArtifact]) -> None:
        self.artifacts = list(artifacts)

    async def get(self, **kwargs) -> HttpArtifact:
        if not self.artifacts:
            raise AssertionError("unexpected request")
        return self.artifacts.pop(0)


class FakeDayStore:
    def __init__(self) -> None:
        self.validated: list[tuple[str, int, str]] = []

    def load_day(self, unit: DayUnit) -> None:
        return None

    async def append_validated(
        self,
        artifact: HttpArtifact,
        *,
        row_count: int,
        outcome: str,
    ) -> None:
        self.validated.append((artifact.request_id, row_count, outcome))

    def commit_day(
        self,
        unit: DayUnit,
        *,
        source: str,
        rows: int,
        rest: HttpArtifact,
        vision: HttpArtifact | None,
        checksum: HttpArtifact | None,
        published_checksum: str | None,
    ) -> DayResult:
        return DayResult(
            symbol=unit.symbol,
            timeframe=unit.timeframe,
            utc_day=unit.utc_day,
            source=source,
            rows=rows,
            rest_status=rest.status,
            vision_status=vision.status if vision else None,
            resumed=False,
        )


class ProductionPublicV2_1_1Tests(unittest.TestCase):
    def test_inherited_completion_plan_seal_is_immutable_lineage(self) -> None:
        units = [
            {
                "symbol": "AERGOUSDT",
                "timeframe": timeframe,
                "utc_day": f"day-{index}",
            }
            for timeframe, count in (("15m", 51), ("1h", 47))
            for index in range(count)
        ]
        plan = {"selection_units": units}
        completion = {
            "schema_version": "BoundedAergoCompletionPlanV2_1",
            "stamp": "NOT_PROMOTION_ELIGIBLE",
            "implementation_seal_sha256": (
                fetch_v2_1.INHERITED_COMPLETION_PLAN_SEAL_SHA256
            ),
            "v2_fetch_plan_file_sha256": (
                fetch_v2_1.EXPECTED_V2_FETCH_PLAN_FILE_SHA256
            ),
            "units": units,
        }
        completion["plan_payload_sha256"] = canonical_sha256(completion)
        validated = fetch_v2_1.validate_completion_plan(
            completion,
            plan,
            implementation_seal_sha256="new-seal",
        )
        self.assertEqual(
            validated["implementation_seal_sha256"],
            fetch_v2_1.INHERITED_COMPLETION_PLAN_SEAL_SHA256,
        )

    def _rows(self, count: int) -> list[list[str]]:
        start = DayUnit("AERGOUSDT", "15m", "2026-06-02").day_start_ms
        rows = []
        for index in range(count):
            open_time = start + index * 15 * 60 * 1000
            rows.append(
                [
                    str(open_time),
                    "1",
                    "2",
                    "0.5",
                    "1.5",
                    "10",
                    str(open_time + 15 * 60 * 1000 - 1),
                    "15",
                    "3",
                    "5",
                    "7.5",
                    "0",
                ]
            )
        return rows

    def _zip(
        self, rows: list[list[str]], header: tuple[str, ...] | None
    ) -> bytes:
        text = io.StringIO()
        writer = csv.writer(text, lineterminator="\n")
        if header is not None:
            writer.writerow(header)
        writer.writerows(rows)
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr(
                "AERGOUSDT-15m-2026-06-02.csv",
                text.getvalue().encode("utf-8"),
            )
        return output.getvalue()

    def _parse(self, body: bytes, maximum_rows: int = 96):
        return fetch_v2_1.parse_vision_archive_v2_1_1(
            body,
            DayUnit("AERGOUSDT", "15m", "2026-06-02"),
            window_end_exclusive_ms=1785542400000,
            maximum_rows=maximum_rows,
        )

    def test_exact_headers_and_headerless_rows_are_accepted(self) -> None:
        official = fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS
        for header in (CSV_COLUMNS, official, None):
            with self.subTest(header=header):
                self.assertEqual(
                    len(self._parse(self._zip(self._rows(96), header))),
                    96,
                )

    def test_unknown_mixed_repeated_and_nonfirst_headers_fail(self) -> None:
        unknown = list(fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS)
        unknown[8] = "trades"
        cases = [
            [unknown, *self._rows(1)],
            [
                list(fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS),
                list(fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS),
            ],
            [
                self._rows(1)[0],
                list(fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS),
            ],
        ]
        for rows in cases:
            with self.subTest(rows=rows):
                with self.assertRaises(ResponseContractViolation):
                    self._parse(self._zip(rows, None))

    def test_maximum_rows_applies_after_exact_header(self) -> None:
        body = self._zip(
            self._rows(97), fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS
        )
        with self.assertRaisesRegex(
            ResponseContractViolation, "exceeds maximum_rows"
        ):
            self._parse(body)

    def test_official_header_passes_completion_fetch_day(self) -> None:
        unit = DayUnit("AERGOUSDT", "15m", "2026-06-02")
        body = self._zip(
            self._rows(96), fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS
        )
        digest = hashlib.sha256(body).hexdigest()

        def artifact(
            request_id: str,
            status: int,
            payload: bytes,
            source_path: str,
        ) -> HttpArtifact:
            return HttpArtifact(
                request_id=request_id,
                source_host="data.binance.vision",
                source_path=source_path,
                request_params={},
                status=status,
                body=payload,
                response_sha256=hashlib.sha256(payload).hexdigest(),
                raw_path=Path("unused"),
                resumed=False,
            )

        rest = artifact(
            "rest",
            400,
            b'{"code":-1121,"msg":"Invalid symbol."}',
            "/fapi/v1/klines",
        )
        archive_path, checksum_path = fetch_v2_1._vision_paths(unit)
        vision = artifact("vision", 200, body, archive_path)
        checksum = artifact(
            "checksum",
            200,
            f"{digest}  {Path(archive_path).name}\n".encode(),
            checksum_path,
        )
        store = FakeDayStore()
        result = asyncio.run(
            fetch_v2_1.fetch_day_v2_1_1(
                FakeDayClient([rest, vision, checksum]),
                store,
                unit,
                {"rest_kline_day_validation": {"maximum_rows": 96}},
                window_end_exclusive_ms=1785542400000,
            )
        )
        self.assertEqual(result.source, "vision")
        self.assertEqual(result.rows, 96)
        self.assertEqual(
            store.validated,
            [
                ("rest", 0, "validated_vision_eligible"),
                ("checksum", 1, "validated_vision_checksum"),
                ("vision", 96, "validated_vision_authoritative"),
            ],
        )

    def test_official_header_passes_carry_and_merge_call_sites(self) -> None:
        unit = DayUnit("AERGOUSDT", "15m", "2026-06-02")
        body = self._zip(
            self._rows(96), fetch_v2_1.VISION_OFFICIAL_CSV_COLUMNS
        )
        digest = hashlib.sha256(body).hexdigest()
        rest_marker = {"http_status": 400}
        rest_body = b'{"code":-1121,"msg":"Invalid symbol."}'
        vision_marker = {
            "http_status": 200,
            "request": {
                "source_path": (
                    "/data/futures/um/daily/klines/AERGOUSDT/15m/"
                    "AERGOUSDT-15m-2026-06-02.zip"
                )
            },
        }
        checksum_marker = {"http_status": 200}
        checksum_body = (
            f"{digest}  AERGOUSDT-15m-2026-06-02.zip\n".encode()
        )
        lookup = {
            "rest": (rest_marker, rest_body),
            "vision": (vision_marker, body),
            "checksum": (checksum_marker, checksum_body),
        }
        day = {
            "unit": unit.payload(),
            "source": "vision",
            "rows": 96,
            "rest_request_id": "rest",
            "vision_request_id": "vision",
            "checksum_request_id": "checksum",
            "published_checksum": digest,
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            day_path = root / (
                f"{canonical_sha256(unit.payload())}.complete.json"
            )
            day_path.write_text(json.dumps(day), encoding="utf-8")
            with patch.object(
                fetch_v2_1,
                "_load_http_marker",
                side_effect=lambda _, request_id: lookup[request_id],
            ):
                marker, request_ids = fetch_v2_1._validate_day_semantics(
                    root,
                    day_path,
                    end_ms=1785542400000,
                    maximum_rows=96,
                )
            self.assertEqual(marker["rows"], 96)
            self.assertEqual(
                request_ids, ["rest", "vision", "checksum"]
            )

            marker_path = root / "day.json"
            marker_path.write_text(json.dumps(day), encoding="utf-8")
            carry = {
                "units": [
                    {
                        "unit": unit.payload(),
                        "day_marker_path": "day.json",
                    }
                ]
            }
            contract = {
                "window": {"end_exclusive": "2026-08-01T00:00:00Z"},
                "rest_kline_day_validation": {"maximum_rows": 96},
            }
            with patch.object(
                merge_v2_1,
                "_load_http_marker",
                return_value=(vision_marker, body),
            ):
                frames, gaps = merge_v2_1._kline_frames(
                    root, contract, carry
                )
            self.assertEqual(gaps, 0)
            self.assertEqual(len(frames[("AERGOUSDT", "15m")]), 96)


if __name__ == "__main__":
    unittest.main()
