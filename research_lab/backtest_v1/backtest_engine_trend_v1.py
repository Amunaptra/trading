"""Bar-by-bar trend-following simulator. Entry at the bar AFTER a crossover
signal's open (no lookahead), same as the mean-reversion engine. Exit is
whichever comes first, scanned bar by bar from entry forward: a static
ATR-based stop (set at entry from the SIGNAL bar's ATR, never trailing),
or the opposite crossover - which itself executes at the NEXT bar's open
after being detected, same one-bar-latency convention as entry. No fixed
target, no bar-count timeout: trend-following deliberately rides a
position until stopped out or reversed. A position never resolved by the
end of the available data is dropped, never fabricated.
"""
from decimal import Decimal

import pandas as pd


def _dec(value):
    return Decimal(str(value))


def run(df, *, commission_rate, slippage_bp, atr_stop_multiplier, entry_side='both'):
    trades = []
    i = 0
    n = len(df)
    while i < n - 1:
        row = df.iloc[i]
        if row['long_cross'] or row['short_cross']:
            side = 'long' if row['long_cross'] else 'short'
            if entry_side != 'both' and side != entry_side:
                i += 1
                continue
            entry_index = i + 1
            entry_row = df.iloc[entry_index]
            if pd.isna(entry_row['open']) or pd.isna(row['atr']):
                i += 1
                continue
            entry_price = _dec(entry_row['open'])
            signal_atr = _dec(row['atr'])
            stop_price = (entry_price - atr_stop_multiplier * signal_atr if side == 'long'
                          else entry_price + atr_stop_multiplier * signal_atr)
            exit_index = None
            exit_price = None
            exit_reason = None
            for j in range(entry_index, n):
                bar = df.iloc[j]
                if pd.isna(bar['high']) or pd.isna(bar['low']):
                    continue
                bar_high = _dec(bar['high'])
                bar_low = _dec(bar['low'])
                stop_hit = (bar_low <= stop_price) if side == 'long' else (bar_high >= stop_price)
                if stop_hit:
                    exit_index, exit_price, exit_reason = j, stop_price, 'stop'
                    break
                reverse = bool(bar['short_cross']) if side == 'long' else bool(bar['long_cross'])
                if reverse:
                    if j + 1 >= n or pd.isna(df.iloc[j + 1]['open']):
                        continue
                    exit_index = j + 1
                    exit_price = _dec(df.iloc[j + 1]['open'])
                    exit_reason = 'reverse_cross'
                    break
            if exit_index is None:
                # Ran out of data before either condition resolved - drop,
                # never fabricate an outcome for a still-open position.
                i = n
                continue
            gross = ((exit_price - entry_price) / entry_price if side == 'long'
                      else (entry_price - exit_price) / entry_price)
            cost = commission_rate * 2 + slippage_bp / Decimal('10000')
            trades.append(dict(
                side=side, entry_index=entry_index, entry_price=entry_price,
                exit_index=exit_index, exit_price=exit_price, exit_reason=exit_reason,
                gross_pnl_pct=gross, net_pnl_pct=gross - cost, bars_held=exit_index - entry_index,
            ))
            i = exit_index + 1
            continue
        i += 1
    return trades
