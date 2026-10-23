"""Bar-by-bar momentum simulator. Entry at the bar AFTER a long_signal/
short_signal's open (no lookahead), same convention as the other two
engines. Both target and stop are fixed at entry from the SIGNAL bar's
ATR (never trailing, never recomputed): stop = entry -+ stop_atr_multiplier*ATR,
target = entry +- target_atr_multiplier*ATR. Exit checked target-then-stop
per bar, with a bar-count timeout as a safety net - a tactical, fast-
resolving setup, unlike trend-following's ride-until-reversed philosophy.
"""
from decimal import Decimal

import pandas as pd


def _dec(value):
    return Decimal(str(value))


def run(df, *, commission_rate, slippage_bp, stop_atr_multiplier, target_atr_multiplier, timeout_bars):
    trades = []
    i = 0
    n = len(df)
    while i < n - 1:
        row = df.iloc[i]
        if row['long_signal'] or row['short_signal']:
            side = 'long' if row['long_signal'] else 'short'
            entry_index = i + 1
            entry_row = df.iloc[entry_index]
            if pd.isna(entry_row['open']) or pd.isna(row['atr']):
                i += 1
                continue
            entry_price = _dec(entry_row['open'])
            signal_atr = _dec(row['atr'])
            if side == 'long':
                stop_price = entry_price - stop_atr_multiplier * signal_atr
                target_price = entry_price + target_atr_multiplier * signal_atr
            else:
                stop_price = entry_price + stop_atr_multiplier * signal_atr
                target_price = entry_price - target_atr_multiplier * signal_atr
            exit_index = None
            exit_price = None
            exit_reason = None
            for j in range(entry_index, min(entry_index + timeout_bars, n)):
                bar = df.iloc[j]
                if pd.isna(bar['high']) or pd.isna(bar['low']):
                    continue
                bar_high = _dec(bar['high'])
                bar_low = _dec(bar['low'])
                if side == 'long':
                    target_hit = bar_high >= target_price
                    stop_hit = bar_low <= stop_price
                else:
                    target_hit = bar_low <= target_price
                    stop_hit = bar_high >= stop_price
                if target_hit:
                    exit_index, exit_price, exit_reason = j, target_price, 'target'
                    break
                if stop_hit:
                    exit_index, exit_price, exit_reason = j, stop_price, 'stop'
                    break
            if exit_index is None:
                exit_index = min(entry_index + timeout_bars, n - 1)
                exit_close = df.iloc[exit_index]['close']
                if pd.isna(exit_close):
                    i = exit_index + 1
                    continue
                exit_price = _dec(exit_close)
                exit_reason = 'timeout'
            gross = ((exit_price - entry_price) / entry_price if side == 'long'
                      else (entry_price - exit_price) / entry_price)
            cost = commission_rate * 2 + slippage_bp / Decimal('10000')
            trades.append(dict(
                side=side, entry_index=entry_index, entry_price=entry_price,
                exit_index=exit_index, exit_price=exit_price, exit_reason=exit_reason,
                gross_pnl_pct=gross, net_pnl_pct=gross - cost,
            ))
            i = exit_index + 1
            continue
        i += 1
    return trades
