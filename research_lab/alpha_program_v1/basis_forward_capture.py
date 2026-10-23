from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import signal
import time
from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write


SPOT_WS = "wss://stream.binance.com:9443/stream?streams="
FUTURES_WS = "wss://fstream.binance.com/stream?streams="
BUCKET_MS = 300_000
CAPTURE_SETTLE_MS = 1_000
CONNECTION_STALE_MS = 3_000
DEPTH_STALE_MS = 3_000
BBO_STALE_MS = 30_000
DEPTH_SKEW_MS = 3_000
BBO_DEPTH_DIVERGENCE_BPS = Decimal("2")


def utc_iso_from_ms(value: int) -> str:
    return datetime.fromtimestamp(value / 1000, tz=UTC).isoformat()


def next_capture_ms(now_ms: int) -> int:
    return ((now_ms // BUCKET_MS) + 1) * BUCKET_MS + CAPTURE_SETTLE_MS


def canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _positive(value: Any, field: str) -> str:
    text = str(value)
    try:
        number = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal {field}") from exc
    if number <= 0:
        raise ValueError(f"non-positive {field}")
    return text


def normalize_bbo(venue: str, symbol: str, data: dict[str, Any], received_at_ms: int) -> dict[str, Any]:
    bid = _positive(data.get("b"), "bid")
    ask = _positive(data.get("a"), "ask")
    if Decimal(bid) >= Decimal(ask):
        raise ValueError("crossed or locked BBO")
    return {
        "venue": venue,
        "symbol": symbol,
        "bid_price": bid,
        "bid_qty": _positive(data.get("B"), "bid_qty"),
        "ask_price": ask,
        "ask_qty": _positive(data.get("A"), "ask_qty"),
        "update_id": int(data.get("u") or 0) or None,
        "exchange_event_time_ms": int(data.get("E") or 0) or None,
        "exchange_transaction_time_ms": int(data.get("T") or 0) or None,
        "received_at_ms": received_at_ms,
    }


def _normalize_levels(rows: Any, side: str) -> list[list[str]]:
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"empty {side} depth")
    levels = [[_positive(row[0], f"{side}_price"), _positive(row[1], f"{side}_qty")] for row in rows[:20]]
    prices = [Decimal(row[0]) for row in levels]
    if side == "bids" and any(left <= right for left, right in zip(prices, prices[1:])):
        raise ValueError("bids not strictly descending")
    if side == "asks" and any(left >= right for left, right in zip(prices, prices[1:])):
        raise ValueError("asks not strictly ascending")
    return levels


def normalize_depth(venue: str, symbol: str, data: dict[str, Any], received_at_ms: int) -> dict[str, Any]:
    bids = _normalize_levels(data.get("bids") or data.get("b"), "bids")
    asks = _normalize_levels(data.get("asks") or data.get("a"), "asks")
    if Decimal(bids[0][0]) >= Decimal(asks[0][0]):
        raise ValueError("crossed or locked depth")
    return {
        "venue": venue,
        "symbol": symbol,
        "bids": bids,
        "asks": asks,
        "level_count": min(len(bids), len(asks)),
        "first_update_id": int(data.get("U") or 0) or None,
        "final_update_id": int(data.get("u") or data.get("lastUpdateId") or 0) or None,
        "previous_final_update_id": int(data.get("pu") or 0) or None,
        "exchange_event_time_ms": int(data.get("E") or 0) or None,
        "exchange_transaction_time_ms": int(data.get("T") or 0) or None,
        "received_at_ms": received_at_ms,
    }


def divergence_bps(bbo: dict[str, Any], depth: dict[str, Any]) -> Decimal:
    bid = Decimal(bbo["bid_price"])
    ask = Decimal(bbo["ask_price"])
    mid = (bid + ask) / 2
    bid_diff = abs(bid - Decimal(depth["bids"][0][0])) / mid * Decimal(10_000)
    ask_diff = abs(ask - Decimal(depth["asks"][0][0])) / mid * Decimal(10_000)
    return max(bid_diff, ask_diff)


def evaluate_symbol(
    symbol: str,
    latest: dict[str, dict[str, dict[str, Any]]],
    connection_last_message_ms: dict[str, int | None],
    captured_at_ms: int,
) -> dict[str, Any]:
    reasons: list[str] = []
    venues: dict[str, Any] = {}
    for venue in ("spot", "perpetual"):
        venue_state = latest.get(venue, {}).get(symbol, {})
        bbo = deepcopy(venue_state.get("bbo"))
        depth = deepcopy(venue_state.get("depth"))
        last_message = connection_last_message_ms.get(venue)
        if last_message is None or captured_at_ms - last_message > CONNECTION_STALE_MS:
            reasons.append(f"{venue.upper()}_CONNECTION_STALE")
        if bbo is None:
            reasons.append(f"{venue.upper()}_BBO_MISSING")
        elif captured_at_ms - int(bbo["received_at_ms"]) > BBO_STALE_MS:
            reasons.append(f"{venue.upper()}_BBO_STALE")
        if depth is None:
            reasons.append(f"{venue.upper()}_DEPTH_MISSING")
        elif captured_at_ms - int(depth["received_at_ms"]) > DEPTH_STALE_MS:
            reasons.append(f"{venue.upper()}_DEPTH_STALE")
        divergence = None
        if bbo is not None and depth is not None:
            divergence = divergence_bps(bbo, depth)
            if divergence > BBO_DEPTH_DIVERGENCE_BPS:
                reasons.append(f"{venue.upper()}_BBO_DEPTH_DIVERGENCE")
        venues[venue] = {
            "bbo": bbo,
            "depth": depth,
            "connection_last_message_ms": last_message,
            "bbo_age_ms": None if bbo is None else captured_at_ms - int(bbo["received_at_ms"]),
            "depth_age_ms": None if depth is None else captured_at_ms - int(depth["received_at_ms"]),
            "bbo_depth_divergence_bps": None if divergence is None else str(divergence.quantize(Decimal("0.000001"))),
        }
    spot_depth = venues["spot"]["depth"]
    perpetual_depth = venues["perpetual"]["depth"]
    depth_skew_ms = None
    if spot_depth is not None and perpetual_depth is not None:
        depth_skew_ms = abs(int(spot_depth["received_at_ms"]) - int(perpetual_depth["received_at_ms"]))
        if depth_skew_ms > DEPTH_SKEW_MS:
            reasons.append("CROSS_VENUE_DEPTH_SKEW")
    return {
        "symbol": symbol,
        "eligible": not reasons,
        "reason_codes": sorted(set(reasons)),
        "cross_venue_depth_receive_skew_ms": depth_skew_ms,
        "venues": venues,
    }


class HashChainJsonlWriter:
    def __init__(self, root: Path):
        self.root = root
        self.previous_record_sha256 = self._latest_hash()

    def _latest_hash(self) -> str | None:
        files = sorted(self.root.glob("date=*/basis_5m.jsonl"))
        for path in reversed(files):
            with path.open("rb") as handle:
                lines = [line for line in handle if line.strip()]
            if lines:
                return json.loads(lines[-1])["record_sha256"]
        return None

    def append(self, payload: dict[str, Any]) -> tuple[Path, str]:
        chained = {**payload, "previous_record_sha256": self.previous_record_sha256}
        record_sha256 = hashlib.sha256(canonical_bytes(chained)).hexdigest()
        record = {**chained, "record_sha256": record_sha256}
        date = datetime.fromtimestamp(payload["captured_at_ms"] / 1000, tz=UTC).date().isoformat()
        path = self.root / f"date={date}" / "basis_5m.jsonl"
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


class BasisForwardCapture:
    def __init__(self, *, symbols: list[str], data_root: Path, status_path: Path):
        self.symbols = symbols
        self.data_root = data_root
        self.status_path = status_path
        self.latest: dict[str, dict[str, dict[str, Any]]] = {"spot": {}, "perpetual": {}}
        self.connection_last_message_ms: dict[str, int | None] = {"spot": None, "perpetual": None}
        self.connected = {"spot": False, "perpetual": False}
        self.reconnect_count = {"spot": 0, "perpetual": 0}
        self.error_count = {"spot": 0, "perpetual": 0}
        self.message_count = {"spot": 0, "perpetual": 0}
        self.last_error: dict[str, str | None] = {"spot": None, "perpetual": None}
        self.started_at_ms = time.time_ns() // 1_000_000
        self.writer = HashChainJsonlWriter(data_root)
        self.last_capture: dict[str, Any] | None = None
        self.stop = asyncio.Event()

    def _url(self, venue: str) -> str:
        streams = []
        for symbol in self.symbols:
            lower = symbol.lower()
            streams.extend((f"{lower}@bookTicker", f"{lower}@depth20@100ms"))
        return (SPOT_WS if venue == "spot" else FUTURES_WS) + "/".join(streams)

    def handle_message(self, venue: str, raw: str, received_at_ms: int | None = None) -> None:
        received = received_at_ms or time.time_ns() // 1_000_000
        message = json.loads(raw)
        stream = str(message.get("stream") or "")
        data = message.get("data") or {}
        symbol = str(data.get("s") or stream.split("@", 1)[0]).upper()
        if symbol not in self.symbols:
            return
        kind = "bbo" if stream.endswith("@bookTicker") else "depth" if "@depth20" in stream else None
        if kind is None:
            return
        normalized = normalize_bbo(venue, symbol, data, received) if kind == "bbo" else normalize_depth(venue, symbol, data, received)
        self.latest[venue].setdefault(symbol, {})[kind] = normalized
        self.connection_last_message_ms[venue] = received
        self.message_count[venue] += 1

    async def consume(self, venue: str) -> None:
        try:
            import websockets
        except ModuleNotFoundError as exc:
            raise RuntimeError("websockets dependency is required for live capture") from exc
        delay = 1
        while not self.stop.is_set():
            try:
                async with websockets.connect(
                    self._url(venue), ping_interval=20, ping_timeout=20, close_timeout=2, max_queue=4096
                ) as websocket:
                    self.connected[venue] = True
                    self.last_error[venue] = None
                    delay = 1
                    async for raw in websocket:
                        try:
                            self.handle_message(venue, raw)
                        except Exception as exc:
                            self.error_count[venue] += 1
                            self.last_error[venue] = f"message:{type(exc).__name__}:{exc}"
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.error_count[venue] += 1
                self.last_error[venue] = f"connection:{type(exc).__name__}:{exc}"
                logging.exception("basis forward %s websocket error", venue)
            finally:
                self.connected[venue] = False
            if not self.stop.is_set():
                self.reconnect_count[venue] += 1
                await asyncio.sleep(delay)
                delay = min(30, delay * 2)

    def build_record(self, observation_close_ms: int, captured_at_ms: int) -> dict[str, Any]:
        observations = [
            evaluate_symbol(symbol, self.latest, self.connection_last_message_ms, captured_at_ms)
            for symbol in self.symbols
        ]
        eligible_count = sum(1 for item in observations if item["eligible"])
        return {
            "schema_version": "BasisForwardObservationV1",
            "runtime_authority": "NONE",
            "candidate_id": "HYP-PERP-BASIS-CONVERGENCE-0005-V0",
            "observation_bucket": "5m_closed",
            "observation_close_ms": observation_close_ms,
            "observation_close_at": utc_iso_from_ms(observation_close_ms),
            "captured_at_ms": captured_at_ms,
            "captured_at": utc_iso_from_ms(captured_at_ms),
            "capture_delay_ms": captured_at_ms - observation_close_ms,
            "symbols_expected": len(self.symbols),
            "symbols_eligible": eligible_count,
            "symbols_ineligible": len(self.symbols) - eligible_count,
            "quality_limits": {
                "connection_stale_ms": CONNECTION_STALE_MS,
                "depth_stale_ms": DEPTH_STALE_MS,
                "bbo_stale_ms": BBO_STALE_MS,
                "cross_venue_depth_skew_ms": DEPTH_SKEW_MS,
                "bbo_depth_divergence_bps": str(BBO_DEPTH_DIVERGENCE_BPS),
            },
            "observations": observations,
        }

    async def capture_loop(self) -> None:
        while not self.stop.is_set():
            target = next_capture_ms(time.time_ns() // 1_000_000)
            await asyncio.sleep(max(0.0, (target - time.time_ns() // 1_000_000) / 1000))
            captured = time.time_ns() // 1_000_000
            close_ms = target - CAPTURE_SETTLE_MS
            record = self.build_record(close_ms, captured)
            path, record_hash = self.writer.append(record)
            self.last_capture = {
                "captured_at_ms": captured,
                "observation_close_ms": close_ms,
                "symbols_eligible": record["symbols_eligible"],
                "symbols_ineligible": record["symbols_ineligible"],
                "path": path.as_posix(),
                "record_sha256": record_hash,
            }
            logging.info("basis capture close=%s eligible=%s/%s", close_ms, record["symbols_eligible"], len(self.symbols))

    def status_payload(self) -> dict[str, Any]:
        now = time.time_ns() // 1_000_000
        return {
            "schema_version": "BasisForwardCaptureStatusV1",
            "runtime_authority": "NONE",
            "updated_at": utc_iso_from_ms(now),
            "started_at": utc_iso_from_ms(self.started_at_ms),
            "symbols": self.symbols,
            "connected": self.connected,
            "connection_last_message_age_ms": {
                venue: None if value is None else now - value for venue, value in self.connection_last_message_ms.items()
            },
            "message_count": self.message_count,
            "reconnect_count": self.reconnect_count,
            "error_count": self.error_count,
            "last_error": self.last_error,
            "next_capture_ms": next_capture_ms(now),
            "last_capture": self.last_capture,
        }

    async def status_loop(self) -> None:
        while not self.stop.is_set():
            _atomic_write(self.status_path, json.dumps(self.status_payload(), indent=2, sort_keys=True).encode() + b"\n")
            await asyncio.sleep(2)

    async def run(self) -> None:
        self.status_path.parent.mkdir(parents=True, exist_ok=True)
        tasks = [
            asyncio.create_task(self.consume("spot")),
            asyncio.create_task(self.consume("perpetual")),
            asyncio.create_task(self.capture_loop()),
            asyncio.create_task(self.status_loop()),
        ]
        try:
            await self.stop.wait()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture synchronized spot/perpetual BBO and depth evidence")
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument(
        "--data-root",
        type=Path,
        default=Path("data_lake/research/alpha_program_v1/perp_spot_basis_forward"),
    )
    parser.add_argument(
        "--status-path",
        type=Path,
        default=Path("research_lab/runtime/basis_forward_capture_status.json"),
    )
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level.upper()), format="%(asctime)s %(levelname)s %(message)s")
    symbols = sorted({value.strip().upper() for value in args.symbols.split(",") if value.strip()})
    recorder = BasisForwardCapture(symbols=symbols, data_root=args.data_root, status_path=args.status_path)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for name in ("SIGINT", "SIGTERM"):
        if hasattr(signal, name):
            loop.add_signal_handler(getattr(signal, name), recorder.stop.set)
    try:
        loop.run_until_complete(recorder.run())
    finally:
        loop.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
