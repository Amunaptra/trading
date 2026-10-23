"""SMA(fast/slow) crossover candidate flags on 1h bars. Only the crossing
bar itself flags long_cross/short_cross - a bar where fast is already
above/below slow from an earlier cross does not re-flag."""
from .indicators import atr as atr_indicator


def signals(df, *, fast_period=10, slow_period=50, atr_period=14):
    out = df.copy()
    out['fast_sma'] = out['close'].rolling(fast_period).mean()
    out['slow_sma'] = out['close'].rolling(slow_period).mean()
    out['atr'] = atr_indicator(out['high'], out['low'], out['close'], atr_period)
    fast_prev = out['fast_sma'].shift(1)
    slow_prev = out['slow_sma'].shift(1)
    out['long_cross'] = (out['fast_sma'] > out['slow_sma']) & (fast_prev <= slow_prev)
    out['short_cross'] = (out['fast_sma'] < out['slow_sma']) & (fast_prev >= slow_prev)
    out['long_cross'] = out['long_cross'].fillna(False)
    out['short_cross'] = out['short_cross'].fillna(False)
    return out
