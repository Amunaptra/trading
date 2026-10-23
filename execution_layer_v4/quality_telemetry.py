#!/usr/bin/env python3
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def epoch_ms() -> int:
    return int(time.time() * 1000)


def parse_time_ms(value: Any) -> int | None:
    if not value:
        return None
    try:
        text = str(value).replace('Z', '+00:00')
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.astimezone(timezone.utc).timestamp() * 1000)
    except Exception:
        return None


def fnum(value: Any) -> float | None:
    try:
        if value is None or value == '':
            return None
        return float(value)
    except Exception:
        return None


def dec(value: Any, default: str = '0') -> Decimal:
    try:
        if value is None or value == '':
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def runtime_dir(settings: dict[str, Any], root: Path) -> Path:
    return Path(settings.get('runtime_dir') or root / 'runtime')


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')


def read_jsonl_tail(path: Path, limit: int = 2000) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open('rb') as handle:
            handle.seek(0, 2)
            pos = handle.tell()
            data = b''
            while pos > 0 and data.count(b'\n') <= limit:
                size = min(65536, pos)
                pos -= size
                handle.seek(pos)
                data = handle.read(size) + data
        for line in data.decode('utf-8', errors='replace').splitlines()[-limit:]:
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    except Exception:
        return []
    return rows


def write_summary(path: Path, rows: list[dict[str, Any]], latest: dict[str, Any]) -> None:
    events = Counter(str(r.get('event') or 'unknown') for r in rows)
    by_symbol = Counter(str(r.get('symbol') or '-') for r in rows)
    payload = {
        'updated_at': utc_now(),
        'version': 'execution_quality_summary_v1',
        'mode': 'telemetry_only',
        'writes_to_live_system': False,
        'tail_rows': len(rows),
        'events': dict(events),
        'top_symbols': dict(by_symbol.most_common(20)),
        'latest_event': latest,
    }
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def record_quality_event(settings: dict[str, Any], root: Path, event: str, payload: dict[str, Any]) -> dict[str, Any]:
    runtime = runtime_dir(settings, root)
    row = {
        'event_at': utc_now(),
        'event_ms': epoch_ms(),
        'event': event,
        'version': 'execution_quality_event_v1',
        'mode': 'telemetry_only',
        'writes_to_live_system': False,
        **payload,
    }
    path = runtime / 'execution_quality_events.jsonl'
    append_jsonl(path, row)
    try:
        rows = read_jsonl_tail(path, 2000)
        write_summary(runtime / 'latest_execution_quality_summary.json', rows, row)
    except Exception:
        pass
    return row


def slippage_pct(plan_entry: Any, actual: Any, side: Any) -> float | None:
    plan = dec(plan_entry)
    got = dec(actual)
    if plan <= 0 or got <= 0:
        return None
    if str(side).lower() == 'short':
        return float(((plan - got) / plan) * Decimal('100'))
    return float(((got - plan) / plan) * Decimal('100'))


def elapsed_ms(start: Any, end: Any | None = None) -> int | None:
    start_ms = parse_time_ms(start)
    end_ms = parse_time_ms(end) if end is not None else epoch_ms()
    if start_ms is None or end_ms is None:
        return None
    return int(end_ms - start_ms)


def _depth_impact(levels: list[list[str]], notional: Decimal) -> dict[str, Any]:
    remaining = notional
    qty_total = Decimal('0')
    cost_total = Decimal('0')
    levels_used = 0
    for price_raw, qty_raw, *_ in levels:
        price = dec(price_raw)
        qty = dec(qty_raw)
        if price <= 0 or qty <= 0:
            continue
        level_notional = price * qty
        take_notional = min(remaining, level_notional)
        take_qty = take_notional / price
        qty_total += take_qty
        cost_total += take_notional
        remaining -= take_notional
        levels_used += 1
        if remaining <= 0:
            break
    avg = cost_total / qty_total if qty_total > 0 else Decimal('0')
    return {
        'avg_price': float(avg) if avg > 0 else None,
        'filled_notional': float(cost_total),
        'remaining_notional': float(max(remaining, Decimal('0'))),
        'levels_used': levels_used,
    }


