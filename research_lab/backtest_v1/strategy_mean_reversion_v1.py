"""RSI(14)+Bollinger(20,2) mean-reversion candidate flags on 15m bars.
Both the band touch and the RSI extreme must occur on the SAME closed bar.
NaN indicator rows (the first bb_period/rsi_period/atr_period bars) never
flag. Optional regime filter (require_ranging): suppresses candidates when
price is too many ATRs away from its own rolling mean - mean-reversion's
classic failure mode is firing INTO a strong trend rather than a genuine
exhaustion, so a trending market (price far from bb_middle relative to its
own recent volatility) is excluded rather than treated as a reversal.
"""
from .indicators import atr, bollinger_bands, rsi


def signals(df, *, rsi_period=14, bb_period=20, bb_std=2, rsi_oversold=30, rsi_overbought=70,
            require_both=True, atr_period=14, regime_threshold=2, require_ranging=False):
    out = df.copy()
    out['rsi'] = rsi(out['close'], rsi_period)
    out['bb_upper'], out['bb_middle'], out['bb_lower'] = bollinger_bands(out['close'], bb_period, bb_std)
    long_band = out['low'] <= out['bb_lower']
    long_rsi = out['rsi'] <= rsi_oversold
    short_band = out['high'] >= out['bb_upper']
    short_rsi = out['rsi'] >= rsi_overbought
    long_candidate = (long_band & long_rsi) if require_both else (long_band | long_rsi)
    short_candidate = (short_band & short_rsi) if require_both else (short_band | short_rsi)
    if require_ranging:
        out['atr'] = atr(out['high'], out['low'], out['close'], atr_period)
        is_ranging = (out['close'] - out['bb_middle']).abs() <= regime_threshold * out['atr']
        is_ranging = is_ranging.fillna(False)
        long_candidate = long_candidate & is_ranging
        short_candidate = short_candidate & is_ranging
    out['long_candidate'] = long_candidate.fillna(False)
    out['short_candidate'] = short_candidate.fillna(False)
    return out
