"""RSI, Bollinger Bands, and ATR. Pure functions over pandas Series;
no lookahead - every value at index i depends only on indices <= i."""
import pandas as pd


def rsi(close, period):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def bollinger_bands(close, period, std):
    middle = close.rolling(period).mean()
    deviation = close.rolling(period).std()
    upper = middle + std * deviation
    lower = middle - std * deviation
    return upper, middle, lower


def ema(close, period):
    return close.ewm(span=period, adjust=False).mean()


def atr(high, low, close, period):
    prev_close = close.shift(1)
    true_range = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return true_range.rolling(period).mean()
