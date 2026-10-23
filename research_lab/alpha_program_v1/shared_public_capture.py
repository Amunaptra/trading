"""Bounded Binance USD-M public candle/funding capture service.

The service owns no order capability and never reads credentials.  REST is the
canonical payload source.  The public kline websocket is used only as a
low-latency close notification; a bounded REST overlap request repairs and
persists the authoritative closed bar.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import os
import signal
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from .shared_public_protocol import (
    EXCHANGE_INFO_ENDPOINT,
    FUNDING_ENDPOINT,
    HOUR_MS,
    KLINES_ENDPOINT,
    normalize_exchange_info,
    normalize_funding,
    normalize_kline,
)
from .shared_public_store import SharedPublicStore
from .liquidation_stabilization_forward_capture import DailyHashChainWriter

WS_BASE = "wss://fstream.binance.com/market/stream"
STABLE_BASES = frozenset({"BUSD", "DAI", "FDUSD", "TUSD", "USDC", "USDD", "USDE", "USD1", "USDP"})
USER_AGENT = "gravity-shared-public-capture/1"


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    data = (json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    try:
        with temporary.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


class RateLimited(RuntimeError):
    def __init__(self, status: int, retry_after_seconds: float):
        super().__init__(f"public HTTP {status}; Retry-After={retry_after_seconds}")
        self.status = status
        self.retry_after_seconds = (max(1.0, retry_after_seconds)
                                    if math.isfinite(retry_after_seconds) else 60.0)


@dataclass(frozen=True)
class Response:
    payload: Any
    requested_at_ms: int
    received_at_ms: int


class Transport(Protocol):
    async def get_json(self, endpoint: str, params: dict[str, Any]) -> Response: ...


class AioHttpTransport:
    """Fixed-host public GET transport; deliberately has no generic URL input."""

    def __init__(self, *, timeout_seconds: float = 15.0):
        self.timeout_seconds = timeout_seconds
        self._session: Any = None

    async def __aenter__(self) -> "AioHttpTransport":
        import aiohttp
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.timeout_seconds),
            headers={"User-Agent": USER_AGENT},
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._session is not None:
            await self._session.close()

    async def get_json(self, endpoint: str, params: dict[str, Any]) -> Response:
        if endpoint not in {EXCHANGE_INFO_ENDPOINT, KLINES_ENDPOINT, FUNDING_ENDPOINT}:
            raise ValueError("non-public or unapproved endpoint")
        if self._session is None:
            raise RuntimeError("transport is not open")
        requested = now_ms()
        async with self._session.get(endpoint, params=params) as response:
            if response.status in (418, 429):
                raw = response.headers.get("Retry-After", "1")
                try:
                    delay = float(raw)
                except ValueError:
                    delay = 1.0
                raise RateLimited(response.status, delay)
            response.raise_for_status()
            payload = await response.json()
            # Receipt is when the complete payload is available, not when
            # headers arrive. Earlier stamping leaks data across as-of cuts.
            received = now_ms()
            return Response(payload, requested, received)


@dataclass
class RequestBudget:
    remaining: int

    def take(self) -> bool:
        if self.remaining <= 0:
            return False
        self.remaining -= 1
        return True


class SharedPublicCapture:
    def __init__(self, project_root: Path, transport: Transport, *,
                 request_budget: int = 240, overlap_bars: int = 2,
                 request_interval_seconds: float = 1.0,
                 close_repair_interval_seconds: float = 0.1,
                 close_repair_workers: int = 8,
                 clock: Callable[[], int] = now_ms):
        if request_budget < 1 or not 1 <= overlap_bars <= 24:
            raise ValueError("invalid capture bounds")
        if not math.isfinite(request_interval_seconds) or request_interval_seconds <= 0:
            raise ValueError("invalid request interval")
        if (not math.isfinite(close_repair_interval_seconds) or
                close_repair_interval_seconds < 0.05):
            raise ValueError("invalid close repair interval")
        if not 1 <= close_repair_workers <= 32:
            raise ValueError("invalid close repair worker count")
        self.request_interval_seconds = request_interval_seconds
        self.close_repair_interval_seconds = close_repair_interval_seconds
        self.close_repair_workers = close_repair_workers
        self._request_lock = asyncio.Lock()
        self._next_request_at = 0.0
        self._next_close_repair_at = 0.0
        self._retry_until = 0.0
        self.root = Path(project_root).resolve()
        self.transport = transport
        self.request_budget = request_budget
        self.overlap_bars = overlap_bars
        self.clock = clock
        self.store: SharedPublicStore | None = None
        self.stop = asyncio.Event()
        self.universe: list[str] = []
        self.status_path = self.root / "research_lab/runtime/shared_public_capture_status.json"
        self.universe_path = self.root / "research_lab/runtime/shared_public_universe.json"
        self.started_at_ms = self.clock()
        self.last_success_ms: int | None = None
        self.last_error: str | None = None
        self.requests = self.appended_klines = self.appended_funding = 0
        self.ws_connected = False
        self.ws_last_message_ms: int | None = None
        self.ws_reconnects = self.ws_errors = 0
        self.close_notifications: asyncio.PriorityQueue[tuple[int, int, str]] = (
            asyncio.PriorityQueue(maxsize=4096))
        self._close_notification_sequence = 0
        self._queued_close_symbols: set[str] = set()
        self._missing_close_retry_at: dict[str, int] = {}
        self._missing_close_scan_hour: int | None = None
        self.missing_close_repairs = 0
        self._universe_writer: DailyHashChainWriter | None = None

    async def _request(self, budget: RequestBudget, endpoint: str,
                       params: dict[str, Any], *, priority: bool = False) -> Response | None:
        # REST backfill and websocket repairs share one pacing/backoff owner.
        # Closed-bar repairs are the latency-sensitive hourly path. Background
        # history/funding work yields until that bounded queue drains.
        while not priority and not self.close_notifications.empty() and not self.stop.is_set():
            await self._stop_wait(0.05)
        async with self._request_lock:
            next_request_at = self._next_close_repair_at if priority else self._next_request_at
            delay = max(next_request_at, self._retry_until) - time.monotonic()
            if delay > 0:
                await self._stop_wait(delay)
            if self.stop.is_set() or not budget.take():
                return None
            self.requests += 1
            if priority:
                self._next_close_repair_at = time.monotonic() + self.close_repair_interval_seconds
            else:
                self._next_request_at = time.monotonic() + self.request_interval_seconds
        # Keep only cadence accounting under the scheduler lock. Slow HTTP
        # responses may overlap, while request starts remain rate bounded.
        try:
            return await self.transport.get_json(endpoint, params)
        except RateLimited as exc:
            async with self._request_lock:
                self._retry_until = time.monotonic() + exc.retry_after_seconds
            raise

    async def refresh_universe(self, budget: RequestBudget) -> list[str]:
        response = await self._request(budget, EXCHANGE_INFO_ENDPOINT, {})
        if response is None:
            return self.universe
        normalized = normalize_exchange_info(response.payload,
                                             requested_at_ms=response.requested_at_ms,
                                             received_at_ms=response.received_at_ms)
        normalized["symbols"] = [s for s in normalized["symbols"]
                                 if s.endswith("USDT") and s[:-4] not in STABLE_BASES]
        normalized["stable_base_exclusions"] = sorted(STABLE_BASES)
        normalized["membership_meaning"] = "observed_current_not_historical"
        assert self.store is not None
        prior = self.store.state_get("public_universe")
        if prior is None or prior.get("source_ref") != normalized["source_ref"]:
            if self._universe_writer is None:
                self._universe_writer = DailyHashChainWriter(
                    self.root / "data_lake/market_state/binance_usdm/exchange_info",
                    "observations.jsonl",
                )
            self._universe_writer.append(normalized, normalized["received_at_ms"])
        self.store.state_set("public_universe", normalized)
        atomic_write_json(self.universe_path, normalized)
        self.universe = normalized["symbols"]
        return self.universe

    async def capture_klines(self, symbol: str, budget: RequestBudget,
                             *, latest_only: bool = False) -> int:
        assert self.store is not None
        completed_open = (self.clock() // HOUR_MS) * HOUR_MS - HOUR_MS
        target_start = completed_open - (2160 - 1) * HOUR_MS
        cursor_key = f"kline_backfill_cursor_v1:{symbol}"
        cursor = self.store.state_get(cursor_key)
        overlap_start = completed_open - (self.overlap_bars - 1) * HOUR_MS
        # Latest event can belong to a WS repair while the historical window
        # is still incomplete. Only successful backfill pages move this cursor.
        start = max(target_start, min(int(cursor['next_open']), overlap_start)) if cursor else target_start
        if latest_only:
            start = overlap_start
        total = 0
        while start <= completed_open and not self.stop.is_set():
            response = await self._request(budget, KLINES_ENDPOINT, {
                "symbol": symbol, "interval": "1h", "startTime": start,
                "endTime": completed_open + HOUR_MS - 1, "limit": 1000,
            }, priority=latest_only)
            if response is None:
                break
            if not isinstance(response.payload, list):
                raise ValueError("kline response is not a list")
            rows = []
            for raw in response.payload:
                try:
                    rows.append(normalize_kline(raw, symbol=symbol,
                                                requested_at_ms=response.requested_at_ms,
                                                received_at_ms=response.received_at_ms))
                except ValueError as exc:
                    logging.warning("reject kline symbol=%s reason=%s", symbol, exc)
                    raise ValueError(f"invalid kline page for {symbol}") from exc
            opens = [row['open_time'] for row in rows]
            if opens != sorted(set(opens)) or any(t < start or t > completed_open for t in opens):
                raise ValueError("unordered or out-of-window kline page")
            total += self.store.append("klines", symbol, rows)
            if not response.payload:
                break
            next_start = int(response.payload[-1][0]) + HOUR_MS
            if next_start <= start:
                raise ValueError("non-advancing kline page")
            start = next_start
            if not latest_only:
                self.store.state_set(cursor_key, {"next_open": start})
            if latest_only:
                break
        self.appended_klines += total
        return total

    async def capture_funding(self, symbol: str, budget: RequestBudget) -> int:
        assert self.store is not None
        response = await self._request(budget, FUNDING_ENDPOINT,
                                       {"symbol": symbol, "limit": 31})
        if response is None:
            return 0
        if not isinstance(response.payload, list):
            raise ValueError("funding response is not a list")
        rows = []
        for raw in response.payload:
            try:
                rows.append(normalize_funding(raw, symbol=symbol,
                                              requested_at_ms=response.requested_at_ms,
                                              received_at_ms=response.received_at_ms))
            except ValueError as exc:
                logging.warning("reject funding symbol=%s reason=%s", symbol, exc)
        count = self.store.append("funding", symbol, rows)
        self.appended_funding += count
        return count

    async def cycle(self) -> None:
        assert self.store is not None
        budget = RequestBudget(self.request_budget)
        await self.refresh_universe(budget)
        if not self.universe:
            raise RuntimeError("public universe is empty")
        state = self.store.state_get("capture_rotation_v1") or {"index": 0}
        index = int(state.get("index", 0)) % len(self.universe)
        processed = 0
        while budget.remaining and processed < len(self.universe) and not self.stop.is_set():
            symbol = self.universe[index]
            try:
                await self.capture_klines(symbol, budget)
                if budget.remaining:
                    await self.capture_funding(symbol, budget)
                self.last_success_ms = self.clock()
                self.last_error = None
                self.write_status()
            finally:
                # A failing symbol must not pin every subsequent cycle to it.
                index = (index + 1) % len(self.universe)
                processed += 1
                self.store.state_set("capture_rotation_v1", {"index": index, "symbol_count": len(self.universe)})
        self.last_success_ms = self.clock()
        self.last_error = None
        self.write_status()

    async def process_close_notifications(self, worker_id: int = 0) -> None:
        while not self.stop.is_set():
            try:
                _priority, _sequence, symbol = await asyncio.wait_for(
                    self.close_notifications.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            try:
                await self.capture_klines(symbol, RequestBudget(1), latest_only=True)
                self.last_success_ms = self.clock()
            except Exception as exc:
                self.last_error = f"ws_repair:{type(exc).__name__}:{exc}"
                logging.exception("closed-kline REST repair failed symbol=%s", symbol)
            finally:
                self._queued_close_symbols.discard(symbol)
                self.close_notifications.task_done()
                self.write_status()

    def queue_close_repair(self, symbol: str, *, priority: int = 1) -> bool:
        """Deduplicate queued/in-flight symbol repairs in the existing owner."""
        if symbol in self._queued_close_symbols:
            return False
        self._close_notification_sequence += 1
        try:
            self.close_notifications.put_nowait((priority, self._close_notification_sequence, symbol))
        except asyncio.QueueFull:
            return False
        self._queued_close_symbols.add(symbol)
        return True

    def schedule_missing_closes(self) -> int:
        """Repair only missing latest bars after a 15s WS grace, once/min/symbol.

        This reads the indexed local store, never substitutes an older context
        or synthesizes a candle. The established repair workers/Retry-After/
        request cadence remain the sole HTTP owner. BTC retains its existing
        immediate dedicated monitor.
        """
        current = self.clock()
        if self.store is None or current % HOUR_MS < 15_000:
            return 0
        if len(self.universe) > 1024:
            raise ValueError('missing_close_universe_bound')
        hour = current // HOUR_MS
        if self._missing_close_scan_hour != hour:
            # A failed old-hour query cannot defer a new-hour repair.
            self._missing_close_retry_at.clear()
            self._missing_close_scan_hour = hour
        names = set(self.universe)
        self._missing_close_retry_at = {symbol: at for symbol, at in self._missing_close_retry_at.items()
                                       if symbol in names}
        expected = current // HOUR_MS * HOUR_MS - 1
        added = 0
        for symbol in self.universe:
            if (symbol == 'BTCUSDT' or symbol in self._queued_close_symbols
                    or self._missing_close_retry_at.get(symbol, 0) > current):
                continue
            latest = self.store.latest_event('klines', symbol)
            if (latest is None or latest < expected) and self.queue_close_repair(symbol):
                self._missing_close_retry_at[symbol] = current + 60_000
                added += 1
        self.missing_close_repairs += added
        return added

    async def monitor_missing_closes(self) -> None:
        while not self.stop.is_set():
            try:
                self.schedule_missing_closes()
            except (ValueError, OSError, sqlite3.Error) as exc:
                self.last_error = f'missing_close_monitor:{type(exc).__name__}'
                logging.exception('latest closed-hour repair scan failed')
            await self._stop_wait(5.0)

    async def monitor_btc_close(self) -> None:
        """Guarantee the cross-sectional BTC dependency independent of WS order."""
        last_attempt_ms = -1_000
        while not self.stop.is_set():
            current = self.clock()
            expected_close = current // HOUR_MS * HOUR_MS - 1
            latest = self.store.latest_event('klines', 'BTCUSDT') if self.store else None
            if ('BTCUSDT' in self.universe and
                    (latest is None or latest < expected_close) and
                    current - last_attempt_ms >= 1_000):
                last_attempt_ms = current
                try:
                    await self.capture_klines(
                        'BTCUSDT', RequestBudget(1), latest_only=True)
                    self.last_success_ms = self.clock()
                except Exception as exc:
                    self.last_error = f"btc_close_repair:{type(exc).__name__}:{exc}"
                    logging.exception("BTC closed-kline REST repair failed")
                finally:
                    self.write_status()
            await self._stop_wait(0.25)

    def handle_ws_message(self, raw: str, received_at_ms: int | None = None) -> bool:
        """Validate official combined-stream kline close and enqueue REST repair."""
        self.ws_last_message_ms = received_at_ms if received_at_ms is not None else self.clock()
        try:
            message = json.loads(raw)
            data = message.get("data", message)
            kline = data["k"]
            symbol = str(data["s"])
            if (data.get("e") != "kline" or kline.get("i") != "1h" or
                    kline.get("x") is not True or symbol not in self.universe or
                    kline.get("s") != symbol):
                return False
            # BTC is required by every relative-BTC feature. Its authoritative
            # REST repair must not sit behind hundreds of independent symbols.
            priority = 0 if symbol == 'BTCUSDT' else 1
            return self.queue_close_repair(symbol, priority=priority)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError, asyncio.QueueFull):
            return False

    async def websocket_loop(self) -> None:
        import websockets
        while not self.stop.is_set():
            if not self.universe:
                await self._stop_wait(1.0)
                continue
            streams = [f"{symbol.lower()}@kline_1h" for symbol in self.universe]
            try:
                async with websockets.connect(WS_BASE, ping_interval=20, ping_timeout=20,
                                              close_timeout=2, max_queue=4096) as websocket:
                    self.ws_connected = True
                    # The connection stream limit isn't a control-frame byte
                    # limit. A 525-symbol frame is rejected with close 1008.
                    for offset in range(0, len(streams), 100):
                        await websocket.send(json.dumps({"method": "SUBSCRIBE",
                            "params": streams[offset:offset+100], "id": 1+offset//100},
                            separators=(",", ":")))
                        await self._stop_wait(0.5)
                    async for raw in websocket:
                        self.handle_ws_message(raw)
                        if self.stop.is_set():
                            break
            except Exception as exc:
                self.ws_errors += 1
                self.last_error = f"websocket:{type(exc).__name__}:{exc}"
                logging.exception("public kline websocket error")
            finally:
                self.ws_connected = False
                self.ws_reconnects += 1
            await self._stop_wait(5.0)

    async def _stop_wait(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self.stop.wait(), timeout=max(0.0, seconds))
        except asyncio.TimeoutError:
            pass

    def status_payload(self) -> dict[str, Any]:
        current = self.clock()
        return {
            "schema_version": "SharedPublicCaptureStatusV1",
            "generated_at_ms": current,
            "health_state": "HEALTHY" if self.last_success_ms is not None and not self.last_error else "DEGRADED",
            "source_environment": "binance_usdm_public",
            "orders_enabled": False,
            "universe_size": len(self.universe),
            "started_at_ms": self.started_at_ms,
            "last_success_ms": self.last_success_ms,
            "last_success_age_ms": None if self.last_success_ms is None else current - self.last_success_ms,
            "last_error": self.last_error,
            "counters": {"requests": self.requests, "appended_klines": self.appended_klines,
                         "appended_funding": self.appended_funding,
                         "missing_close_repairs_queued": self.missing_close_repairs},
            "websocket": {"connected": self.ws_connected, "last_message_ms": self.ws_last_message_ms,
                          "reconnects": self.ws_reconnects, "errors": self.ws_errors,
                          "queued_repairs": self.close_notifications.qsize()},
            "bounds": {"request_budget_per_cycle": self.request_budget, "kline_retention": 2160,
                       "funding_retention": 31, "overlap_bars": self.overlap_bars,
                       "request_interval_seconds": self.request_interval_seconds,
                       "close_repair_interval_seconds": self.close_repair_interval_seconds,
                       "close_repair_workers": self.close_repair_workers,
                       "missing_close_scan_seconds": 5, "missing_close_retry_ms": 60_000,
                       "missing_close_ws_grace_ms": 15_000,
                       "shared_backoff_remaining_seconds": max(0.0, self._retry_until-time.monotonic()),
                       "rate_limit_scope": "THIS_CAPTURE_PROCESS_NOT_HOST_IP"},
        }

    def write_status(self) -> None:
        atomic_write_json(self.status_path, self.status_payload())

    async def run(self, *, cycle_seconds: float = 60.0) -> None:
        with SharedPublicStore(self.root) as store:
            self.store = store
            workers: list[asyncio.Task[None]] = []
            try:
                workers = [asyncio.create_task(self.websocket_loop())]
                workers.extend(asyncio.create_task(self.process_close_notifications(worker_id))
                               for worker_id in range(self.close_repair_workers))
                workers.append(asyncio.create_task(self.monitor_btc_close()))
                workers.append(asyncio.create_task(self.monitor_missing_closes()))
                while not self.stop.is_set():
                    try:
                        await self.cycle()
                        await self._stop_wait(cycle_seconds)
                    except RateLimited as exc:
                        self.last_error = str(exc)
                        self.write_status()
                        await self._stop_wait(exc.retry_after_seconds)
                    except Exception as exc:
                        self.last_error = f"cycle:{type(exc).__name__}:{exc}"
                        logging.exception("public capture cycle failed")
                        self.write_status()
                        await self._stop_wait(min(cycle_seconds, 30.0))
            finally:
                self.stop.set()
                for worker in workers:
                    worker.cancel()
                if workers:
                    await asyncio.gather(*workers, return_exceptions=True)
                self.write_status()
                self.store = None


def healthcheck(path: Path, *, max_age_ms: int = 180_000, clock: Callable[[], int] = now_ms) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        age = clock() - int(payload["last_success_ms"])
        return (payload.get("schema_version") == "SharedPublicCaptureStatusV1" and
                payload.get("orders_enabled") is False and 0 <= age <= max_age_ms and
                payload.get("health_state") == "HEALTHY")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return False


async def _main(args: argparse.Namespace) -> int:
    root = Path(args.project_root)
    status = root / "research_lab/runtime/shared_public_capture_status.json"
    if args.healthcheck:
        return 0 if healthcheck(status, max_age_ms=args.health_max_age_ms) else 1
    async with AioHttpTransport(timeout_seconds=args.timeout_seconds) as transport:
        capture = SharedPublicCapture(root, transport, request_budget=args.request_budget,
                                      request_interval_seconds=args.request_interval_seconds,
                                      close_repair_interval_seconds=args.close_repair_interval_seconds,
                                      close_repair_workers=args.close_repair_workers)
        loop = asyncio.get_running_loop()
        for name in ("SIGINT", "SIGTERM"):
            if hasattr(signal, name):
                try:
                    loop.add_signal_handler(getattr(signal, name), capture.stop.set)
                except NotImplementedError:
                    pass
        await capture.run(cycle_seconds=args.cycle_seconds)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--request-budget", type=int, default=240)
    parser.add_argument("--request-interval-seconds", type=float, default=1.0)
    parser.add_argument("--close-repair-interval-seconds", type=float, default=0.1)
    parser.add_argument("--close-repair-workers", type=int, default=8)
    parser.add_argument("--cycle-seconds", type=float, default=60.0)
    parser.add_argument("--timeout-seconds", type=float, default=15.0)
    parser.add_argument("--healthcheck", action="store_true")
    parser.add_argument("--health-max-age-ms", type=int, default=180_000)
    return asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
