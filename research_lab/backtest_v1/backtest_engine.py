"""Bar-by-bar walk-forward simulator. A candidate flagged at bar i enters
at bar i+1's open (no lookahead). At most one position open at a time;
new candidates are ignored while one is open. Exit checked bar by bar
from the entry bar forward: target (price reaches bb_middle) first if hit
intrabar, else stop (signal bar's low/high with a buffer), else timeout
after a fixed number of bars from entry.
"""
from decimal import Decimal

import pandas as pd


def _dec(value):
    return Decimal(str(value))


def run(df, *, commission_rate, slippage_bp, stop_buffer_pct, timeout_bars):
    trades = []
    i = 0
    n = len(df)
    while i < n - 1:
        row = df.iloc[i]
        if row['long_candidate'] or row['short_candidate']:
            side = 'long' if row['long_candidate'] else 'short'
            entry_index = i + 1
            entry_row = df.iloc[entry_index]
            if pd.isna(entry_row['open']):
                # A data gap on the entry bar itself - cannot execute a real
                # fill here. Skip this signal (not a trade), move past the
                # signal bar only, never past the (possibly tradeable) entry bar.
                i += 1
                continue
            entry_price = _dec(entry_row['open'])
            signal_low = _dec(row['low'])
            signal_high = _dec(row['high'])
            stop_price = (signal_low * (1 - stop_buffer_pct) if side == 'long'
                          else signal_high * (1 + stop_buffer_pct))
            exit_index = None
            exit_price = None
            exit_reason = None
            for j in range(entry_index, min(entry_index + timeout_bars, n)):
                bar = df.iloc[j]
                if pd.isna(bar['bb_middle']) or pd.isna(bar['high']) or pd.isna(bar['low']):
                    # Data gap mid-window (delisting, thin new listing). Can't
                    # evaluate target/stop on this bar; keep looking forward.
                    continue
                bb_middle = _dec(bar['bb_middle'])
                bar_high = _dec(bar['high'])
                bar_low = _dec(bar['low'])
                if side == 'long':
                    target_hit = bar_high >= bb_middle
                    stop_hit = bar_low <= stop_price
                else:
                    target_hit = bar_low <= bb_middle
                    stop_hit = bar_high >= stop_price
                if target_hit:
                    exit_index, exit_price, exit_reason = j, bb_middle, 'target'
                    break
                if stop_hit:
                    exit_index, exit_price, exit_reason = j, stop_price, 'stop'
                    break
            if exit_index is None:
                exit_index = min(entry_index + timeout_bars, n - 1)
                exit_close = df.iloc[exit_index]['close']
                if pd.isna(exit_close):
                    # The whole window (including the timeout bar) was an
                    # unresolvable data gap - drop this trade rather than
                    # fabricate a close price. Rare in practice.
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
