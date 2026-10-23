"""Read-only live sources for EXPLOSION telemetry (ZERO AUTHORITY).

* 5m klines and book tickers: anonymous, GET-only Binance USD-M *public* market
  data with a hard request/deadline budget and an immediate stop on 418/429.
  The Collector's 5m candles carry neither quote volume nor taker-buy fields, so
  they cannot supply the volume/taker components; the Collector is not touched.
* Hourly CPC context: read-only view of the two runtime artifacts the CPC
  snapshot service already publishes.  No second liquidity computation.
* OI: bounded, validated tail read of the shared 5m OI log.  The hash chain is
  owned and verified by the CPC snapshot service; this reader validates each row
  causally and never writes state.
* Exchangeability, two separate facts: (1) *public* tradeability from one
  anonymous GET /fapi/v1/exchangeInfo per cycle, which with the observed BBO
  decides observational eligibility; (2) *Demo compatibility* from the cached
  Demo ``exchange_info.json`` file, reported as TRADEABLE / NOT_TRADEABLE /
  UNKNOWN and UNKNOWN whenever the cache is stale or unreadable.
  No signed/credentialed call exists in this module.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .cpc_explosion_telemetry import CPC_CONTEXT_FIELDS, FIVE_MINUTES_MS

PUBLIC_BASE = "https://fapi.binance.com"
FEATURE_PATH = Path("research_lab/runtime/cpc_feature_snapshot.json")
DECISION_PATH = Path("research_lab/runtime/cpc_decision_snapshot.json")
OI_ROOT = Path("data_lake/market_state/binance_usdm/open_interest_5m")
EXCHANGE_INFO_PATH = Path("execution_layer_v4/runtime/exchange_info.json")
OI_SCHEMA = "BinanceUsdmOpenInterest5mV1"
OI_SOURCE = "binance_usdm_open_interest_statistics"
OI_PUBLIC_ENDPOINT = "https://fapi.binance.com/futures/data/openInterestHist"
SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{2,24}$")
MIN_PUBLIC_EXCHANGE_ROWS = 50        # a truncated response must never mass-assert NOT_LISTED
DECISION_METRICS = ("signed_taker", "oi_change_6h_z30_rank", "momentum_rank")


def _default_http_get(url: str, timeout: float) -> tuple[int, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "cpc-explosion-telemetry/1"},
                                     method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, None


def _decode_klines(payload: Any, symbol: str, received_at_ms: int, settle_ms: int,
                   interval: str = "5m") -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        raise ValueError("payload_not_list")
    bars = []
    for row in payload:
        if not isinstance(row, list) or len(row) < 11:
            raise ValueError("kline_row_invalid")
        close_time = int(row[6])
        bars.append({
            "open_time": int(row[0]), "close_time": close_time,
            "open": float(row[1]), "high": float(row[2]), "low": float(row[3]), "close": float(row[4]),
            "volume": float(row[5]), "quote_volume": float(row[7]), "trades": int(row[8]),
            "taker_buy_base": float(row[9]), "taker_buy_quote": float(row[10]),
            # A bar is only "closed" after a settle margin: Binance has been seen to
            # revise just-closed candles within a few hundred milliseconds.
            "closed": close_time <= received_at_ms - settle_ms,
            "received_at_ms": received_at_ms,
            "source_ref": f"binance-usdm-public-rest-{interval}:{symbol}",
        })
    return bars


class LiveSources:
    """Duck-typed source set consumed by ``cpc_explosion_telemetry_service.run_once``."""

    def __init__(self, *, http_get: Callable[[str, float], tuple[int, Any]] | None = None,
                 workers: int | None = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], int] | None = None,
                 monotonic: Callable[[], float] = time.monotonic):
        self.http_get = http_get or _default_http_get
        self.workers, self.sleep, self.monotonic = workers, sleep, monotonic
        self.clock = clock or (lambda: time.time_ns() // 1_000_000)
        self.throttled = False          # set by any 418/429; instances live for one cycle

    # ------------------------------------------------------------------ public REST
    def _get(self, url: str, timeout: float) -> tuple[int, Any]:
        status, payload = self.http_get(url, timeout)
        if status in (418, 429):
            self.throttled = True
        return status, payload

    def _fetch_many(self, jobs: Sequence[tuple[str, str, str]], cfg: Mapping[str, Any],
                    interval: str = "5m") -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        """jobs: (key, symbol, url).  Budgeted, paced, GET-only, stops on 418/429."""
        fetch = cfg["fetch"]
        state = {"requests": 0, "rate_limited": self.throttled, "deadline_hit": False}
        lock = threading.Lock()
        started = self.monotonic()
        next_slot = [started]
        results: dict[str, dict[str, Any]] = {}

        def one(job: tuple[str, str, str]) -> tuple[str, dict[str, Any]]:
            key, symbol, url = job
            if not SYMBOL_PATTERN.match(symbol):
                return key, {"bars": None, "error": "invalid_symbol"}
            with lock:
                if state["rate_limited"]:
                    return key, {"bars": None, "error": "rate_limited"}
                now = self.monotonic()
                if (now - started > fetch["cycle_deadline_seconds"]
                        or state["requests"] >= fetch["max_requests_per_cycle"]):
                    state["deadline_hit"] = True
                    return key, {"bars": None, "error": "budget_exhausted"}
                state["requests"] += 1
                slot = max(next_slot[0], now)
                next_slot[0] = slot + fetch["pacing_seconds"]
            delay = slot - now
            if delay > 0:
                self.sleep(delay)
            try:
                status, payload = self._get(url, fetch["timeout_seconds"])
            except Exception as exc:                              # transport failure
                return key, {"bars": None, "error": f"transport:{type(exc).__name__}"}
            if status in (418, 429):
                with lock:
                    state["rate_limited"] = True
                return key, {"bars": None, "error": f"http_{status}"}
            if status != 200:
                return key, {"bars": None, "error": f"http_{status}"}
            received = self.clock()
            try:
                return key, {"bars": _decode_klines(payload, symbol, received, fetch["settle_ms"], interval),
                             "error": None}
            except (ValueError, TypeError):
                return key, {"bars": None, "error": "invalid_payload"}

        workers = self.workers or fetch["workers"]
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            for key, result in pool.map(one, jobs):
                results[key] = result
        return results, {"requests": state["requests"], "deadline_hit": state["deadline_hit"],
                         "rate_limited": state["rate_limited"]}

    def bars(self, symbols: Sequence[str], *, cfg: Mapping[str, Any], decision_time: int,
             now_ms: int) -> dict[str, Any]:
        limit = cfg["windows"]["fetch_bars"]
        jobs = [(s, s, f"{PUBLIC_BASE}/fapi/v1/klines?symbol={s}&interval=5m&limit={limit}"
                       f"&endTime={decision_time}") for s in symbols]
        results, meta = self._fetch_many(jobs, cfg)
        return {"results": results, **meta}

    def forward_bars(self, items: Sequence[tuple[str, str, int, int]], *, cfg: Mapping[str, Any],
                     now_ms: int) -> dict[str, Any]:
        jobs = [(key, symbol, f"{PUBLIC_BASE}/fapi/v1/klines?symbol={symbol}&interval=5m"
                              f"&startTime={start}&limit={limit}") for key, symbol, start, limit in items]
        results, meta = self._fetch_many(jobs, cfg)
        return {"results": results, **meta}

    def target_bars(self, items: Sequence[tuple[str, str, int, int, int]], *, cfg: Mapping[str, Any],
                    now_ms: int) -> dict[str, Any]:
        """Closed public 1m klines for the target-path lane.

        ``items``: (key, symbol, start_ms, end_ms, limit).  ``cfg`` is the target-path
        config whose ``fetch`` block carries its own workers, pacing, deadline and
        request cap; the shared 418/429 latch still applies.
        """
        jobs = [(key, symbol, f"{PUBLIC_BASE}/fapi/v1/klines?symbol={symbol}&interval=1m"
                              f"&startTime={start}&endTime={end}&limit={limit}")
                for key, symbol, start, end, limit in items]
        results, meta = self._fetch_many(jobs, cfg, interval="1m")
        return {"results": results, **meta}

    def entry_book(self, cfg: Mapping[str, Any], now_ms: int) -> dict[str, Any]:
        """One fresh anonymous bulk bookTicker for freezing target entries.

        Unlike ``book`` this records when the request started and finished plus the
        exchange update time, so the caller can prove the quote was observed after the
        trigger became known.  Bounded retry on transport/5xx; 418/429 latch and stop.
        """
        entry = cfg["entry"]
        base = {"error": None, "quotes": {}, "requested_at_ms": None, "received_at_ms": None,
                "source": "binance-usdm-public-rest:/fapi/v1/ticker/bookTicker"}
        if self.throttled:
            return {**base, "error": "rate_limited"}
        error = "entry_book_unavailable"
        for attempt in range(entry["attempts"]):
            requested = self.clock()
            try:
                status, payload = self._get(f"{PUBLIC_BASE}/fapi/v1/ticker/bookTicker", entry["timeout_seconds"])
            except Exception as exc:
                error = f"entry_book_transport:{type(exc).__name__}"
            else:
                if status in (418, 429):
                    return {**base, "error": f"entry_book_http_{status}"}
                if status == 200 and isinstance(payload, list):
                    received = self.clock()
                    quotes: dict[str, dict[str, Any]] = {}
                    for row in payload:
                        try:
                            bid, ask, symbol = float(row["bidPrice"]), float(row["askPrice"]), str(row["symbol"])
                        except (KeyError, TypeError, ValueError):
                            continue
                        if 0 < bid < ask:
                            when = row.get("time")
                            quotes[symbol] = {"bid": bid, "ask": ask,
                                              "exchange_time_ms": when if type(when) is int else None}
                    return {**base, "quotes": quotes, "requested_at_ms": requested, "received_at_ms": received}
                error = f"entry_book_http_{status}" if status != 200 else "entry_book_invalid_payload"
                if status is not None and status < 500 and status != 200:
                    break                                     # client errors are not retried
            if attempt + 1 < entry["attempts"]:
                self.sleep(entry["retry_seconds"])
        return {**base, "error": error}

    def book(self, cfg: Mapping[str, Any], now_ms: int) -> dict[str, dict[str, Any]]:
        status, payload = self._get(f"{PUBLIC_BASE}/fapi/v1/ticker/bookTicker",
                                    cfg["fetch"]["timeout_seconds"])
        if status != 200 or not isinstance(payload, list):
            raise RuntimeError(f"book_ticker_http_{status}")
        received = self.clock()
        book: dict[str, dict[str, Any]] = {}
        for row in payload:
            try:
                bid, ask = float(row["bidPrice"]), float(row["askPrice"])
                symbol = str(row["symbol"])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 < bid < ask:
                book[symbol] = {"state": "OK", "bid": bid, "ask": ask, "received_at_ms": received}
        return book

    def public_exchange(self, cfg: Mapping[str, Any], now_ms: int) -> dict[str, Any]:
        """Current public USD-M tradeability: one anonymous GET, no credentials.

        On any failure the result is ``UNKNOWN`` for every symbol; a failed or
        truncated read never asserts NOT_LISTED.
        """
        unknown = {"symbols": {}, "missing_state": "UNKNOWN"}
        fetch = cfg["fetch"]
        attempts = fetch["exchange_info_attempts"]
        status, payload = None, None
        for attempt in range(attempts):
            try:
                status, payload = self._get(f"{PUBLIC_BASE}/fapi/v1/exchangeInfo",
                                            fetch["exchange_info_timeout_seconds"])
            except Exception as exc:
                if attempt + 1 >= attempts:
                    return {**unknown,
                            "error": f"public_exchange_info_transport:{type(exc).__name__}"}
                self.sleep(fetch["exchange_info_retry_seconds"])
                continue
            # Rate-limit responses set the shared stop flag and must never be retried.
            if status in (418, 429):
                return {**unknown, "error": f"public_exchange_info_http_{status}"}
            if status is not None and status >= 500 and attempt + 1 < attempts:
                self.sleep(fetch["exchange_info_retry_seconds"])
                continue
            break
        rows = payload.get("symbols") if isinstance(payload, dict) else None
        if status != 200:
            return {**unknown, "error": f"public_exchange_info_http_{status}"}
        if not isinstance(rows, list) or len(rows) < MIN_PUBLIC_EXCHANGE_ROWS:
            return {**unknown, "error": "public_exchange_info_invalid"}
        received = self.clock()
        ref = f"binance-usdm-public-rest:/fapi/v1/exchangeInfo@{received}"
        symbols: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, Mapping) or not isinstance(row.get("symbol"), str):
                continue
            tradeable = (row.get("status") == "TRADING" and row.get("contractType") == "PERPETUAL"
                         and row.get("quoteAsset") == "USDT")
            symbols[row["symbol"]] = {"state": "TRADEABLE" if tradeable else "NOT_TRADEABLE",
                                      "source_ref": ref}
        return {"error": None, "symbols": symbols, "missing_state": "NOT_LISTED",
                "received_at_ms": received}

    # ------------------------------------------------------------------ local read-only files
    def demo_exchange(self, root: Path, now_ms: int, cfg: Mapping[str, Any]) -> dict[str, Any]:
        """Cached Demo exchange-info verdict (file read only).

        Fresh cache: TRADEABLE / NOT_TRADEABLE per symbol (absent = NOT_TRADEABLE).
        Stale or unreadable cache: UNKNOWN for every symbol, never a compatibility claim.
        """
        path = Path(root) / EXCHANGE_INFO_PATH
        try:
            age_ms = now_ms - int(path.stat().st_mtime * 1000)
            info = json.loads(path.read_text(encoding="utf-8"))
            rows = info["symbols"] if isinstance(info, dict) else info
            if not isinstance(rows, list):
                raise ValueError("symbols_not_list")
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            return {"error": "exchange_info_unreadable", "symbols": {}, "missing_state": "UNKNOWN",
                    "missing_reason": "exchange_info_unreadable", "cache_age_ms": None}
        if age_ms > cfg["eligibility"]["max_exchange_info_age_ms"]:
            return {"error": "exchange_info_stale", "symbols": {}, "missing_state": "UNKNOWN",
                    "missing_reason": "exchange_info_stale", "cache_age_ms": age_ms}
        ref = f"{EXCHANGE_INFO_PATH.as_posix()}@age_ms={age_ms}"
        symbols: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, Mapping) or not isinstance(row.get("symbol"), str):
                continue
            tradeable = (row.get("status") == "TRADING" and row.get("contractType") == "PERPETUAL"
                         and row.get("quoteAsset") == "USDT")
            symbols[row["symbol"]] = {"state": "TRADEABLE" if tradeable else "NOT_TRADEABLE",
                                      "reason": None if tradeable else "demo_status_or_contract",
                                      "source_ref": ref}
        return {"error": None, "symbols": symbols, "missing_state": "NOT_TRADEABLE",
                "missing_reason": "not_listed_in_demo_cache", "cache_age_ms": age_ms,
                "source_ref": ref}

    def hourly(self, root: Path, cfg: Mapping[str, Any]) -> dict[str, Any]:
        root = Path(root)
        try:
            feature = json.loads((root / FEATURE_PATH).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"error": "feature_snapshot_unreadable", "rows": {}, "snapshot": None}
        rows = feature.get("rows") if isinstance(feature, dict) else None
        if (not isinstance(feature, dict) or feature.get("version") != "CPCFeatureSnapshotV1"
                or not isinstance(rows, list) or type(feature.get("decision_time")) is not int
                or type(feature.get("as_of_ms")) is not int
                or not isinstance(feature.get("snapshot_id"), str)):
            return {"error": "feature_snapshot_invalid", "rows": {}, "snapshot": None}
        indexed: dict[str, dict[str, Any]] = {}
        for row in rows:
            if isinstance(row, Mapping) and isinstance(row.get("symbol"), str):
                indexed[row["symbol"]] = {k: row[k] for k in CPC_CONTEXT_FIELDS if k in row}
        try:
            decision = json.loads((root / DECISION_PATH).read_text(encoding="utf-8"))
            diagnostics = decision.get("diagnostics")
        except (OSError, json.JSONDecodeError, AttributeError):
            diagnostics = None
        # The two artifacts are replaced separately; use the decision diagnostics
        # only when they cover exactly the same symbols, never on a guess.
        if isinstance(diagnostics, list):
            by_symbol = {d.get("symbol"): d for d in diagnostics if isinstance(d, Mapping)}
            if set(by_symbol) == set(indexed):
                for symbol, diag in by_symbol.items():
                    target = indexed[symbol]
                    target["cpc_status"] = diag.get("status")
                    target["cpc_reasons"] = [r for r in (diag.get("reasons") or []) if isinstance(r, str)]
                    metrics = diag.get("metrics") if isinstance(diag.get("metrics"), Mapping) else {}
                    for name in DECISION_METRICS:
                        if name in metrics:
                            target[name] = metrics[name]
        return {"error": None, "rows": indexed,
                "snapshot": {"snapshot_id": feature["snapshot_id"],
                             "decision_time": feature["decision_time"], "as_of_ms": feature["as_of_ms"]}}

    def oi(self, root: Path, symbols: Sequence[str], *, decision_time: int, as_of_ms: int,
           cfg: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        params = cfg["oi"]
        wanted = set(symbols)
        files = sorted((Path(root) / OI_ROOT).glob("date=*/observations.jsonl"))[-params["tail_files"]:]
        if not files:
            return {s: {"samples": {}, "receipts": {}, "error": "oi_log_unavailable"} for s in symbols}
        budget = params["max_tail_bytes"]
        seen: dict[tuple[str, int], list[tuple[float, int]]] = defaultdict(list)
        for path in reversed(files):
            if budget <= 0:
                break
            try:
                with path.open("rb") as handle:
                    size = path.stat().st_size
                    start = max(0, size - budget)
                    handle.seek(start)
                    if start:
                        handle.readline()                        # drop the cut first line
                    lines = handle.readlines()
                budget -= size - start
            except OSError:
                continue
            for raw in lines:
                if not raw.endswith(b"\n"):
                    continue                                     # in-progress append
                try:
                    row = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                key = self._oi_key(row, wanted, decision_time, as_of_ms, params["grid_ms"])
                if key is not None:
                    seen[key[0]].append((key[1], key[2]))
        out: dict[str, dict[str, Any]] = {
            s: {"samples": {}, "receipts": {}, "error": "oi_no_rows"} for s in symbols}
        for (symbol, ms), observations in seen.items():
            if len({value for value, _ in observations}) != 1:
                continue                                         # conflicting values poison the key
            target = out[symbol]
            target["samples"][ms] = observations[0][0]
            target["receipts"][ms] = min(receipt for _, receipt in observations)
            target["error"] = None
        return out

    @staticmethod
    def _oi_key(row: Any, wanted: set[str], decision_time: int, as_of_ms: int, grid: int
                ) -> tuple[tuple[str, int], float, int] | None:
        if not isinstance(row, dict) or row.get("schema_version") != OI_SCHEMA:
            return None
        symbol, ms, receipt = row.get("symbol"), row.get("period_end_ms"), row.get("received_at_ms")
        if symbol not in wanted or row.get("source") != OI_SOURCE or row.get("period") != "5m":
            return None
        public = row.get("market_environment") == "binance_usdm_public" or (
            "market_environment" not in row and row.get("endpoint") == OI_PUBLIC_ENDPOINT)
        if not public or type(ms) is not int or type(receipt) is not int:
            return None
        if ms % grid or ms > decision_time or receipt > as_of_ms or receipt < ms:
            return None
        try:
            value = float(row["sum_open_interest"])
        except (KeyError, TypeError, ValueError):
            return None
        if not value > 0:
            return None
        return (symbol, ms), value, receipt


__all__ = ["LiveSources", "FIVE_MINUTES_MS"]
