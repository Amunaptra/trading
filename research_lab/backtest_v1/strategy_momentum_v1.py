"""EMA(20) cross + volume confirmation candidate flags on 15m bars. Both
the EMA cross and above-average volume must occur on the SAME closed bar -
a cross on quiet volume, or a volume spike with no cross, never flags.
Also computes ATR for the fixed-R exit (used by backtest_engine_momentum_v1).
"""
from .indicators import atr as atr_indicator, ema


def signals(df, *, ema_period=20, volume_period=20, volume_multiplier=1.5, atr_period=14):
    out = df.copy()
    out['ema'] = ema(out['close'], ema_period)
    out['atr'] = atr_indicator(out['high'], out['low'], out['close'], atr_period)
    close_prev = out['close'].shift(1)
    ema_prev = out['ema'].shift(1)
    cross_up = (out['close'] > out['ema']) & (close_prev <= ema_prev)
    cross_down = (out['close'] < out['ema']) & (close_prev >= ema_prev)
    avg_volume = out['volume'].rolling(volume_period).mean()
    volume_confirmed = out['volume'] > volume_multiplier * avg_volume
    out['long_signal'] = (cross_up & volume_confirmed).fillna(False)
    out['short_signal'] = (cross_down & volume_confirmed).fillna(False)
    return out
