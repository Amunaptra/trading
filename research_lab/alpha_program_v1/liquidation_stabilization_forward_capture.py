"""Append-only Binance liquidation and open-interest forward evidence.

This sidecar is research-only. It does not emit signals, plans, orders, or V4
state. Binance's all-market force-order stream is a sampled snapshot feed and
must never be represented as a complete liquidation tape.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import signal
import time
import urllib.parse
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = "LiquidationStabilizationForwardCaptureV1"
RUNTIME_AUTHORITY = "NONE"
FORCE_ORDER_WS = "wss://fstream.binance.com/market/ws/!forceOrder@arr"
OI_HISTORY_URL = "https://fapi.binance.com/futures/data/openInterestHist"
DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT")
OI_PERIOD = "5m"
OI_POLL_SECONDS = 30
# Per-process pacing, not a host-wide/IP limiter. Leave 10% of the documented
# 1000 requests / 300s budget unused; all requests, including retries, are paced.
OI_RATE_LIMIT_WINDOW_SECONDS = 300.0
OI_RATE_LIMIT_REQUESTS = 1000
OI_REQUEST_BUDGET = 900
OI_REQUEST_PACE_SECONDS = OI_RATE_LIMIT_WINDOW_SECONDS / OI_REQUEST_BUDGET
STATUS_INTERVAL_SECONDS = 2
MAX_BACKOFF_SECONDS = 30
WEBSOCKET_STALE_SECONDS = 120
OI_STALE_SECONDS = 660
CONNECTION_COVERAGE_INTERVAL_SECONDS = 60
DEFAULT_LIQUIDATION_ROOT = Path("data_lake/market_events/binance_usdm/force_order")
DEFAULT_COVERAGE_ROOT = Path("data_lake/market_events/binance_usdm/force_order_coverage")
DEFAULT_OI_ROOT = Path("data_lake/market_state/binance_usdm/open_interest_5m")


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def load_shared_oi_symbols(path: Path, at_ms: int) -> list[str]:
    """Reject unusable membership explicitly; never expand scope by fallback."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    symbols = payload.get("symbols")
    received = payload.get("received_at_ms")
    if (payload.get("schema_version") != "SharedPublicUniverseV1"
            or payload.get("market_environment") != "binance_usdm_public"
            or not isinstance(payload.get("source_ref"), str) or not payload["source_ref"]
            or type(received) is not int or not 0 <= at_ms - received <= 86_400_000):
        raise ValueError("invalid or stale shared public OI universe provenance")
    if (not isinstance(symbols, list) or not 1 <= len(symbols) <= 2000
            or any(not isinstance(s, str) or not s or len(s) > 64
                   or not s.isalnum() or s != s.upper() for s in symbols)
            or symbols != sorted(set(symbols))):
        raise ValueError("invalid shared public OI symbols")
    return symbols


def configured_oi_symbols_file(explicit: Path | None, config: Path) -> Path | None:
    """Explicit CLI wins; absent optional config preserves BTC/ETH behavior."""
    if explicit is not None:
        return explicit
    if not config.exists():
        return None
    payload = json.loads(config.read_text(encoding="utf-8"))
    if (not isinstance(payload, dict)
            or payload.get("schema_version") != "SharedOICaptureConfigV1"
            or type(payload.get("enabled")) is not bool):
        raise ValueError("invalid shared OI configuration")
    if not payload["enabled"]:
        return None
    if payload.get("symbols_file") != "research_lab/runtime/shared_public_universe.json":
        raise ValueError("unapproved shared OI membership path")
    return Path(payload["symbols_file"])


class OIRateLimitError(RuntimeError):
    def __init__(self, status: int, retry_after: str | None):
        super().__init__(f"OI HTTP {status}; Retry-After={retry_after}")
        try:
            seconds = float(retry_after or "60")
        except ValueError:
            try:
                seconds = parsedate_to_datetime(str(retry_after)).timestamp() - time.time()
            except (TypeError, ValueError, OverflowError):
                seconds = 60
        self.retry_seconds = max(1.0, seconds) if seconds < float("inf") else 60.0


