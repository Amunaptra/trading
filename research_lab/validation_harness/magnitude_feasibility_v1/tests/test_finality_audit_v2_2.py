from __future__ import annotations

import io
import json
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
)
from research_lab.validation_harness.magnitude_feasibility_v1.finality_audit_v2_2 import (
    LEDGER_SCHEMA,
    _assert_fetch_not_finalized,
    _load_frozen_klines_with_taker,
    _ledger_record,
    classify_rows,
    parse_vision_archive_v2_2,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_common_v2 import (
    ResponseContractViolation,
    ResumeValidationError,
)
from research_lab.validation_harness.magnitude_feasibility_v1.production_public_fetch_v2 import (
    ArtifactStore,
    DayUnit,
)


def row(**overrides: object) -> dict[str, object]:
    value: dict[str, object] = {
        "open": "10",
        "high": "12",
        "low": "9",
        "close": "11",
        "volume": "100",
        "close_time": 1999,
        "quote_volume": "1050",
        "trade_count": 20,
        "taker_buy_base": "55",
        "taker_buy_quote": "575",
    }
    value.update(overrides)
    return value


class FinalityClassificationTests(unittest.TestCase):
    def test_exact_is_golden(self) -> None:
        classification, invariants = classify_rows(row(), row())
        self.assertEqual(classification, "FINAL_EXACT")
        self.assertTrue(invariants["all_compared_fields_equal"])

    def test_provisional_monotonic_accepts_accumulation(self) -> None:
        final = row(
            high="12.5",
            low="8.5",
            close="11.5",
            volume="110",
            quote_volume="1160",
            trade_count=22,
            taker_buy_base="60",
            taker_buy_quote="630",
        )
        classification, invariants = classify_rows(row(), final)
        self.assertEqual(classification, "PROVISIONAL_MONOTONIC")
        self.assertTrue(all(invariants.values()))

    def test_volume_decrease_is_non_monotonic(self) -> None:
        classification, invariants = classify_rows(
            row(), row(volume="99")
        )
        self.assertEqual(
            classification, "SOURCE_CONFLICT_NON_MONOTONIC"
        )
        self.assertFalse(invariants["volume_non_decreasing"])

    def test_open_change_is_non_monotonic(self) -> None:
        classification, invariants = classify_rows(
            row(), row(open="10.1", high="12.1")
        )
        self.assertEqual(
            classification, "SOURCE_CONFLICT_NON_MONOTONIC"
        )
        self.assertFalse(invariants["open_equal"])

    def test_taker_accumulation_decrease_is_non_monotonic(self) -> None:
        for field in ("taker_buy_base", "taker_buy_quote"):
            with self.subTest(field=field):
                classification, _ = classify_rows(
                    row(), row(**{field: "54"})
                )
                self.assertEqual(
                    classification, "SOURCE_CONFLICT_NON_MONOTONIC"
                )

    def test_path_gap_is_explicit(self) -> None:
        classification, invariants = classify_rows(row(), None)
        self.assertEqual(classification, "PUBLIC_SOURCE_PATH_GAP")
        self.assertFalse(invariants["final_row_present"])

    def test_ledger_record_matches_frozen_arrow_schema(self) -> None:
        key = SimpleNamespace(
            symbol="BTCUSDT",
            timeframe="1h",
            open_time=1000,
            is_path=True,
            is_funding_mark=False,
        )
        record = _ledger_record(
            key,
            row(),
            row(volume="101"),
            {
                "source": "rest",
                "request_id": "a" * 64,
                "raw_sha256": "b" * 64,
            },
        )
        table = pa.Table.from_pylist([record], schema=LEDGER_SCHEMA)
        self.assertEqual(table.num_rows, 1)
        self.assertEqual(
            record["classification"], "PROVISIONAL_MONOTONIC"
        )


class ImmutableResumeTests(unittest.TestCase):
    def test_finalized_fetch_forbids_refetch(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "fetch_report.json").write_text(
                "{}", encoding="utf-8"
            )
            with self.assertRaises(ResumeValidationError):
                _assert_fetch_not_finalized(root)

    def test_http_and_day_marker_resume(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = ArtifactStore(Path(temp))
            identity = {
                "source_host": "fapi.binance.com",
                "source_path": "/fapi/v1/klines",
                "request_params": {
                    "symbol": "BTCUSDT",
                    "interval": "1h",
                },
            }
            artifact = store.commit_http(
                identity=identity,
                kind="rest_kline",
                status=200,
                body=b"[]",
                final_url_host="fapi.binance.com",
            )
            resumed = store.load_http(
                identity=identity, kind="rest_kline"
            )
            self.assertIsNotNone(resumed)
            self.assertTrue(resumed.resumed)
            self.assertEqual(resumed.response_sha256, artifact.response_sha256)
            unit = DayUnit("BTCUSDT", "1h", "2026-07-01")
            store.commit_day(
                unit,
                source="rest",
                rows=0,
                rest=artifact,
                vision=None,
                checksum=None,
                published_checksum=None,
            )
            self.assertTrue(store.load_day(unit).resumed)

    def test_raw_conflict_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = ArtifactStore(Path(temp))
            identity = {
                "source_host": "fapi.binance.com",
                "source_path": "/fapi/v1/klines",
                "request_params": {"symbol": "BTCUSDT"},
            }
            artifact = store.commit_http(
                identity=identity,
                kind="rest_kline",
                status=200,
                body=b"[]",
                final_url_host="fapi.binance.com",
            )
            marker_path = (
                Path(temp)
                / "markers"
                / "http"
                / f"{artifact.request_id}.complete.json"
            )
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
            raw_path = Path(temp) / marker["raw_path"]
            raw_path.write_bytes(b"corrupt")
            with self.assertRaises(ResumeValidationError):
                store.load_http(identity=identity, kind="rest_kline")


class VisionHardeningTests(unittest.TestCase):
    def _archive(
        self, name: str, rows: int = 0, *, symlink: bool = False
    ) -> bytes:
        stream = io.BytesIO()
        info = zipfile.ZipInfo(name)
        if symlink:
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
        body = "\n".join(
            ",".join(
                [
                    str(1782864000000 + index * 3_600_000),
                    "10",
                    "12",
                    "9",
                    "11",
                    "100",
                    str(1782867599999 + index * 3_600_000),
                    "1050",
                    "20",
                    "55",
                    "575",
                    "0",
                ]
            )
            for index in range(rows)
        )
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(info, body)
        return stream.getvalue()

    def test_nested_backslash_and_symlink_members_fail(self) -> None:
        unit = DayUnit("BTCUSDT", "1h", "2026-07-01")
        for body in (
            self._archive(r"nested\BTCUSDT-1h.csv"),
            self._archive("BTCUSDT-1h.csv", symlink=True),
        ):
            with self.subTest():
                with self.assertRaises(ResponseContractViolation):
                    parse_vision_archive_v2_2(
                        body,
                        unit,
                        window_end_exclusive_ms=1782950400000,
                        maximum_rows=24,
                    )

    def test_timeframe_row_limit_is_fail_closed(self) -> None:
        unit = DayUnit("BTCUSDT", "1h", "2026-07-01")
        with self.assertRaises(ResponseContractViolation):
            parse_vision_archive_v2_2(
                self._archive("BTCUSDT-1h.csv", rows=25),
                unit,
                window_end_exclusive_ms=1783036800000,
                maximum_rows=24,
            )


class FrozenOldReaderTests(unittest.TestCase):
    def _partition(
        self, root: Path, *, include_taker_base: bool = True
    ) -> Path:
        path = (
            root
            / "klines"
            / "symbol=BTCUSDT"
            / "timeframe=1h"
            / "year=2026"
            / "month=07"
            / "data.parquet"
        )
        path.parent.mkdir(parents=True)
        rows = [
            {
                "open_time": 1000,
                "open": 10,
                "high": 12,
                "low": 9,
                "close": 11,
                "volume": 100,
                "close_time": 1999,
                "quote_volume": 1050,
                "trade_count": 20,
                "taker_buy_base": 55,
                "taker_buy_quote": 575,
                "symbol": "BTCUSDT",
                "timeframe": "1h",
            },
            {
                "open_time": 1000,
                "open": 10,
                "high": 12.5,
                "low": 9,
                "close": 11.5,
                "volume": 101,
                "close_time": 2999,
                "quote_volume": 1060,
                "trade_count": 21,
                "taker_buy_base": 56,
                "taker_buy_quote": 585,
                "symbol": "BTCUSDT",
                "timeframe": "1h",
            },
        ]
        frame = pd.DataFrame(rows)
        if not include_taker_base:
            frame = frame.drop(columns=["taker_buy_base"])
        frame.to_parquet(path, index=False)
        return path

    def test_reader_retains_taker_and_keep_last_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._partition(root)
            frame = _load_frozen_klines_with_taker(
                root, "BTCUSDT", "1h", ExplicitBounds(0, 10_000)
            )
            self.assertEqual(len(frame), 1)
            self.assertEqual(float(frame.iloc[0]["taker_buy_base"]), 56)
            self.assertEqual(int(frame.iloc[0]["close_time"]), 2999)

    def test_reader_rejects_missing_taker_base(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._partition(root, include_taker_base=False)
            with self.assertRaises(ResponseContractViolation):
                _load_frozen_klines_with_taker(
                    root, "BTCUSDT", "1h", ExplicitBounds(0, 10_000)
                )


if __name__ == "__main__":
    unittest.main()
