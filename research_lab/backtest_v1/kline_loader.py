"""Loads monthly kline parquet partitions (symbol=.../timeframe=.../
year=.../month=.../data.parquet) into one clean, sorted, deduplicated
DataFrame. Reads each month file separately and normalizes the symbol
column's dtype before concatenating, because files written by different
pandas/pyarrow versions encode it differently (large_string vs
dictionary-encoded), which pyarrow's multi-file dataset reader cannot
merge directly.
"""
from pathlib import Path

import pandas as pd


def load(symbol, timeframe, start, end, parquet_root):
    start_ms = int(pd.Timestamp(start, tz='UTC').timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz='UTC').timestamp() * 1000)
    base = Path(parquet_root) / 'binance_um' / 'klines' / f'symbol={symbol}' / f'timeframe={timeframe}'
    frames = []
    if base.is_dir():
        for year_dir in sorted(base.glob('year=*')):
            for month_dir in sorted(year_dir.glob('month=*')):
                file_path = month_dir / 'data.parquet'
                if not file_path.is_file():
                    continue
                frame = pd.read_parquet(file_path)
                if 'symbol' in frame.columns:
                    frame = frame.drop(columns=['symbol'])
                frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=['open_time', 'open', 'high', 'low', 'close', 'volume'])
    df = pd.concat(frames, ignore_index=True)
    df = df[(df['open_time'] >= start_ms) & (df['open_time'] < end_ms)]
    df = df.drop_duplicates(subset=['open_time'], keep='last')
    df = df.sort_values('open_time').reset_index(drop=True)
    return df[['open_time', 'open', 'high', 'low', 'close', 'volume']]