def utc_iso(value_ms: int) -> str:
    return datetime.fromtimestamp(value_ms / 1000, tz=UTC).isoformat()


def canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def positive_decimal(value: Any, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise ValueError(f"invalid decimal {field}") from exc
    if not result.is_finite() or result <= 0:
        raise ValueError(f"non-positive decimal {field}")
    return result


def atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o640)
    try:
        written = os.write(descriptor, payload)
        if written != len(payload):
            raise OSError(f"short write: {written} != {len(payload)}")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    os.replace(temporary, path)


def _last_nonempty_line(path: Path, block_size: int = 8192) -> bytes | None:
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        position = handle.tell()
        buffer = b""
        while position > 0:
            size = min(block_size, position)
            position -= size
            handle.seek(position)
            buffer = handle.read(size) + buffer
            lines = [line for line in buffer.splitlines() if line.strip()]
            if len(lines) >= 2 or (position == 0 and lines):
                return lines[-1]
    return None


class DailyHashChainWriter:
    def __init__(self, root: Path, filename: str):
        self.root = root
        self.filename = filename
        self.previous_record_sha256 = self._latest_hash()

    def _latest_hash(self) -> str | None:
        for path in reversed(sorted(self.root.glob(f"date=*/{self.filename}"))):
            line = _last_nonempty_line(path)
            if line:
                return str(json.loads(line)["record_sha256"])
        return None

    def append(self, payload: dict[str, Any], partition_time_ms: int) -> tuple[Path, str]:
        chained = {**payload, "previous_record_sha256": self.previous_record_sha256}
        record_sha256 = hashlib.sha256(canonical_bytes(chained)).hexdigest()
        record = {**chained, "record_sha256": record_sha256}
        date = datetime.fromtimestamp(partition_time_ms / 1000, tz=UTC).date().isoformat()
        path = self.root / f"date={date}" / self.filename
        path.parent.mkdir(parents=True, exist_ok=True)
        line = canonical_bytes(record) + b"\n"
        descriptor = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o640)
        try:
            written = os.write(descriptor, line)
            if written != len(line):
                raise OSError(f"short JSONL write: {written} != {len(line)}")
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        self.previous_record_sha256 = record_sha256
        return path, record_sha256


class ConnectionCoverageTracker:
    """Persist only intervals for which the all-market socket stayed open."""

    def __init__(self, root: Path, symbols: Iterable[str]):
        self.writer = DailyHashChainWriter(root, "coverage.jsonl")
        self.symbols = tuple(sorted(symbols))
        self.active = False
        self.interval_start_ms: int | None = None
        self.connection_sequence = 0
        self.records = 0
        self.last_interval_end_ms: int | None = None

    def connected(self, timestamp_ms: int) -> None:
        if self.active:
            return
        self.active = True
        self.interval_start_ms = int(timestamp_ms)
        self.connection_sequence += 1

    def checkpoint(self, timestamp_ms: int) -> dict[str, Any] | None:
        end = int(timestamp_ms)
        start = self.interval_start_ms
        if not self.active or start is None or end <= start:
            return None
        record = {
            "schema_version": "BinanceUsdmForceOrderConnectionCoverageV1",
            "runtime_authority": RUNTIME_AUTHORITY,
            "source": "binance_usdm_force_order_snapshot",
            "source_completeness": "LATEST_PER_SYMBOL_PER_1000MS_ONLY",
            "connection_sequence": self.connection_sequence,
            "interval_start_ms": start,
            "interval_end_ms": end,
            "duration_ms": end - start,
            "connected": True,
            "covered_symbols": self.symbols,
        }
        self.writer.append(record, end)
        self.interval_start_ms = end
        self.last_interval_end_ms = end
        self.records += 1
        return record

    def disconnected(self, timestamp_ms: int) -> dict[str, Any] | None:
        record = self.checkpoint(timestamp_ms)
        self.active = False
        self.interval_start_ms = None
        return record


