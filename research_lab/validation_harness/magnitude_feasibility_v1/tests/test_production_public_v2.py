from __future__ import annotations

import asyncio
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from research_lab.validation_harness.magnitude_feasibility_v1.coverage_merge import (
    _merge_klines,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_common_v2 import (
    ResponseContractViolation,
    ResumeValidationError,
    SourceAuthorityViolation,
    UnresolvedSeriesFailure,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_fetch_v2 import (
    ArtifactStore,
    DayUnit,
    HttpArtifact,
    PublicHttpClient,
    _assert_url_authority,
    derive_day_units,
    parse_published_checksum,
    parse_vision_archive,
    validate_funding_page,
    validate_rest_kline,
)


DAY_START = 1_769_904_000_000  # 2026-02-01T00:00:00Z
DAY_END = DAY_START + 86_400_000
WINDOW_END = DAY_END + 86_400_000


def kline_row(
    open_time: int = DAY_START,
    *,
    open_value: str = "100",
    high: str = "102",
    low: str = "99",
    close: str = "101",
) -> list[object]:
    return [
        open_time,
        open_value,
        high,
        low,
        close,
        "12.5",
        open_time + 899_999,
        "1250",
        10,
        "6",
        "600",
        "0",
    ]


def artifact(status: int, body: bytes, *, kind: str = "rest") -> HttpArtifact:
    return HttpArtifact(
        request_id="a" * 64,
        source_host="fapi.binance.com",
        source_path="/fapi/v1/klines",
        request_params={},
        status=status,
        body=body,
        response_sha256=hashlib.sha256(body).hexdigest(),
        raw_path=Path(f"{kind}.bin"),
        resumed=False,
    )


def vision_zip(rows: list[list[object]], *, nested: bool = False) -> bytes:
    output = io.BytesIO()
    member = "nested/data.csv" if nested else "data.csv"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        text = "\n".join(",".join(str(value) for value in row) for row in rows)
        archive.writestr(member, text + "\n")
    return output.getvalue()


class ProductionPublicV2Tests(unittest.TestCase):
    def test_day_planner_adds_1h_mark_proxy_and_crossed_utc_day(self) -> None:
        entry = int(
            datetime(2026, 2, 1, 23, 45, tzinfo=timezone.utc).timestamp()
            * 1000
        )
        gaps = pd.DataFrame(
            [
                {
                    "cohort": "15m_to_1h",
                    "symbol": "BTCUSDT",
                    "decision_time": entry - 1,
                }
            ]
        )
        contract = {
            "cohorts": {
                "15m_to_1h": {
                    "path_bar": "15m",
                    "horizon_ms": 3_600_000,
                    "holding_bars": 4,
                }
            }
        }
        units = derive_day_units(gaps, contract)
        self.assertIn(DayUnit("BTCUSDT", "15m", "2026-02-01"), units)
        self.assertIn(DayUnit("BTCUSDT", "15m", "2026-02-02"), units)
        self.assertIn(DayUnit("BTCUSDT", "1h", "2026-02-01"), units)
        self.assertIn(DayUnit("BTCUSDT", "1h", "2026-02-02"), units)

    def test_source_authority_rejects_wrong_host(self) -> None:
        with self.assertRaises(SourceAuthorityViolation):
            _assert_url_authority("https://example.com/fapi/v1/klines", "fapi.binance.com")

    def test_rest_kline_filled_day_is_authoritative(self) -> None:
        unit = DayUnit("BTCUSDT", "15m", "2026-02-01")
        body = json.dumps([kline_row(unit.day_start_ms)]).encode()
        rows, eligible = validate_rest_kline(
            artifact(200, body),
            unit,
            window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
            maximum_rows=96,
        )
        self.assertEqual(len(rows), 1)
        self.assertFalse(eligible)

    def test_rest_empty_and_selected_400_are_vision_eligible(self) -> None:
        unit = DayUnit("OLDUSDT", "1h", "2026-02-01")
        rows, eligible = validate_rest_kline(
            artifact(200, b"[]"),
            unit,
            window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
            maximum_rows=96,
        )
        self.assertEqual(rows, [])
        self.assertTrue(eligible)
        rows, eligible = validate_rest_kline(
            artifact(400, b'{"code":-1121,"msg":"Invalid symbol."}'),
            unit,
            window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
            maximum_rows=96,
        )
        self.assertEqual(rows, [])
        self.assertTrue(eligible)

    def test_rest_other_400_is_fatal(self) -> None:
        unit = DayUnit("BTCUSDT", "15m", "2026-02-01")
        with self.assertRaises(UnresolvedSeriesFailure):
            validate_rest_kline(
                artifact(400, b'{"code":-1100,"msg":"bad"}'),
                unit,
                window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
                maximum_rows=96,
            )

    def test_rest_rejects_invalid_ohlc_and_day_escape(self) -> None:
        unit = DayUnit("BTCUSDT", "15m", "2026-02-01")
        invalid = kline_row(unit.day_start_ms, high="98")
        with self.assertRaises(ResponseContractViolation):
            validate_rest_kline(
                artifact(200, json.dumps([invalid]).encode()),
                unit,
                window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
                maximum_rows=96,
            )
        escaped = kline_row(unit.day_end_exclusive_ms)
        with self.assertRaises(ResponseContractViolation):
            validate_rest_kline(
                artifact(200, json.dumps([escaped]).encode()),
                unit,
                window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
                maximum_rows=96,
            )

    def test_vision_checksum_and_single_member_validation(self) -> None:
        unit = DayUnit("BTCUSDT", "15m", "2026-02-01")
        body = vision_zip([kline_row(unit.day_start_ms)])
        checksum = hashlib.sha256(body).hexdigest()
        self.assertEqual(
            parse_published_checksum(
                f"{checksum}  BTCUSDT-15m-2026-02-01.zip\n".encode(),
                "BTCUSDT-15m-2026-02-01.zip",
            ),
            checksum,
        )
        rows = parse_vision_archive(
            body,
            unit,
            window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
            maximum_rows=96,
        )
        self.assertEqual(len(rows), 1)
        with self.assertRaises(ResponseContractViolation):
            parse_vision_archive(
                vision_zip([kline_row(unit.day_start_ms)], nested=True),
                unit,
                window_end_exclusive_ms=unit.day_end_exclusive_ms + 1,
                maximum_rows=96,
            )

    def test_funding_validation_rejects_bounds_and_conflicts(self) -> None:
        good = [
            {"fundingTime": DAY_START, "fundingRate": "0.0001"},
            {"fundingTime": DAY_START + 28_800_000, "fundingRate": "-0.0002"},
        ]
        rows, duplicates = validate_funding_page(
            artifact(200, json.dumps(good).encode()),
            start_ms=DAY_START,
            end_exclusive_ms=DAY_END,
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual(duplicates, 0)
        conflicting = [good[0], {**good[0], "fundingRate": "0.9"}]
        with self.assertRaises(ResponseContractViolation):
            validate_funding_page(
                artifact(200, json.dumps(conflicting).encode()),
                start_ms=DAY_START,
                end_exclusive_ms=DAY_END,
            )

    def test_merge_ignores_volume_but_fails_ohlc_conflict(self) -> None:
        existing = pd.DataFrame(
            [
                {
                    "open_time": DAY_START,
                    "open": 100.0,
                    "high": 102.0,
                    "low": 99.0,
                    "close": 101.0,
                    "volume": 1.0,
                    "close_time": DAY_START + 899_999,
                    "symbol": "BTCUSDT",
                    "timeframe": "15m",
                }
            ]
        )
        fetched = pd.DataFrame(
            [
                {
                    "open_time": DAY_START,
                    "open": 100.0,
                    "high": 102.0,
                    "low": 99.0,
                    "close": 101.0,
                    "_open_decimal": 100,
                    "_high_decimal": 102,
                    "_low_decimal": 99,
                    "_close_decimal": 101,
                    "volume": 999.0,
                    "close_time": DAY_START + 899_999,
                    "symbol": "BTCUSDT",
                    "timeframe": "15m",
                }
            ]
        )
        _, overlay, conflicts = _merge_klines(
            existing, fetched, "BTCUSDT", "15m"
        )
        self.assertEqual(conflicts, 0)
        self.assertTrue(overlay.empty)
        fetched.loc[0, "_close_decimal"] = 103
        _, _, conflicts = _merge_klines(
            existing, fetched, "BTCUSDT", "15m"
        )
        self.assertEqual(conflicts, 1)

    def test_artifact_store_detects_raw_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = ArtifactStore(Path(temp))
            identity = {
                "source_host": "fapi.binance.com",
                "source_path": "/fapi/v1/klines",
                "request_params": {"symbol": "BTCUSDT"},
            }
            committed = store.commit_http(
                identity=identity,
                kind="rest_kline",
                status=200,
                body=b"[]",
                final_url_host="fapi.binance.com",
            )
            self.assertIsNotNone(
                store.load_http(identity=identity, kind="rest_kline")
            )
            committed.raw_path.write_bytes(b"corrupt")
            with self.assertRaises(ResumeValidationError):
                store.load_http(identity=identity, kind="rest_kline")

    def test_failed_http_body_is_immutable(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = ArtifactStore(Path(temp))
            identity = {
                "source_host": "fapi.binance.com",
                "source_path": "/fapi/v1/klines",
                "request_params": {"symbol": "BTCUSDT"},
            }
            first = store.store_failed_http(
                identity=identity,
                kind="rest_kline",
                attempt=1,
                status=429,
                body=b'{"code":-1003}',
            )
            second = store.store_failed_http(
                identity=identity,
                kind="rest_kline",
                attempt=1,
                status=429,
                body=b'{"code":-1003}',
            )
            self.assertEqual(first, second)
            self.assertTrue(first.is_file())

    def test_public_client_rejects_unapproved_host_before_network(self) -> None:
        class DummySession:
            pass

        with tempfile.TemporaryDirectory() as temp:
            client = PublicHttpClient(
                session=DummySession(),
                store=ArtifactStore(Path(temp)),
                limiter=type("Limiter", (), {"acquire": lambda self: None})(),
                max_concurrency=1,
                timeout_seconds=1,
                max_attempts=1,
                retry_backoff_seconds=(0,),
                retry_http_status=(),
            )
            with self.assertRaises(SourceAuthorityViolation):
                asyncio.run(
                    client.get(
                        source_host="example.com",
                        source_path="/fapi/v1/klines",
                        params={},
                        kind="rest_kline",
                        accepted_statuses=(200,),
                    )
                )


if __name__ == "__main__":
    unittest.main()
