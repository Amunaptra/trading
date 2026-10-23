#!/usr/bin/env python3
"""Binance public-event runner for the Grid Lab V2 paper tracker."""
from __future__ import annotations

import asyncio
import copy
import json
import math
import os
import signal
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

try:
    from websockets.asyncio.client import connect
except ImportError:  # websockets < 14 compatibility
    from websockets import connect  # type: ignore

from grid_tracker_v2_core import (
    ENGINE_VERSION,
    advice_id,
    admit_candidates,
    compact_state,
    new_state,
    performance_snapshot,
    process_trade,
    process_book_ticker,
    process_mark_price,
    summarize_data_quality,
    sync_candidate_status,
    utc_iso,
)


LAB = Path("/srv/ai-server/trading/grid_lab")
CANDIDATES = LAB / "runtime" / "grid_candidates_v2.json"
CONFIG_PATH = LAB / "config" / "grid_tracker_v2.json"
STATE_PATH = LAB / "runtime" / "grid_tracking_v2.json"
PERFORMANCE_PATH = LAB / "runtime" / "grid_performance_v2.json"
EVENTS_PATH = LAB / "runtime" / "grid_order_events_v2.jsonl"

REST_BASE = "https://fapi.binance.com"
STREAM_BASE = "wss://fstream.binance.com/stream"

DEFAULT_CONFIG: dict[str, Any] = {
    "top_n": 5,
    "allowed_modes": ["neutral"],
    "require_symbol_rules": True,
    "candidate_max_age_seconds": 1200,
    "max_track_days": 7.0,
    "maker_fee_rate": 0.0002,
    "taker_fee_rate": 0.0005,
    "forced_exit_slippage_bps": 2.0,
    "trade_volume_participation_rate": 0.05,
    "valuation_event_interval_seconds": 15,
    "candidate_sync_seconds": 15,
    "mark_poll_seconds": 2,
    "snapshot_write_seconds": 2,
    "blocked_candidate_epochs_to_exit": 2,
    "hard_exit_reason_prefixes": [
        "candidate_absent", "trend_engine_active", "chronos_strong_direction",
        "atr_explosive", "funding_block", "insufficient_liquidity", "live_admission_",
    ],
    "closed_keep": 500,
    "event_fsync": True,
    "require_live_admission": True,
    "live_admission_spread_max_bps": 8.0,
    "live_admission_funding_abs_max": 0.001,
    "live_admission_forced_exit_slippage_max_bps": 5.0,
    "live_admission_depth_limit": 20,
}


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=True, indent=2), encoding="utf-8")
    temporary.replace(path)


def load_config() -> dict[str, Any]:
    config = dict(DEFAULT_CONFIG)
    config.update(read_json(CONFIG_PATH, {}))
    return config


class EventWriter:
    def __init__(self, path: Path, fsync: bool) -> None:
        self.path = path
        self.fsync = fsync
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, event: dict[str, Any]) -> None:
        line = json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n"
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()
            if self.fsync:
                os.fsync(handle.fileno())


def fetch_json(url: str, timeout: float = 15.0) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "grid-lab-v2/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


async def fetch_mark_rows() -> dict[str, dict[str, Any]]:
    rows = await asyncio.to_thread(fetch_json, f"{REST_BASE}/fapi/v1/premiumIndex")
    result: dict[str, dict[str, Any]] = {}
    for row in rows if isinstance(rows, list) else []:
        try:
            symbol = str(row["symbol"]).upper()
            result[symbol] = {
                "e": "markPriceUpdate",
                "E": int(row["time"]),
                "s": symbol,
                "p": str(row["markPrice"]),
                "r": str(row["lastFundingRate"]),
                "T": int(row["nextFundingTime"]),
                "source": "rest_premium_index",
            }
        except (KeyError, TypeError, ValueError):
            continue
    return result


async def fetch_symbol_rules() -> dict[str, dict[str, float]]:
    document = await asyncio.to_thread(fetch_json, f"{REST_BASE}/fapi/v1/exchangeInfo")
    result: dict[str, dict[str, float]] = {}
    for row in document.get("symbols") or []:
        if row.get("status") != "TRADING":
            continue
        filters = {flt.get("filterType"): flt for flt in row.get("filters") or []}
        price = filters.get("PRICE_FILTER") or {}
        lot = filters.get("LOT_SIZE") or {}
        notional = filters.get("MIN_NOTIONAL") or {}
        try:
            result[str(row["symbol"]).upper()] = {
                "tick_size": float(price.get("tickSize") or 0.0),
                "quantity_step": float(lot.get("stepSize") or 0.0),
                "min_quantity": float(lot.get("minQty") or 0.0),
                "min_notional": float(notional.get("notional") or 0.0),
            }
        except (TypeError, ValueError):
            continue
    return result


