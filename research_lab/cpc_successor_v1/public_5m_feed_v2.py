"""One-symbol bounded Public REST bootstrap and closed WS receipt adapters."""
from __future__ import annotations

import hashlib
import json
from urllib.parse import quote

from .five_minute_source_v2 import FIVE_MINUTES, visible_public_bars
from .bar_volume_v3 import normalize_volume


def _identity(symbol):
    if not isinstance(symbol, str) or symbol != symbol.upper() or not symbol.isalnum() or not symbol.endswith('USDT'):
        raise ValueError('public_feed_symbol_invalid')


def public_stream_url(symbol):
    _identity(symbol)
    # Match the active shared-Public /market route, not the silent legacy /ws.
    return 'wss://fstream.binance.com/market/stream'


def _receipt(symbol, bar, received_at_ms, event_time_ms, ref, origin, flow_raw):
    volume=normalize_volume(bar.get('volume'))
    row = dict(bar, **volume, schema_version='CPCSuccessorClosed5mReceiptV2', symbol=symbol,
        timeframe='5m', market_environment='binance_usdm_public', closed=True,
        runtime_authority='NONE', execution_authority='NONE',
        received_at_ms=received_at_ms, event_time_ms=event_time_ms,
        source_ref=ref, receipt_origin=origin)
    from .aggressor_flow_observations_v2 import attach_flow
    return attach_flow(row,flow_raw)


def bootstrap_receipts(payload, *, symbol, requested_at_ms, received_at_ms):
    _identity(symbol)
    if (type(requested_at_ms) is not int or type(received_at_ms) is not int
            or requested_at_ms <= 0 or received_at_ms < requested_at_ms):
        raise ValueError('rest_clock_invalid')
    if not isinstance(payload, list) or not 1 <= len(payload) <= 25:
        raise ValueError('rest_bootstrap_resource_bound')
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    rows = []
    for raw in payload:
        if not isinstance(raw, list) or len(raw) < 7 or type(raw[0]) is not int or type(raw[6]) is not int:
            raise ValueError('rest_kline_row_invalid')
        # REST has no exchange event clock. This is a NOW observation of history,
        # explicitly not an invented receipt at the historical candle close.
        if raw[6] >= requested_at_ms:
            continue
        bar = dict(zip(('open_time','open','high','low','close'),raw[:5]), close_time=raw[6])
        bar['volume']=raw[5]
        rows.append(_receipt(symbol, bar, received_at_ms, received_at_ms,
            f'public-rest-klines:{symbol}:{requested_at_ms}:{received_at_ms}:{digest}:{raw[0]}',
            'REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT',
            dict(zip(('base_volume','quote_volume','taker_buy_base','taker_buy_quote','trade_count'),
                     (raw[i] if len(raw)>i else None for i in (5,7,9,10,8))))))
    if rows:
        visible_public_bars(rows, symbol=symbol, as_of_ms=received_at_ms,
            max_close_delay_ms=FIVE_MINUTES)
    return rows


def closed_ws_receipt(payload, *, symbol, received_at_ms):
    _identity(symbol)
    if isinstance(payload,dict) and 'data' in payload:
        if payload.get('stream') != symbol.lower()+'@kline_5m':
            raise ValueError('ws_combined_stream_identity_invalid')
        payload=payload['data']
    if not isinstance(payload, dict) or payload.get('e') != 'kline' or payload.get('s') != symbol:
        raise ValueError('ws_kline_identity_invalid')
    candle = payload.get('k')
    if not isinstance(candle, dict) or candle.get('s') != symbol or candle.get('i') != '5m':
        raise ValueError('ws_kline_interval_invalid')
    if candle.get('x') is not True:
        return None
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    bar = {k:candle.get(v) for k,v in {'open_time':'t','close_time':'T',
        'open':'o','high':'h','low':'l','close':'c','volume':'v'}.items()}
    row = _receipt(symbol, bar, received_at_ms, payload.get('E'),
        f'public-ws-kline:{symbol}:{received_at_ms}:{digest}', 'LIVE_WS_CLOSED_EVENT',
        dict(zip(('base_volume','quote_volume','taker_buy_base','taker_buy_quote','trade_count'),
                 (candle.get(k) for k in ('v','q','V','Q','n')))))
    visible_public_bars([row], symbol=symbol, as_of_ms=received_at_ms,
        max_close_delay_ms=FIVE_MINUTES)
    return row