def normalize_force_order(
    message: dict[str, Any],
    *,
    received_at_ms: int,
    receive_sequence: int,
    allowed_symbols: Iterable[str] | None = None,
) -> dict[str, Any]:
    data = message.get("data") if isinstance(message.get("data"), dict) else message
    if data.get("e") != "forceOrder":
        raise ValueError("unexpected event type")
    order = data.get("o")
    if not isinstance(order, dict):
        raise ValueError("missing order payload")
    symbol = str(order.get("s") or "").upper()
    if not symbol:
        raise ValueError("missing symbol")
    allowed = None if allowed_symbols is None else {str(item).upper() for item in allowed_symbols}
    symbol_type_raw = data.get("st")
    if symbol_type_raw is None:
        if allowed is None or symbol not in allowed:
            raise ValueError("missing USD-M discriminator outside configured allowlist")
        symbol_type_evidence = "FSTREAM_ENDPOINT_AND_CONFIGURED_SYMBOL_ALLOWLIST"
    else:
        try:
            symbol_type = int(symbol_type_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid symbol type") from exc
        if symbol_type != 1:
            raise ValueError("not USD-M force order")
        symbol_type_evidence = "EVENT_ST_1"
    pair_symbol_raw = data.get("ps")
    pair_symbol = str(pair_symbol_raw or symbol).upper()
    if pair_symbol != symbol:
        raise ValueError("symbol/pair mismatch")
    side = str(order.get("S") or "").upper()
    if side not in {"BUY", "SELL"}:
        raise ValueError("invalid side")
    if str(order.get("X") or "").upper() != "FILLED":
        raise ValueError("force order is not filled")
    average_price = positive_decimal(order.get("ap"), "average_price")
    filled_quantity = positive_decimal(order.get("z"), "filled_quantity")
    event_time_ms = int(data.get("E") or 0)
    trade_time_ms = int(order.get("T") or 0)
    if event_time_ms <= 0 or trade_time_ms <= 0:
        raise ValueError("missing exchange timestamp")
    event_identity = {
        "source": "binance_usdm_force_order_snapshot",
        "symbol": symbol,
        "side": side,
        "trade_time_ms": trade_time_ms,
        "average_price": str(average_price),
        "filled_quantity": str(filled_quantity),
    }
    return {
        "schema_version": "BinanceUsdmForceOrderSnapshotV1",
        "runtime_authority": RUNTIME_AUTHORITY,
        "source": "binance_usdm_force_order_snapshot",
        "source_completeness": "LATEST_PER_SYMBOL_PER_1000MS_ONLY",
        "symbol_type": "USD_M",
        "symbol_type_evidence": symbol_type_evidence,
        "symbol_type_field_present": symbol_type_raw is not None,
        "pair_symbol_field_present": pair_symbol_raw is not None,
        "pair_symbol": pair_symbol,
        "symbol": symbol,
        "position_liquidated": "LONG" if side == "SELL" else "SHORT",
        "order_side": side,
        "order_type": str(order.get("o") or ""),
        "time_in_force": str(order.get("f") or ""),
        "order_status": "FILLED",
        "average_price": str(average_price),
        "filled_quantity": str(filled_quantity),
        "notional": str(average_price * filled_quantity),
        "exchange_event_time_ms": event_time_ms,
        "exchange_trade_time_ms": trade_time_ms,
        "received_at_ms": received_at_ms,
        "receive_latency_ms": max(0, received_at_ms - event_time_ms),
        "receive_sequence": receive_sequence,
        "source_event_sha256": hashlib.sha256(canonical_bytes(event_identity)).hexdigest(),
        "raw_payload": data,
    }


def normalize_oi_row(row: dict[str, Any], *, requested_at_ms: int, received_at_ms: int) -> dict[str, Any]:
    symbol = str(row.get("symbol") or "").upper()
    open_interest = positive_decimal(row.get("sumOpenInterest"), "sumOpenInterest")
    open_interest_value = positive_decimal(row.get("sumOpenInterestValue"), "sumOpenInterestValue")
    timestamp_ms = int(row.get("timestamp") or 0)
    if timestamp_ms <= 0:
        raise ValueError("missing OI timestamp")
    identity = {"source": "binance_usdm_open_interest_statistics", "symbol": symbol, "timestamp_ms": timestamp_ms}
    return {
        "schema_version": "BinanceUsdmOpenInterest5mV1",
        "runtime_authority": RUNTIME_AUTHORITY,
        "source": "binance_usdm_open_interest_statistics",
        "symbol": symbol,
        "period": OI_PERIOD,
        "market_environment": "binance_usdm_public",
        "endpoint": OI_HISTORY_URL,
        "source_ref": OI_HISTORY_URL,
        "partition_timestamp_semantics": "RECEIPT_TIME",
        "sum_open_interest": str(open_interest),
        "sum_open_interest_value": str(open_interest_value),
        "period_end_ms": timestamp_ms,
        "requested_at_ms": requested_at_ms,
        "received_at_ms": received_at_ms,
        "source_observation_sha256": hashlib.sha256(canonical_bytes(identity)).hexdigest(),
        "raw_payload": row,
    }


def verify_chain(paths: Iterable[Path]) -> dict[str, Any]:
    previous: str | None = None
    records = 0
    for path in sorted(paths):
        with path.open("rb") as handle:
            for raw in handle:
                if not raw.strip():
                    continue
                record = json.loads(raw)
                claimed = record.pop("record_sha256")
                if record.get("previous_record_sha256") != previous:
                    raise ValueError(f"chain predecessor mismatch: {path}:{records + 1}")
                actual = hashlib.sha256(canonical_bytes(record)).hexdigest()
                if actual != claimed:
                    raise ValueError(f"record hash mismatch: {path}:{records + 1}")
                previous = claimed
                records += 1
    return {"records": records, "last_record_sha256": previous}


def load_latest_oi_timestamps(root: Path, symbols: Iterable[str]) -> dict[str, int]:
    latest = {symbol: 0 for symbol in symbols}
    missing = set(latest)
    for path in reversed(sorted(root.glob("date=*/observations.jsonl"))):
        for raw in _reverse_lines(path):
            if not raw.strip():
                continue
            record = json.loads(raw)
            symbol = str(record.get("symbol") or "")
            if symbol in missing:
                latest[symbol] = int(record.get("period_end_ms") or 0)
                missing.remove(symbol)
                if not missing:
                    return latest
    return latest


def _reverse_lines(path: Path, block_size: int = 65536) -> Iterable[bytes]:
    """Read backwards in bounded blocks; do not load a growing day into RAM."""
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        position = handle.tell()
        pending = b""
        while position:
            size = min(position, block_size)
            position -= size
            handle.seek(position)
            parts = (handle.read(size) + pending).split(b"\n")
            pending = parts[0]
            yield from reversed(parts[1:])
        if pending:
            yield pending


class ForwardCapture:
    def __init__(
        self,
        *,
        symbols: list[str],
        liquidation_root: Path,
        coverage_root: Path,
        oi_root: Path,
        status_path: Path,
        oi_symbols_file: Path | None = None,
    ):
        self.symbols = symbols
        self.oi_symbols_file = oi_symbols_file
        self.oi_symbols = load_shared_oi_symbols(oi_symbols_file, now_ms()) if oi_symbols_file else list(symbols)
        self.oi_scope_error: str | None = None
        self.oi_success_by_symbol: dict[str, int] = {}
        self.oi_sweep_started_ms: int | None = None
        self.oi_sweep_duration_ms: int | None = None
        self.oi_sweep_incomplete = True
        self.oi_sweep_in_progress = False
        self._oi_next_request_at = 0.0
        self.liquidation_root = liquidation_root
        self.coverage_root = coverage_root
        self.oi_root = oi_root
        self.status_path = status_path
        self.liquidation_writer = DailyHashChainWriter(liquidation_root, "events.jsonl")
        self.coverage = ConnectionCoverageTracker(coverage_root, symbols)
        self.oi_writer = DailyHashChainWriter(oi_root, "observations.jsonl")
        self.stop = asyncio.Event()
        self.started_at_ms = now_ms()
        self.websocket_connected = False
        self.websocket_last_message_ms: int | None = None
        self.websocket_reconnects = 0
        self.websocket_errors = 0
        self.websocket_messages = 0
        self.websocket_filtered = 0
        self.websocket_non_target = 0
        self.websocket_invalid = 0
        self.liquidation_records = 0
        self.receive_sequence = 0
        self.oi_requests = 0
        self.oi_errors = 0
        self.oi_records = 0
        self.oi_last_success_ms: int | None = None
        self.last_oi_timestamp = load_latest_oi_timestamps(
            oi_root, self.oi_symbols
        )
        self.last_error: str | None = None

    def reload_oi_scope(self) -> list[str]:
        try:
            symbols = (load_shared_oi_symbols(self.oi_symbols_file, now_ms())
                       if self.oi_symbols_file else list(self.symbols))
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            self.oi_scope_error = str(exc)
            self.oi_sweep_incomplete = True
            raise
        missing = [symbol for symbol in symbols if symbol not in self.last_oi_timestamp]
        if missing:
            self.last_oi_timestamp.update(load_latest_oi_timestamps(self.oi_root, missing))
        self.oi_symbols = symbols
        self.oi_scope_error = None
        return symbols

    async def wait_or_stop(self, seconds: float) -> bool:
        """Interrupt long server embargoes in bounded waits, without retrying early."""
        deadline = time.monotonic() + max(0.0, seconds)
        while not self.stop.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=min(60.0, remaining))
            except TimeoutError:
                continue
        return True

    def handle_force_order(self, raw: str, received_at_ms: int | None = None) -> dict[str, Any] | None:
        received = received_at_ms or now_ms()
        self.websocket_last_message_ms = received
        self.receive_sequence += 1
        self.websocket_messages += 1
        try:
            message = json.loads(raw)
            if not isinstance(message, dict):
                raise ValueError("force-order payload is not an object")
            data = message.get("data") if isinstance(message.get("data"), dict) else message
            order = data.get("o") if isinstance(data, dict) else None
            symbol = str(order.get("s") or "").upper() if isinstance(order, dict) else ""
            if symbol and symbol not in self.symbols:
                self.websocket_filtered += 1
                self.websocket_non_target += 1
                return None
            record = normalize_force_order(
                message,
                received_at_ms=received,
                receive_sequence=self.receive_sequence,
                allowed_symbols=self.symbols,
            )
        except (TypeError, ValueError) as exc:
            self.websocket_filtered += 1
            self.websocket_invalid += 1
            self.last_error = f"websocket_payload:{type(exc).__name__}:{exc}"
            logging.error("invalid target force-order payload error=%s", exc)
            return None
        path, record_hash = self.liquidation_writer.append(record, int(record["exchange_event_time_ms"]))
        self.liquidation_records += 1
        logging.info("liquidation snapshot symbol=%s side=%s notional=%s path=%s hash=%s", record["symbol"], record["position_liquidated"], record["notional"], path, record_hash)
        return record

    async def websocket_loop(self) -> None:
        try:
            import websockets
        except ModuleNotFoundError as exc:
            raise RuntimeError("websockets dependency is required") from exc
        delay = 1
        while not self.stop.is_set():
            try:
                async with websockets.connect(FORCE_ORDER_WS, ping_interval=20, ping_timeout=20, close_timeout=2, max_queue=4096) as websocket:
                    self.websocket_connected = True
                    self.coverage.connected(now_ms())
                    self.last_error = None
                    delay = 1
                    async for raw in websocket:
                        self.handle_force_order(raw)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.websocket_errors += 1
                self.last_error = f"websocket:{type(exc).__name__}:{exc}"
                logging.exception("liquidation websocket error")
            finally:
                self.coverage.disconnected(now_ms())
                self.websocket_connected = False
            if not self.stop.is_set():
                self.websocket_reconnects += 1
                await asyncio.sleep(delay)
                delay = min(MAX_BACKOFF_SECONDS, delay * 2)

    async def fetch_oi(self, session: Any, symbol: str) -> int:
        if await self.wait_or_stop(self._oi_next_request_at - time.monotonic()):
            return 0
        requested = now_ms()
        last = self.last_oi_timestamp.get(symbol, 0)
        limit = 2
        if self.oi_symbols_file is not None:
            limit = 165 if not last else min(500, max(3, (requested - last) // 300_000 + 2))
        query = urllib.parse.urlencode({"symbol": symbol, "period": OI_PERIOD, "limit": limit})
        self._oi_next_request_at = time.monotonic() + OI_REQUEST_PACE_SECONDS
        self.oi_requests += 1
        async with session.get(f"{OI_HISTORY_URL}?{query}") as response:
            if getattr(response, "status", 200) in (429, 418):
                raise OIRateLimitError(response.status, response.headers.get("Retry-After"))
            response.raise_for_status()
            rows = await response.json()
        received = now_ms()
        written = 0
        for row in sorted(rows, key=lambda item: int(item.get("timestamp") or 0)):
            record = normalize_oi_row(row, requested_at_ms=requested, received_at_ms=received)
            if record["symbol"] != symbol:
                raise ValueError(f"OI symbol mismatch: {record['symbol']} != {symbol}")
            timestamp = int(record["period_end_ms"])
            if timestamp > received or timestamp % 300_000:
                raise ValueError("OI timestamp is future or not an exact 5m key")
            if timestamp <= self.last_oi_timestamp.get(symbol, 0):
                continue
            self.oi_writer.append(record, received)
            self.last_oi_timestamp[symbol] = timestamp
            self.oi_records += 1
            written += 1
        self.oi_last_success_ms = received
        self.oi_success_by_symbol[symbol] = received
        return written

    async def oi_loop(self) -> None:
        try:
            import aiohttp
        except ModuleNotFoundError as exc:
            raise RuntimeError("aiohttp dependency is required") from exc
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            delay = 1.0
            while not self.stop.is_set():
                self.oi_sweep_started_ms = now_ms()
                self.oi_sweep_in_progress = True
                failed = False
                try:
                    symbols = self.reload_oi_scope()
                except (OSError, ValueError, TypeError, AttributeError) as exc:
                    self.oi_sweep_in_progress = False
                    self.oi_errors += 1
                    self.last_error = f"oi_scope:{exc}"
                    logging.exception("OI scope unavailable; no fallback requests")
                    await self.wait_or_stop(OI_POLL_SECONDS)
                    continue
                for symbol in symbols:
                    if self.stop.is_set():
                        break
                    try:
                        await self.fetch_oi(session, symbol)
                        delay = 1.0
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        failed = True
                        self.oi_errors += 1
                        self.last_error = f"oi:{symbol}:{type(exc).__name__}:{exc}"
                        logging.exception("OI capture error symbol=%s", symbol)
                        pause = exc.retry_seconds if isinstance(exc, OIRateLimitError) else delay
                        await self.wait_or_stop(pause)
                        delay = min(MAX_BACKOFF_SECONDS, delay * 2)
                self.oi_sweep_duration_ms = now_ms() - self.oi_sweep_started_ms
                # A complete large-universe sweep can legitimately exceed 500s.
                # Duration is telemetry; validity uses actual per-source timestamps.
                self.oi_sweep_incomplete = failed or self.stop.is_set()
                self.oi_sweep_in_progress = False
                await self.wait_or_stop(OI_POLL_SECONDS)

    def status_payload(self) -> dict[str, Any]:
        current = now_ms()
        return {
            "schema_version": SCHEMA_VERSION,
            "runtime_authority": RUNTIME_AUTHORITY,
            "updated_at_ms": current,
            "updated_at": utc_iso(current),
            "started_at_ms": self.started_at_ms,
            "symbols": self.symbols,
            "storage": {
                "liquidation_root": self.liquidation_root.as_posix(),
                "coverage_root": self.coverage_root.as_posix(),
                "open_interest_root": self.oi_root.as_posix(),
            },
            "source_limitations": {"force_order": "LATEST_PER_SYMBOL_PER_1000MS_ONLY"},
            "websocket": {
                "connected": self.websocket_connected,
                "last_message_age_ms": None if self.websocket_last_message_ms is None else current - self.websocket_last_message_ms,
                "reconnects": self.websocket_reconnects,
                "errors": self.websocket_errors,
                "messages": self.websocket_messages,
                "filtered": self.websocket_filtered,
                "non_target": self.websocket_non_target,
                "invalid": self.websocket_invalid,
                "records": self.liquidation_records,
            },
            "connection_coverage": {
                "active": self.coverage.active,
                "records": self.coverage.records,
                "last_interval_end_ms": self.coverage.last_interval_end_ms,
                "last_interval_age_ms": None if self.coverage.last_interval_end_ms is None else current - self.coverage.last_interval_end_ms,
            },
            "open_interest": {
                "symbols": self.oi_symbols,
                "scope_mode": "SHARED_PUBLIC_UNIVERSE" if self.oi_symbols_file else "FROZEN_DEFAULT",
                "scope_error": self.oi_scope_error,
                "sweep_duration_ms": self.oi_sweep_duration_ms,
                "sweep_incomplete": self.oi_sweep_incomplete,
                "sweep_in_progress": self.oi_sweep_in_progress,
                "receipt_age_ms_by_symbol": {s: None if s not in self.oi_success_by_symbol else current - self.oi_success_by_symbol[s] for s in self.oi_symbols},
                "event_age_ms_by_symbol": {s: None if not self.last_oi_timestamp.get(s) else current - self.last_oi_timestamp[s] for s in self.oi_symbols},
                "last_success_age_ms": None if self.oi_last_success_ms is None else current - self.oi_last_success_ms,
                "requests": self.oi_requests,
                "errors": self.oi_errors,
                "records": self.oi_records,
                "last_timestamp_by_symbol": self.last_oi_timestamp,
            },
            "last_error": self.last_error,
        }

    async def status_loop(self) -> None:
        while not self.stop.is_set():
            atomic_write(self.status_path, canonical_bytes(self.status_payload()) + b"\n")
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=STATUS_INTERVAL_SECONDS)
            except TimeoutError:
                pass

    async def coverage_loop(self) -> None:
        while not self.stop.is_set():
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=CONNECTION_COVERAGE_INTERVAL_SECONDS)
            except TimeoutError:
                self.coverage.checkpoint(now_ms())

    async def run(self) -> None:
        # Lazy platform imports keep normalization/constructor tests portable.
        # Lock precedes writer refresh: two processes must not cache the same tail.
        self.oi_root.mkdir(parents=True, exist_ok=True)
        lock = (self.oi_root / ".writer.lock").open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                if not lock.read(1):
                    lock.write(b"0")
                    lock.flush()
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.oi_writer = DailyHashChainWriter(self.oi_root, "observations.jsonl")
            self.last_oi_timestamp = load_latest_oi_timestamps(self.oi_root, self.oi_symbols)
            await self._run_locked()
        finally:
            lock.close()

    async def _run_locked(self) -> None:
        tasks = [
            asyncio.create_task(self.websocket_loop()),
            asyncio.create_task(self.oi_loop()),
            asyncio.create_task(self.status_loop()),
            asyncio.create_task(self.coverage_loop()),
        ]
        stop_waiter = asyncio.create_task(self.stop.wait())
        try:
            done, _ = await asyncio.wait([*tasks, stop_waiter], return_when=asyncio.FIRST_COMPLETED)
            if stop_waiter not in done:
                failed = next(task for task in tasks if task in done)
                error = failed.exception()
                if error is None:
                    raise RuntimeError("capture task exited unexpectedly")
                raise RuntimeError(f"capture task failed: {error}") from error
        finally:
            for task in [*tasks, stop_waiter]:
                task.cancel()
            await asyncio.gather(*tasks, stop_waiter, return_exceptions=True)


