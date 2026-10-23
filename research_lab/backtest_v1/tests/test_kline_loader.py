"""Loads monthly kline parquet partitions into one clean DataFrame.
Handles the known dtype-mismatch quirk (symbol column encoded differently
across files written by different pandas/pyarrow versions)."""
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from research_lab.backtest_v1.kline_loader import load


def write_month_file(root, symbol, timeframe, year, month, rows, symbol_dtype='object'):
    out_dir = Path(root) / 'binance_um' / 'klines' / f'symbol={symbol}' / f'timeframe={timeframe}' / f'year={year}' / f'month={month:02d}'
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows, columns=['open_time', 'open', 'high', 'low', 'close', 'volume'])
    df['symbol'] = pd.Series([symbol] * len(df), dtype=symbol_dtype)
    df.to_parquet(out_dir / 'data.parquet', index=False)


class KlineLoaderTests(unittest.TestCase):
    def test_loads_single_month_sorted_and_filtered(self):
        with tempfile.TemporaryDirectory() as root:
            rows = [
                [1706745600000, 10, 11, 9, 10.5, 100],   # 2024-02-01T00:00:00Z
                [1706745600000 + 900000, 10.5, 11.5, 10, 11, 120],
            ]
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, rows)
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-03-01', root)
            self.assertEqual(len(df), 2)
            self.assertEqual(list(df['open_time']), sorted(df['open_time']))
            self.assertEqual(df.iloc[0]['close'], 10.5)

    def test_concatenates_across_month_boundary(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [[1706745600000, 1, 2, 0, 1, 1]])
            write_month_file(root, 'TESTUSDT', '15m', 2024, 3, [[1709251200000, 2, 3, 1, 2, 1]])
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-04-01', root)
            self.assertEqual(len(df), 2)

    def test_handles_mismatched_symbol_dtype_across_files(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [[1706745600000, 1, 2, 0, 1, 1]], symbol_dtype='object')
            write_month_file(root, 'TESTUSDT', '15m', 2024, 3, [[1709251200000, 2, 3, 1, 2, 1]], symbol_dtype='category')
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-04-01', root)
            self.assertEqual(len(df), 2)

    def test_deduplicates_on_open_time_keeping_last(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [
                [1706745600000, 1, 2, 0, 1, 1],
                [1706745600000, 999, 999, 999, 999, 999],
            ])
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-03-01', root)
            self.assertEqual(len(df), 1)
            self.assertEqual(df.iloc[0]['close'], 999)

    def test_missing_month_directory_is_skipped_not_an_error(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [[1706745600000, 1, 2, 0, 1, 1]])
            df = load('TESTUSDT', '15m', '2024-01-01', '2024-04-01', root)
            self.assertEqual(len(df), 1)

    def test_start_end_filter_excludes_out_of_range_rows(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [
                [1706745600000, 1, 2, 0, 1, 1],       # 2024-02-01
                [1709251200000 - 86400000, 2, 3, 1, 2, 1],  # 2024-02-29
            ])
            df = load('TESTUSDT', '15m', '2024-02-02', '2024-03-01', root)
            self.assertEqual(len(df), 1)


if __name__ == '__main__':
    unittest.main()