async def fetch_book_rows() -> dict[str, dict[str, float]]:
    rows = await asyncio.to_thread(fetch_json, f"{REST_BASE}/fapi/v1/ticker/bookTicker")
    result: dict[str, dict[str, float]] = {}
    for row in rows if isinstance(rows, list) else []:
        try:
            bid = float(row["bidPrice"])
            ask = float(row["askPrice"])
            if bid > 0 and ask >= bid:
                result[str(row["symbol"]).upper()] = {"bid": bid, "ask": ask}
        except (KeyError, TypeError, ValueError):
            continue
    return result


async def fetch_depth(symbol: str, limit: int) -> dict[str, Any]:
    query = urllib.parse.urlencode({"symbol": symbol, "limit": limit})
    return await asyncio.to_thread(fetch_json, f"{REST_BASE}/fapi/v1/depth?{query}")


def depth_slippage_bps(levels: list[Any], base_quantity: float, reference: float, side: str) -> float | None:
    remaining = base_quantity
    quote_value = 0.0
    filled = 0.0
    for raw in levels:
        try:
            price, available = float(raw[0]), float(raw[1])
        except (IndexError, TypeError, ValueError):
            continue
        take = min(remaining, available)
        quote_value += take * price
        filled += take
        remaining -= take
        if remaining <= 1e-12:
            break
    if remaining > 1e-12 or filled <= 0 or reference <= 0:
        return None
    vwap = quote_value / filled
    adverse = (vwap - reference) if side == "buy" else (reference - vwap)
    return max(0.0, adverse / reference * 10000.0)


def admission_event(candidate: dict[str, Any], generated_at: str, timestamp_ms: int) -> dict[str, Any]:
    admission = candidate.get("live_admission") or {}
    accepted = admission.get("status") == "accepted"
    return {
        "schema_version": "grid_order_event_v2",
        "engine_version": ENGINE_VERSION,
        "event_type": "candidate_admission_accepted" if accepted else "candidate_admission_rejected",
        "event_time": utc_iso(timestamp_ms),
        "event_time_ms": timestamp_ms,
        "record_id": advice_id(candidate, generated_at),
        "advice_id": advice_id(candidate, generated_at),
        "symbol": str(candidate.get("symbol") or "").upper(),
        "reason": admission.get("reason"),
        "live_admission": admission,
    }


def normalize_rest_trade(row: dict[str, Any], symbol: str) -> dict[str, Any]:
    return {
        "e": "trade",
        "E": int(row.get("time") or 0),
        "s": symbol.upper(),
        "t": int(row["id"]),
        "p": str(row["price"]),
        "q": str(row["qty"]),
        "T": int(row["time"]),
        "m": bool(row["isBuyerMaker"]),
    }


async def recover_gap(
    record: dict[str, Any], received_id: int, config: dict[str, Any], emit: EventWriter,
) -> bool:
    expected = int(record["last_trade_id"]) + 1
    query = urllib.parse.urlencode({"symbol": record["symbol"], "limit": 1000})
    try:
        rows = await asyncio.to_thread(fetch_json, f"{REST_BASE}/fapi/v1/trades?{query}")
    except Exception as exc:
        rows = []
        error = str(exc)
    else:
        error = None
    useful = [row for row in rows if expected <= int(row.get("id") or -1) < received_id]
    useful.sort(key=lambda row: int(row["id"]))
    for row in useful:
        if int(row["id"]) != expected:
            break
        process_trade(record, normalize_rest_trade(row, record["symbol"]), config, emit)
        expected += 1
    ok = expected >= received_id
    if ok:
        record["data_quality"] = "ok_gap_recovered"
        return True
    record["data_quality"] = "degraded_unrecovered_gap"
    record["gap_count"] = int(record.get("gap_count") or 0) + 1
    record["last_trade_id"] = received_id
    emit({
        "schema_version": "grid_order_event_v2",
        "engine_version": ENGINE_VERSION,
        "event_type": "gap_recovery_failed",
        "event_time": utc_iso(int(time.time() * 1000)),
        "event_time_ms": int(time.time() * 1000),
        "record_id": record["record_id"],
        "advice_id": record["advice_id"],
        "symbol": record["symbol"],
        "expected_id": expected,
        "received_id": received_id,
        "error": error,
        "policy": "skip_unknown_interval_no_fills",
    })
    return False