def healthcheck(path: Path) -> int:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        age = now_ms() - int(payload["updated_at_ms"])
        oi_age = payload["open_interest"]["last_success_age_ms"]
        websocket_invalid = int(payload["websocket"].get("invalid", 0))
        healthy = (
            payload.get("schema_version") == SCHEMA_VERSION
            and payload.get("runtime_authority") == RUNTIME_AUTHORITY
            and age <= 15_000
            and payload["websocket"]["connected"] is True
            and websocket_invalid == 0
            and oi_age is not None
            and int(oi_age) <= OI_STALE_SECONDS * 1000
        )
        oi = payload["open_interest"]
        if oi.get("scope_mode") == "SHARED_PUBLIC_UNIVERSE":
            ages = oi.get("event_age_ms_by_symbol", {})
            healthy = (healthy and not oi.get("scope_error")
                       and not oi.get("sweep_incomplete", True)
                       and bool(ages)
                       and all(age is not None and 0 <= age <= OI_STALE_SECONDS * 1000 for age in ages.values()))
    except Exception:
        healthy = False
    return 0 if healthy else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture research-only liquidation and OI forward evidence")
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--liquidation-root", type=Path, default=DEFAULT_LIQUIDATION_ROOT)
    parser.add_argument("--coverage-root", type=Path, default=DEFAULT_COVERAGE_ROOT)
    parser.add_argument("--oi-root", type=Path, default=DEFAULT_OI_ROOT)
    parser.add_argument("--oi-symbols-file", type=Path, default=None)
    parser.add_argument("--oi-config", type=Path, default=Path("research_lab/config/shared_oi_capture.json"))
    parser.add_argument("--status-path", type=Path, default=Path("research_lab/runtime/liquidation_stabilization_forward_status.json"))
    parser.add_argument("--healthcheck", action="store_true")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    if args.healthcheck:
        return healthcheck(args.status_path)
    logging.basicConfig(level=getattr(logging, args.log_level.upper()), format="%(asctime)s %(levelname)s %(message)s")
    symbols = sorted({symbol.strip().upper() for symbol in args.symbols.split(",") if symbol.strip()})
    if not symbols or any(symbol not in DEFAULT_SYMBOLS for symbol in symbols):
        raise SystemExit("only BTCUSDT and ETHUSDT are allowed by the frozen contract")
    capture = ForwardCapture(
        symbols=symbols,
        liquidation_root=args.liquidation_root,
        coverage_root=args.coverage_root,
        oi_root=args.oi_root,
        status_path=args.status_path,
        oi_symbols_file=configured_oi_symbols_file(args.oi_symbols_file, args.oi_config),
    )
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for signal_name in ("SIGINT", "SIGTERM"):
        if hasattr(signal, signal_name):
            loop.add_signal_handler(getattr(signal, signal_name), capture.stop.set)
    try:
        loop.run_until_complete(capture.run())
    finally:
        loop.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