def _collector_quote_fallback(
    settings: dict[str, Any],
    symbol: str,
    notional: Decimal,
    started: float,
    error: Exception,
    source: str = 'collector_quote_fallback',
) -> dict[str, Any]:
    path = Path(
        ((settings.get('collector') or {}).get('quote_snapshot_path'))
        or '/srv/ai-server/trading/ws_collector/runtime/quote_cache_snapshot.json'
    )
    try:
        payload = json.loads(path.read_text(encoding='utf-8-sig'))
        quotes = payload.get('quotes') if isinstance(payload, dict) else {}
        quote = quotes.get(symbol) if isinstance(quotes, dict) else None
        if not isinstance(quote, dict):
            return {
                'ok': False,
                'symbol': symbol,
                'latency_ms': round((time.time() - started) * 1000, 2),
                'error': str(error),
                'fallback_error': 'collector_quote_missing',
            }
        best_bid = dec(quote.get('best_bid'))
        best_ask = dec(quote.get('best_ask'))
        mid = (best_bid + best_ask) / Decimal('2') if best_bid > 0 and best_ask > 0 else Decimal('0')
        spread_pct = float(((best_ask - best_bid) / mid) * Decimal('100')) if mid > 0 else None
        return {
            'ok': True,
            'source': source,
            'primary_error': str(error),
            'symbol': symbol,
            'limit': 0,
            'notional_usdt': float(notional),
            'best_bid': float(best_bid) if best_bid > 0 else None,
            'best_ask': float(best_ask) if best_ask > 0 else None,
            'mid': float(mid) if mid > 0 else None,
            'spread_pct': spread_pct,
            'buy_impact_pct': None,
            'sell_impact_pct': None,
            'buy_levels_used': 0,
            'sell_levels_used': 0,
            'buy_remaining_notional': None,
            'sell_remaining_notional': None,
            'quote_cached_at': quote.get('cached_at'),
            'quote_latency_ms': quote.get('latency_ms'),
            'latency_ms': round((time.time() - started) * 1000, 2),
        }
    except Exception as fallback_exc:
        return {
            'ok': False,
            'symbol': symbol,
            'latency_ms': round((time.time() - started) * 1000, 2),
            'error': str(error),
            'fallback_error': str(fallback_exc),
        }


def orderbook_snapshot(settings: dict[str, Any], symbol: str, notional_usdt: Any = None, limit: int = 10) -> dict[str, Any]:
    symbol = str(symbol or '').upper()
    notional = dec(notional_usdt, str((settings.get('risk') or {}).get('default_notional_usdt', 100)))
    started = time.time()
    cfg = settings.get('pre_submit_market_quality_guard') if isinstance(settings.get('pre_submit_market_quality_guard'), dict) else {}
    demo_mode = (
        str(settings.get('environment') or '').lower().startswith('binance_futures_demo')
        or 'demo-fapi' in str(settings.get('base_url') or '').lower()
    )
    if demo_mode and cfg.get('collector_quote_only_in_demo', True):
        return _collector_quote_fallback(
            settings,
            symbol,
            notional,
            started,
            RuntimeError('collector_quote_only_in_demo'),
            source='collector_quote_cache',
        )
    base = str(settings.get('public_base_url') or 'https://fapi.binance.com').rstrip('/')
    params = urllib.parse.urlencode({'symbol': symbol, 'limit': limit})
    url = f'{base}/fapi/v1/depth?{params}'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'execution-layer-v4-quality/1.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode('utf-8'))
            http_status = resp.status
        bids = body.get('bids') or []
        asks = body.get('asks') or []
        best_bid = dec(bids[0][0]) if bids else Decimal('0')
        best_ask = dec(asks[0][0]) if asks else Decimal('0')
        mid = (best_bid + best_ask) / Decimal('2') if best_bid > 0 and best_ask > 0 else Decimal('0')
        spread_pct = float(((best_ask - best_bid) / mid) * Decimal('100')) if mid > 0 else None
        buy = _depth_impact(asks, notional)
        sell = _depth_impact(bids, notional)
        buy_impact_pct = float(((dec(buy.get('avg_price')) - best_ask) / best_ask) * Decimal('100')) if best_ask > 0 and buy.get('avg_price') else None
        sell_impact_pct = float(((best_bid - dec(sell.get('avg_price'))) / best_bid) * Decimal('100')) if best_bid > 0 and sell.get('avg_price') else None
        return {
            'ok': True,
            'http_status': http_status,
            'latency_ms': round((time.time() - started) * 1000, 2),
            'symbol': symbol,
            'limit': limit,
            'notional_usdt': float(notional),
            'best_bid': float(best_bid) if best_bid > 0 else None,
            'best_ask': float(best_ask) if best_ask > 0 else None,
            'mid': float(mid) if mid > 0 else None,
            'spread_pct': spread_pct,
            'buy_impact_pct': buy_impact_pct,
            'sell_impact_pct': sell_impact_pct,
            'buy_levels_used': buy.get('levels_used'),
            'sell_levels_used': sell.get('levels_used'),
            'buy_remaining_notional': buy.get('remaining_notional'),
            'sell_remaining_notional': sell.get('remaining_notional'),
        }
    except Exception as exc:
        return _collector_quote_fallback(settings, symbol, notional, started, exc)