def active_by_symbol(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        record["symbol"]: record for record in state.get("active") or []
        if record.get("status") == "active"
    }


def stream_url(symbols: set[str]) -> str:
    streams: list[str] = []
    for symbol in sorted(symbols):
        lower = symbol.lower()
        streams.extend((f"{lower}@trade", f"{lower}@bookTicker"))
    return f"{STREAM_BASE}?streams={'/'.join(streams)}"


class Runner:
    def __init__(self) -> None:
        self.config = load_config()
        state = read_json(STATE_PATH, new_state())
        self.state = state if state.get("schema_version") == "grid_tracking_v2" else new_state()
        self.emit = EventWriter(EVENTS_PATH, bool(self.config["event_fsync"]))
        self.stop = asyncio.Event()
        self.last_candidate_sync = 0.0
        self.last_mark_poll = 0.0
        self.last_snapshot_write = 0.0
        self.symbol_rules_loaded_at = 0.0

    def request_stop(self) -> None:
        self.stop.set()

    async def ensure_symbol_rules(self) -> None:
        if self.config.get("symbol_rules") and time.monotonic() - self.symbol_rules_loaded_at < 21600:
            return
        self.config["symbol_rules"] = await fetch_symbol_rules()
        self.symbol_rules_loaded_at = time.monotonic()
        if not self.config["symbol_rules"]:
            raise RuntimeError("Binance exchangeInfo returned no trading symbol rules")

    async def build_live_admission_document(
        self, document: dict[str, Any], mark_rows: dict[str, dict[str, Any]], timestamp_ms: int,
    ) -> dict[str, Any]:
        if document.get("schema_version") != "grid_candidates_v2":
            raise RuntimeError(f"unexpected candidate schema: {document.get('schema_version')}")
        books = await fetch_book_rows()
        if not books:
            raise RuntimeError("Binance live bookTicker returned no rows")
        adapted = copy.deepcopy(document)
        admission_rows: list[dict[str, Any]] = []
        generated_at = str(document.get("generated_at") or "")
        for candidate in adapted.get("candidates") or []:
            if not candidate.get("grid_eligible"):
                continue
            symbol = str(candidate.get("symbol") or "").upper()
            advice = candidate.get("advice") if isinstance(candidate.get("advice"), dict) else {}
            mark_row = mark_rows.get(symbol) or {}
            book = books.get(symbol) or {}
            reasons: list[str] = []
            metrics: dict[str, Any] = {
                "source": "binance_futures_live",
                "checked_at": utc_iso(timestamp_ms),
            }
            try:
                mark = float(mark_row.get("p") or 0.0)
                funding = float(mark_row.get("r") or 0.0)
                bid = float(book.get("bid") or 0.0)
                ask = float(book.get("ask") or 0.0)
                midpoint = (bid + ask) / 2.0 if bid > 0 and ask >= bid else 0.0
                spread_bps = (ask - bid) / midpoint * 10000.0 if midpoint > 0 else float("inf")
                notional = float(advice.get("suggested_notional_usdt") or 0.0)
                band_low = float(advice.get("grid_lower") or 0.0)
                band_high = float(advice.get("grid_upper") or 0.0)
            except (TypeError, ValueError):
                mark = funding = bid = ask = midpoint = notional = band_low = band_high = 0.0
                spread_bps = float("inf")
            metrics.update({
                "mark_price": mark,
                "bid_price": bid,
                "ask_price": ask,
                "mid_price": midpoint,
                "spread_bps": round(spread_bps, 4) if math.isfinite(spread_bps) else None,
                "funding_rate": funding,
                "notional_usdt": notional,
            })
            if mark <= 0 or midpoint <= 0:
                reasons.append("live_price_unavailable")
            if not (band_low <= mark <= band_high):
                reasons.append("live_mark_outside_grid_band")
            if spread_bps > float(self.config["live_admission_spread_max_bps"]):
                reasons.append("live_spread_too_wide")
            if abs(funding) >= float(self.config["live_admission_funding_abs_max"]):
                reasons.append("live_funding_block")
            if notional <= 0:
                reasons.append("invalid_candidate_notional")
            if not reasons or all(reason not in {"live_price_unavailable", "invalid_candidate_notional"} for reason in reasons):
                try:
                    depth = await fetch_depth(symbol, int(self.config["live_admission_depth_limit"]))
                    base_quantity = notional / midpoint if midpoint > 0 else 0.0
                    sell_slippage = depth_slippage_bps(depth.get("bids") or [], base_quantity, midpoint, "sell")
                    buy_slippage = depth_slippage_bps(depth.get("asks") or [], base_quantity, midpoint, "buy")
                    metrics["forced_exit_sell_slippage_bps"] = round(sell_slippage, 4) if sell_slippage is not None else None
                    metrics["forced_exit_buy_slippage_bps"] = round(buy_slippage, 4) if buy_slippage is not None else None
                    if sell_slippage is None or buy_slippage is None:
                        reasons.append("live_depth_insufficient")
                    elif max(sell_slippage, buy_slippage) > float(self.config["live_admission_forced_exit_slippage_max_bps"]):
                        reasons.append("live_forced_exit_slippage_too_high")
                except Exception as exc:
                    raise RuntimeError(f"Binance live depth unavailable for {symbol}: {type(exc).__name__}: {exc}") from exc
            status = "accepted" if not reasons else "rejected"
            reason = "binance_live_admission_ok" if not reasons else reasons[0]
            candidate["live_admission"] = {"status": status, "reason": reason, "reasons": reasons, "metrics": metrics}
            if status != "accepted":
                candidate["grid_eligible"] = False
                candidate["status"] = "blocked_live_admission"
                candidate["reason"] = f"live_admission_{reason}"
            row = {"symbol": symbol, **candidate["live_admission"]}
            admission_rows.append(row)
            self.emit(admission_event(candidate, generated_at, timestamp_ms))
        accepted_count = sum(row["status"] == "accepted" for row in admission_rows)
        self.state["admission"] = {
            "status": "ok",
            "candidate_generated_at": generated_at,
            "checked_at": utc_iso(timestamp_ms),
            "source": "binance_futures_live",
            "accepted_count": accepted_count,
            "rejected_count": len(admission_rows) - accepted_count,
            "rows": admission_rows,
        }
        self.state["last_admission_generated_at"] = generated_at
        return adapted

    async def sync_candidates(self, force: bool = False) -> bool:
        now = time.monotonic()
        if not force and now - self.last_candidate_sync < float(self.config["candidate_sync_seconds"]):
            return False
        self.last_candidate_sync = now
        await self.ensure_symbol_rules()
        document = read_json(CANDIDATES, {})
        generated_at = str(document.get("generated_at") or "")
        timestamp_ms = int(time.time() * 1000)
        before = set(active_by_symbol(self.state))
        try:
            mark_rows = await fetch_mark_rows()
        except Exception as exc:
            self.state["data_quality"] = {
                "status": "degraded_bootstrap_marks", "gap_count": self.state.get("data_quality", {}).get("gap_count", 0),
                "last_error": str(exc),
            }
            if self.config.get("require_live_admission"):
                raise RuntimeError(f"Binance live mark admission source unavailable: {exc}") from exc
            mark_rows = {
                symbol: {"p": record.get("mark_price"), "E": timestamp_ms, "r": 0.0,
                         "T": timestamp_ms + 3600000}
                for symbol, record in active_by_symbol(self.state).items()
            }
        marks = {symbol: float(row["p"]) for symbol, row in mark_rows.items() if row.get("p")}
        admitted_document = document
        if generated_at and generated_at != self.state.get("last_admission_generated_at"):
            admitted_document = await self.build_live_admission_document(document, mark_rows, timestamp_ms)
        elif generated_at == self.state.get("last_admission_generated_at"):
            admission_by_symbol = {
                row.get("symbol"): row for row in (self.state.get("admission") or {}).get("rows") or []
            }
            admitted_document = copy.deepcopy(document)
            for candidate in admitted_document.get("candidates") or []:
                row = admission_by_symbol.get(candidate.get("symbol"))
                if row:
                    candidate["live_admission"] = {key: value for key, value in row.items() if key != "symbol"}
                    if row.get("status") != "accepted":
                        candidate["grid_eligible"] = False
                        candidate["status"] = "blocked_live_admission"
                        candidate["reason"] = f"live_admission_{row.get('reason')}"
        if generated_at and generated_at != self.state.get("last_candidate_generated_at"):
            sync_candidate_status(self.state, admitted_document, timestamp_ms, self.config, self.emit)
            self.state["last_candidate_generated_at"] = generated_at
        admit_candidates(self.state, admitted_document, marks, timestamp_ms, self.config, self.emit)
        compact_state(self.state, timestamp_ms, int(self.config["closed_keep"]))
        after = set(active_by_symbol(self.state))
        return before != after

    async def poll_marks(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self.last_mark_poll < float(self.config["mark_poll_seconds"]):
            return
        self.last_mark_poll = now
        rows = await fetch_mark_rows()
        records = active_by_symbol(self.state)
        for symbol, record in records.items():
            mark = rows.get(symbol)
            if mark:
                process_mark_price(record, mark, self.config, self.emit)

    def persist(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self.last_snapshot_write < float(self.config["snapshot_write_seconds"]):
            return
        self.last_snapshot_write = now
        timestamp_ms = int(time.time() * 1000)
        compact_state(self.state, timestamp_ms, int(self.config["closed_keep"]))
        self.state["data_quality"] = summarize_data_quality(self.state)
        write_json_atomic(STATE_PATH, self.state)
        write_json_atomic(PERFORMANCE_PATH, performance_snapshot(self.state, timestamp_ms))

    async def dispatch(self, data: Any) -> None:
        records = active_by_symbol(self.state)
        if not isinstance(data, dict):
            return
        symbol = str(data.get("s") or "").upper()
        record = records.get(symbol)
        if not record:
            return
        event_type = data.get("e")
        if event_type == "trade":
            received_id = int(data["t"])
            last_id = record.get("last_trade_id")
            if last_id is not None and received_id > int(last_id) + 1:
                recovered = await recover_gap(record, received_id, self.config, self.emit)
                if not recovered:
                    return
            process_trade(record, data, self.config, self.emit)
        elif event_type == "bookTicker":
            process_book_ticker(record, float(data["b"]), float(data["a"]), int(data.get("E") or time.time() * 1000))

    async def stream_once(self) -> None:
        changed = await self.sync_candidates(force=True)
        del changed
        symbols = set(active_by_symbol(self.state))
        if not symbols:
            self.state["data_quality"] = {"status": "no_active_candidates", "gap_count": 0, "last_error": None}
            self.persist(force=True)
            await asyncio.wait_for(self.stop.wait(), timeout=float(self.config["candidate_sync_seconds"]))
            return
        url = stream_url(symbols)
        async with connect(url, ping_interval=20, ping_timeout=20, close_timeout=10, max_queue=4096) as websocket:
            await self.poll_marks(force=True)
            self.state["data_quality"] = {"status": "ok_trade_ws_mark_rest",
                                          "transport_status": "ok_trade_ws_mark_rest",
                                          "gap_count": 0, "last_error": None,
                                          "trade_source": "binance_futures_trade_websocket",
                                          "mark_source": "binance_futures_premium_index_rest_2s",
                                          "book_source": "binance_futures_book_ticker_websocket",
                                          "stream_symbols": sorted(symbols), "connected_at": utc_iso(int(time.time() * 1000))}
            self.persist(force=True)
            while not self.stop.is_set():
                try:
                    raw = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                except asyncio.TimeoutError:
                    raw = None
                if raw is not None:
                    payload = json.loads(raw)
                    await self.dispatch(payload.get("data", payload))
                await self.poll_marks()
                compact_state(self.state, int(time.time() * 1000), int(self.config["closed_keep"]))
                changed = await self.sync_candidates()
                self.persist()
                if changed or set(active_by_symbol(self.state)) != symbols:
                    return

    async def run(self) -> None:
        print(f"[{ENGINE_VERSION}] starting event-driven paper tracker", flush=True)
        while not self.stop.is_set():
            try:
                await self.stream_once()
            except asyncio.TimeoutError:
                continue
            except Exception as exc:
                self.state["data_quality"] = {
                    "status": "degraded_reconnecting",
                    "gap_count": self.state.get("data_quality", {}).get("gap_count", 0),
                    "last_error": f"{type(exc).__name__}: {exc}",
                }
                self.persist(force=True)
                print(f"[{ENGINE_VERSION}] reconnect after error: {type(exc).__name__}: {exc}", flush=True)
                try:
                    await asyncio.wait_for(self.stop.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    pass
        self.persist(force=True)
        print(f"[{ENGINE_VERSION}] stopped", flush=True)


async def async_main() -> int:
    runner = Runner()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(signum, runner.request_stop)
        except NotImplementedError:
            pass
    await runner.run()
    return 0


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
