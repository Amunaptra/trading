"""Pure public USD-M response contracts. No IO, clock, endpoint overrides or orders.

Receipt is actual caller capture time; REST history is never known retroactively.
Universe membership describes this response only, not historical membership.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from decimal import Decimal, InvalidOperation
from typing import Any

KLINES_ENDPOINT = 'https://fapi.binance.com/fapi/v1/klines'
FUNDING_ENDPOINT = 'https://fapi.binance.com/fapi/v1/fundingRate'
EXCHANGE_INFO_ENDPOINT = 'https://fapi.binance.com/fapi/v1/exchangeInfo'
ENVIRONMENT = 'binance_usdm_public'
HOUR_MS = 3_600_000


def _integer(value: Any, name: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f'invalid {name}')
    return value


def _symbol(value: Any) -> str:
    if not isinstance(value, str) or not value or value != value.strip().upper() or not value.isalnum():
        raise ValueError('invalid symbol')
    return value


def _number(value: Any) -> Decimal:
    if type(value) not in (str, int, float):
        raise ValueError('invalid number')
    try:
        number = Decimal(str(value))
        converted = float(number)
        if not number.is_finite() or not math.isfinite(converted) or (number != 0 and converted == 0):
            raise ValueError('nonfinite or unrepresentable number')
        return number
    except (InvalidOperation, OverflowError) as exc:
        raise ValueError('invalid number') from exc


def _header(raw: Any, *, endpoint: str, requested_at_ms: int,
            received_at_ms: int, symbol: str | None = None) -> dict:
    _integer(requested_at_ms, 'requested_at_ms')
    _integer(received_at_ms, 'received_at_ms')
    if received_at_ms < requested_at_ms:
        raise ValueError('receipt precedes request')
    try:
        content = json.dumps({'source': endpoint, 'symbol': symbol, 'payload': raw},
                             sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError('invalid JSON payload') from exc
    return {'market_environment': ENVIRONMENT, 'endpoint': endpoint, 'source': endpoint,
            'requested_at_ms': requested_at_ms, 'received_at_ms': received_at_ms,
            'source_ref': hashlib.sha256(content.encode()).hexdigest(),
            'raw_payload': copy.deepcopy(raw)}


def normalize_kline(row: Any, *, symbol: str, requested_at_ms: int,
                    received_at_ms: int) -> dict:
    """Accept exactly one complete 1h REST kline; inclusive close is unchanged."""
    symbol = _symbol(symbol)
    if not isinstance(row, list) or len(row) != 12:
        raise ValueError('expected twelve-field REST kline')
    result = _header(row, endpoint=KLINES_ENDPOINT, symbol=symbol,
                     requested_at_ms=requested_at_ms, received_at_ms=received_at_ms)
    opening, closing = _integer(row[0], 'open_time'), _integer(row[6], 'close_time')
    if opening % HOUR_MS or closing != opening + HOUR_MS - 1 or closing >= requested_at_ms:
        raise ValueError('not a completed exact UTC 1h bar')
    names = ('open', 'high', 'low', 'close', 'volume', 'quote_volume',
             'taker_buy_base', 'taker_buy_quote')
    numbers = dict(zip(names, (_number(row[i]) for i in (1, 2, 3, 4, 5, 7, 9, 10))))
    if any(numbers[name] <= 0 for name in names[:4]):
        raise ValueError('nonpositive OHLC')
    if not numbers['low'] <= min(numbers['open'], numbers['close']) <= max(numbers['open'], numbers['close']) <= numbers['high']:
        raise ValueError('incoherent OHLC')
    if any(numbers[name] < 0 for name in names[4:]):
        raise ValueError('negative volume')
    if numbers['taker_buy_base'] > numbers['volume'] or numbers['taker_buy_quote'] > numbers['quote_volume']:
        raise ValueError('taker volume exceeds total')
    result.update(schema_version='BinanceUsdmClosedKline1hV1', symbol=symbol,
                  timeframe='1h', open_time=opening, close_time=closing, closed=True,
                  trade_count=_integer(row[8], 'trade_count'))
    result.update({name: str(number) for name, number in numbers.items()})
    return result


def normalize_funding(row: Any, *, symbol: str, requested_at_ms: int,
                      received_at_ms: int) -> dict:
    """Only actual regular settlements; missing rateType supports legacy API rows."""
    symbol = _symbol(symbol)
    if not isinstance(row, dict) or row.get('symbol') != symbol:
        raise ValueError('funding symbol mismatch')
    result = _header(row, endpoint=FUNDING_ENDPOINT, symbol=symbol,
                     requested_at_ms=requested_at_ms, received_at_ms=received_at_ms)
    timestamp = _integer(row.get('fundingTime'), 'fundingTime')
    if timestamp > requested_at_ms or ('rateType' in row and row['rateType'] != 'Regular'):
        raise ValueError('not an actual regular settlement')
    result.update(schema_version='CPCFundingObservationV1', symbol=symbol,
                  timestamp=timestamp, funding_rate=str(_number(row.get('fundingRate'))))
    return result


def normalize_exchange_info(payload: Any, *, requested_at_ms: int,
                            received_at_ms: int) -> dict:
    """All eligible public crypto perpetuals; never volume truncation or last-wins."""
    if not isinstance(payload, dict) or not isinstance(payload.get('symbols'), list):
        raise ValueError('missing exchange-info symbols')
    result = _header(payload, endpoint=EXCHANGE_INFO_ENDPOINT,
                     requested_at_ms=requested_at_ms, received_at_ms=received_at_ms)
    records: dict[str, dict] = {}
    for row in payload['symbols']:
        if not isinstance(row, dict):
            raise ValueError('invalid exchange-info symbol row')
        # exchangeInfo also includes dated futures (e.g. BTCUSDT_260925).
        # Preserve duplicate/conflict checks, but apply our perpetual storage
        # identity contract only after instrument eligibility is determined.
        symbol = row.get('symbol')
        if not isinstance(symbol, str) or not symbol or symbol != symbol.strip().upper():
            raise ValueError('invalid exchange-info symbol identity')
        if symbol in records and records[symbol] != row:
            raise ValueError(f'conflicting symbol: {symbol}')
        records[symbol] = row
    symbols = sorted(_symbol(symbol) for symbol, row in records.items()
                     if row.get('status') == 'TRADING' and row.get('contractType') == 'PERPETUAL'
                     and row.get('quoteAsset') == 'USDT' and row.get('marginAsset') == 'USDT'
                     and row.get('underlyingType', 'COIN') == 'COIN')
    result.update(schema_version='SharedPublicUniverseV1', symbols=symbols)
    return result
