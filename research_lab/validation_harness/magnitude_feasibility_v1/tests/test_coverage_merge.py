from __future__ import annotations

import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from research_lab.validation_harness.magnitude_feasibility_v1.coverage_merge import (
    _committed_pages,
    _funding_rows,
    _kline_rows,
    _merge_funding,
    _merge_klines,
)


def _kline(open_time: int, close: str = "1.0000000000004") -> list[object]:
    return [
        open_time,
        "1",
        "2",
        "0.5",
        close,
        "10",
        open_time + 899_999,
        "20",
        3,
        "4",
        "8",
        "0",
    ]


class MarkerTests(unittest.TestCase):
    def test_marker_is_authoritative_without_committed_ledger_row(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            raw = json.dumps([_kline(0)], separators=(",", ":")).encode()
            raw_rel = Path("raw/klines/page.json.gz")
            raw_path = root / raw_rel
            raw_path.parent.mkdir(parents=True)
            raw_path.write_bytes(gzip.compress(raw, mtime=0))
            marker = {
                "request": {
                    "endpoint": "/fapi/v1/klines",
                    "symbol": "BTCUSDT",
                    "timeframe": "15m",
                    "startTime": 0,
                    "endTime": 999,
                    "limit": 1000,
                },
                "http_status": 200,
                "final_url_host": "demo-fapi.binance.com",
                "response_sha256": hashlib.sha256(raw).hexdigest(),
                "raw_path": raw_rel.as_posix(),
            }
            marker["request_id"] = hashlib.sha256(
                json.dumps(
                    marker["request"],
                    ensure_ascii=False,
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            marker_path = root / "markers/klines/page.complete.json"
            marker_path.parent.mkdir(parents=True)
            marker_path.write_text(json.dumps(marker), encoding="utf-8")
            pages = _committed_pages(root)
            self.assertEqual(
                len(pages[("/fapi/v1/klines", "BTCUSDT", "15m")]), 1
            )

    def test_marker_path_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            marker_path = root / "markers/klines/page.complete.json"
            marker_path.parent.mkdir(parents=True)
            request = {
                "endpoint": "/fapi/v1/klines",
                "symbol": "BTCUSDT",
                "timeframe": "15m",
            }
            request_id = hashlib.sha256(
                json.dumps(
                    request,
                    ensure_ascii=False,
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            marker_path.write_text(
                json.dumps(
                    {
                        "request_id": request_id,
                        "request": request,
                        "http_status": 200,
                        "final_url_host": "demo-fapi.binance.com",
                        "response_sha256": "b" * 64,
                        "raw_path": "../escape.json.gz",
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(RuntimeError):
                _committed_pages(root)


class DecimalMergeTests(unittest.TestCase):
    def test_rest_decimal_is_compared_before_float_round_trip(self):
        pages = [{"_payload": [_kline(0, close="1.0000000000004")]}]
        fetched = _kline_rows(pages, "BTCUSDT", "15m")
        existing = pd.DataFrame(
            [
                {
                    "open_time": 0,
                    "open": 1.0,
                    "high": 2.0,
                    "low": 0.5,
                    "close": 1.0,
                    "volume": 10.0,
                    "close_time": 899_999,
                    "quote_volume": 20.0,
                    "trade_count": 3,
                    "taker_buy_base": 4.0,
                    "taker_buy_quote": 8.0,
                    "symbol": "BTCUSDT",
                    "timeframe": "15m",
                }
            ]
        )
        merged, overlay, conflicts = _merge_klines(
            existing, fetched, "BTCUSDT", "15m"
        )
        self.assertEqual(conflicts, 0)
        self.assertTrue(overlay.empty)
        self.assertEqual(len(merged), 1)

    def test_true_funding_conflict_is_counted_and_hidden_columns_not_persisted(self):
        fetched = _funding_rows(
            [
                {
                    "_payload": [
                        {"fundingTime": 1, "fundingRate": "0.000000000002"}
                    ]
                }
            ],
            "BTCUSDT",
        )
        existing = pd.DataFrame(
            [{"timestamp": 1, "funding_rate": 0.0, "symbol": "BTCUSDT"}]
        )
        _, overlay, conflicts = _merge_funding(existing, fetched, "BTCUSDT")
        self.assertEqual(conflicts, 1)
        self.assertTrue(overlay.empty)
        self.assertFalse(any(column.startswith("_") for column in overlay.columns))

    def test_missing_row_is_overlay_only(self):
        fetched = _funding_rows(
            [
                {
                    "_payload": [
                        {"fundingTime": 2, "fundingRate": "0.0001"}
                    ]
                }
            ],
            "BTCUSDT",
        )
        existing = pd.DataFrame(
            [{"timestamp": 1, "funding_rate": 0.0, "symbol": "BTCUSDT"}]
        )
        merged, overlay, conflicts = _merge_funding(
            existing, fetched, "BTCUSDT"
        )
        self.assertEqual(conflicts, 0)
        self.assertEqual(list(overlay["timestamp"]), [2])
        self.assertEqual(list(merged["timestamp"]), [1, 2])
        self.assertFalse(any(column.startswith("_") for column in merged.columns))


if __name__ == "__main__":
    unittest.main()
