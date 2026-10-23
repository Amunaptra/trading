"""Small CPC-owned bridge to the proven V4 exchange primitives.

This module is deliberately an execution boundary, not an alpha adapter.  It
does not build an order, size a position, apply a policy, or import the legacy
``submit_entry_once.build_intent`` path.  Callers must provide an immutable
(already validated and journaled) exchange request.

The read path is intentionally conservative.  A terminal order lookup is
preferred because an IOC can disappear from ``openOrders`` immediately.  A
negative terminal lookup is followed by an open-order scan as a consistency
check.  A failed or malformed read is never converted into ``NOT_FOUND``.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, Callable, Mapping, Protocol
from urllib.parse import urlsplit

from .cpc_portfolio_guard import evaluate_portfolio_guard


DEMO_HOSTNAME = "demo-fapi.binance.com"
TERMINAL_ORDER_NOT_FOUND_CODE = -2013
TERMINAL_ORDER_STATUSES = frozenset(
    {"FILLED", "CANCELED", "CANCELLED", "EXPIRED", "EXPIRED_IN_MATCH"}
)


class DemoEndpointError(ValueError):
    """Raised when a gateway is not pinned to the exact Binance Demo host."""


class DemoSymbolUnavailableError(RuntimeError):
    """Raised when a public-universe symbol is not tradeable on Demo."""


class LookupStatus(str, Enum):
    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ClientIdLookup:
    status: LookupStatus
    symbol: str
    client_order_id: str
    order: Mapping[str, Any] | None = None
    source: str = ""
    reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "symbol": self.symbol,
            "client_order_id": self.client_order_id,
            "order": dict(self.order) if isinstance(self.order, Mapping) else None,
            "source": self.source,
            "reason": self.reason,
        }


class ExchangeGateway(Protocol):
    """The only surface exposed to the CPC runtime."""

    def lookup_order_by_client_id(self, symbol: str, client_order_id: str) -> dict[str, Any]: ...

    def submit_entry(self, execution_request: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def submit_protection(self, execution_request: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def lookup_protection_by_client_id(self, symbol: str, client_order_id: str) -> dict[str, Any]: ...

    def cancel_protection_by_client_id(self, symbol: str, client_order_id: str) -> dict[str, Any]: ...


# Descriptive alias used by the architecture documents and callers that want
# to depend on the protocol rather than this concrete transport.
CpcV4GatewayProtocol = ExchangeGateway


def require_demo_base_url(base_url: str) -> str:
    """Require HTTPS and the exact Binance Futures Demo hostname.

    Prefix/suffix lookalikes (for example ``evil.demo-fapi.binance.com``) are
    rejected.  A missing URL is also rejected; silently defaulting a caller's
    production settings to Demo would hide configuration errors.
    """
    if not isinstance(base_url, str) or not base_url.strip():
        raise DemoEndpointError("binance_demo_base_url_required")
    parsed = urlsplit(base_url.strip())
    if parsed.scheme.lower() != "https" or parsed.hostname != DEMO_HOSTNAME or parsed.port is not None:
        raise DemoEndpointError("binance_demo_exact_hostname_required")
    return f"https://{DEMO_HOSTNAME}"


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        return Decimal("0")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")
    return number if number.is_finite() else Decimal("0")


def _request_from(value: Mapping[str, Any], *, field: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{field}_must_be_mapping")
    # Copy only the caller's prebuilt payload.  No order type, price,
    # quantity, client ID, retry count, or policy is introduced here.
    return dict(value)


def _request_order_id(request: Mapping[str, Any]) -> str:
    value = request.get("newClientOrderId")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("execution_request_client_order_id_required")
    return value.strip()


def _request_symbol(request: Mapping[str, Any]) -> str:
    value = request.get("symbol")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("execution_request_symbol_required")
    return value.strip().upper()


def _response_data(response: Mapping[str, Any]) -> Mapping[str, Any]:
    data = response.get("data")
    return data if isinstance(data, Mapping) else {}


def _is_terminal_status(status: Any) -> bool:
    return str(status or "").upper() in TERMINAL_ORDER_STATUSES


def classify_ioc_outcome(
    execution_request: Mapping[str, Any], response: Mapping[str, Any]
) -> dict[str, Any]:
    """Purely classify one IOC ACK; never reads exchange state or sleeps.

    The input request is the exact payload sent to Binance.  This function
    intentionally knows only IOC fill semantics; it does not import CPC
    mechanics, sizing, or the legacy V4 submit module.
    """
    request = _request_from(execution_request, field="execution_request")
    if not isinstance(response, Mapping):
        response = {"ok": False, "error": "malformed_submit_response"}
    is_ioc = (
        str(request.get("type") or "").upper() == "LIMIT"
        and str(request.get("timeInForce") or "").upper() == "IOC"
    )
    data = _response_data(response)
    executed = _decimal(data.get("executedQty"))
    original = _decimal(data.get("origQty") or request.get("quantity"))
    ok = response.get("ok") is True
    ack_status = str(data.get("status") or "").upper()
    if not is_ioc:
        return {
            "is_ioc": False,
            "is_bounded_ioc": False,
            "classification": "not_ioc",
            "executed_qty": str(executed),
            "original_qty": str(original),
            "protection_required": False,
            "terminal": False,
            "reconciliation_required": False,
        }
    if not ok:
        # A failed HTTP response does not prove that Binance did not accept a
        # request.  The caller must reconcile the deterministic client ID.
        return {
            "is_ioc": True,
            "is_bounded_ioc": True,
            "classification": "submit_failed",
            "executed_qty": str(executed),
            "original_qty": str(original),
            "protection_required": False,
            "terminal": False,
            "reconciliation_required": True,
        }
    if executed <= 0:
        fill_class = "zero_fill"
    elif original > 0 and executed < original:
        fill_class = "partial_fill"
    else:
        fill_class = "full_fill"
    terminal = _is_terminal_status(ack_status)
    # Keep the extracted V4 primitive's public classification strings for
    # parity. ``terminal`` is carried separately so a caller can decide
    # whether a deterministic lookup is still required.
    classification = {
        "zero_fill": "ioc_zero_fill_terminal",
        "partial_fill": "ioc_partial_fill",
        "full_fill": "ioc_full_fill",
    }[fill_class]
    return {
        "is_ioc": True,
        "is_bounded_ioc": True,
        "classification": classification,
        "executed_qty": str(executed),
        "original_qty": str(original),
        "protection_required": executed > 0,
        "terminal": terminal,
        "reconciliation_required": not terminal,
        "ack_status": ack_status or None,
    }


# Name retained as an obvious extraction point for callers migrating from the
# V4 primitive map.  It is a pure function and has no legacy-module import.
classify_ioc_submit_response = classify_ioc_outcome


class CpcV4Gateway:
    """Dependency-injected, Demo-pinned transport boundary.

    ``terminal_order_lookup`` and ``open_orders_lookup`` make the read path
    deterministic in tests and allow a production wrapper to supply a client
    with its existing signed-read implementation.  The default client path
    uses the proven V4 ``BinanceClient`` methods only.
    """

    def __init__(
        self,
        client: Any,
        *,
        base_url: str | None = None,
        terminal_order_lookup: Callable[[str, str], Mapping[str, Any]] | None = None,
        open_orders_lookup: Callable[[str], Mapping[str, Any]] | None = None,
        protection_submitter: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
        clock_ms: Callable[[], int] | None = None,
        monotonic_ms: Callable[[], int] | None = None,
        rules_cache_ttl_ms: int = 300_000,
        commission_cache_ttl_ms: int = 30_000,
        public_read_retry_attempts: int = 3,
        public_read_retry_delay_seconds: float = 0.2,
    ) -> None:
        if client is None:
            raise TypeError("binance_client_required")
        resolved_url = base_url or getattr(client, "base_url", None)
        self.base_url = require_demo_base_url(resolved_url)
        self.client = client
        self._terminal_order_lookup = terminal_order_lookup
        self._open_orders_lookup = open_orders_lookup
        self._protection_submitter = protection_submitter
        self._clock_ms = clock_ms or (lambda: time.time_ns() // 1_000_000)
        if (isinstance(rules_cache_ttl_ms, bool)
                or not isinstance(rules_cache_ttl_ms, int)
                or rules_cache_ttl_ms <= 0):
            raise ValueError("rules_cache_ttl_ms_invalid")
        self._monotonic_ms = monotonic_ms or (lambda: time.monotonic_ns() // 1_000_000)
        self._rules_cache_ttl_ms = rules_cache_ttl_ms
        self._rules_cache: dict[str, tuple[int, dict[str, Any]]] = {}
        self._rules_cache_lock = threading.Lock()
        self._demo_exchange_info_cache: tuple[int, dict[str, Mapping[str, Any]]] | None = None
        self._demo_exchange_info_cache_lock = threading.Lock()
        if (isinstance(commission_cache_ttl_ms, bool)
                or not isinstance(commission_cache_ttl_ms, int)
                or commission_cache_ttl_ms <= 0):
            raise ValueError("commission_cache_ttl_ms_invalid")
        self._commission_cache_ttl_ms = commission_cache_ttl_ms
        self._commission_cache: dict[str, tuple[int, dict[str, Any]]] = {}
        self._commission_cache_lock = threading.Lock()
        if (isinstance(public_read_retry_attempts, bool)
                or not isinstance(public_read_retry_attempts, int)
                or public_read_retry_attempts <= 0):
            raise ValueError("public_read_retry_attempts_invalid")
        if (isinstance(public_read_retry_delay_seconds, bool)
                or not isinstance(public_read_retry_delay_seconds, (int, float))
                or public_read_retry_delay_seconds < 0):
            raise ValueError("public_read_retry_delay_seconds_invalid")
        self._public_read_retry_attempts = public_read_retry_attempts
        self._public_read_retry_delay_seconds = float(public_read_retry_delay_seconds)

    @classmethod
    def from_settings(
        cls,
        settings: Mapping[str, Any],
        *,
        client: Any | None = None,
        client_factory: Callable[[Mapping[str, Any]], Any] | None = None,
        **kwargs: Any,
    ) -> "CpcV4Gateway":
        if not isinstance(settings, Mapping):
            raise TypeError("settings_must_be_mapping")
        base_url = settings.get("base_url")
        require_demo_base_url(base_url)
        if client is None:
            if client_factory is not None:
                client = client_factory(settings)
            else:
                # Lazy import keeps the pure CPC package usable in focused
                # tests without pulling in runtime-only dependencies.
                from execution_layer_v4.src.binance_client import BinanceClient

                client = BinanceClient(dict(settings))
        return cls(client, base_url=base_url, **kwargs)

    def _terminal_read(self, symbol: str, client_order_id: str) -> Mapping[str, Any] | None:
        if self._terminal_order_lookup is not None:
            return self._terminal_order_lookup(symbol, client_order_id)
        query = getattr(self.client, "query_order", None)
        if callable(query):
            return query(symbol, client_order_id)
        signed_get = getattr(self.client, "signed_get", None)
        if callable(signed_get):
            return signed_get(
                "/fapi/v1/order",
                {"symbol": symbol, "origClientOrderId": client_order_id},
            )
        return None

    def _open_read(self, symbol: str) -> Mapping[str, Any] | None:
        if self._open_orders_lookup is not None:
            return self._open_orders_lookup(symbol)
        method = getattr(self.client, "open_orders", None)
        return method(symbol) if callable(method) else None

    @staticmethod
    def _explicit_not_found(response: Mapping[str, Any] | None) -> bool:
        if not isinstance(response, Mapping) or response.get("ok") is True:
            return False
        error = response.get("error")
        if not isinstance(error, Mapping):
            return False
        try:
            return int(error.get("code")) == TERMINAL_ORDER_NOT_FOUND_CODE
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _matching_open_order(response: Mapping[str, Any] | None, client_order_id: str) -> Mapping[str, Any] | None:
        if not isinstance(response, Mapping) or response.get("ok") is not True:
            return None
        rows = response.get("data")
        if not isinstance(rows, list):
            return None
        for row in rows:
            if isinstance(row, Mapping) and row.get("clientOrderId") == client_order_id:
                return row
        return None

    def _public_price_response(self, symbol: str) -> Mapping[str, Any]:
        last: Mapping[str, Any] = {"ok": False, "error": "public_read_not_attempted"}
        for attempt in range(1, self._public_read_retry_attempts + 1):
            public_get = getattr(self.client, "public_get", None)
            if callable(public_get):
                last = public_get("/fapi/v1/ticker/price", {"symbol": symbol})
            else:
                last = self.client._request(
                    "GET", self.client.public_base_url,
                    "/fapi/v1/ticker/price", {"symbol": symbol}, False)
            if isinstance(last, Mapping) and last.get("ok") is True:
                return last
            if attempt < self._public_read_retry_attempts:
                time.sleep(self._public_read_retry_delay_seconds * attempt)
        return last

    def lookup_order_by_client_id(self, symbol: str, client_order_id: str) -> dict[str, Any]:
        symbol = str(symbol or "").strip().upper()
        client_order_id = str(client_order_id or "").strip()
        if not symbol or not client_order_id:
            raise ValueError("lookup_symbol_and_client_order_id_required")

        terminal = self._terminal_read(symbol, client_order_id)
        if isinstance(terminal, Mapping) and terminal.get("ok") is True:
            order = terminal.get("data")
            if isinstance(order, Mapping) and order.get("clientOrderId") == client_order_id:
                return ClientIdLookup(LookupStatus.FOUND, symbol, client_order_id, order, "terminal_order_query").as_dict()
            return ClientIdLookup(
                LookupStatus.UNKNOWN, symbol, client_order_id, source="terminal_order_query", reason="terminal_read_malformed"
            ).as_dict()
        if terminal is None:
            # A missing terminal-read capability is not a negative exchange
            # result.  We can still use the open snapshot as a best-effort
            # fallback when a client exposes that primitive.
            open_response = self._open_read(symbol)
            if not isinstance(open_response, Mapping) or open_response.get("ok") is not True:
                return ClientIdLookup(LookupStatus.UNKNOWN, symbol, client_order_id, source="open_orders", reason="open_read_failed").as_dict()
            found = self._matching_open_order(open_response, client_order_id)
            if found is not None:
                return ClientIdLookup(LookupStatus.FOUND, symbol, client_order_id, found, "open_orders").as_dict()
            return ClientIdLookup(LookupStatus.NOT_FOUND, symbol, client_order_id, source="open_orders").as_dict()
        if not self._explicit_not_found(terminal):
            return ClientIdLookup(LookupStatus.UNKNOWN, symbol, client_order_id, source="terminal_order_query", reason="terminal_read_failed").as_dict()

        # A terminal  -2013 is a valid negative result, but query the active
        # order set once to catch endpoint lag/race and to prove the exact ID.
        open_response = self._open_read(symbol)
        if not isinstance(open_response, Mapping) or open_response.get("ok") is not True:
            return ClientIdLookup(LookupStatus.UNKNOWN, symbol, client_order_id, source="open_orders", reason="open_read_failed").as_dict()
        found = self._matching_open_order(open_response, client_order_id)
        if found is not None:
            return ClientIdLookup(LookupStatus.FOUND, symbol, client_order_id, found, "open_orders").as_dict()
        return ClientIdLookup(LookupStatus.NOT_FOUND, symbol, client_order_id, source="terminal_then_open_orders").as_dict()

    # Short alias for reconciliation callers and hidden compatibility users.
    lookup_by_client_id = lookup_order_by_client_id

    def submit_entry(self, execution_request: Mapping[str, Any]) -> Mapping[str, Any]:
        request = _request_from(execution_request, field="execution_request")
        submit = getattr(self.client, "submit_order", None)
        if not callable(submit):
            raise TypeError("binance_client_submit_order_required")
        # Exactly one transport call.  Retry/reconciliation belongs to the
        # caller and must use lookup_order_by_client_id before any new attempt.
        return submit(request)

    def submit_protection(self, execution_request: Mapping[str, Any]) -> Mapping[str, Any]:
        request = _request_from(execution_request, field="execution_request")
        if self._protection_submitter is not None:
            return self._protection_submitter(request)
        submit = getattr(self.client, "submit_algo_order", None)
        if not callable(submit):
            raise TypeError("protection_submitter_required")
        # CPC uses the canonical order vocabulary internally. Binance's Algo
        # endpoint names the same immutable fields triggerPrice/clientAlgoId.
        # Translate only at the transport boundary; do not reprice or resize.
        payload = dict(request)
        payload["triggerPrice"] = payload.pop("stopPrice")
        payload["clientAlgoId"] = payload.pop("newClientOrderId")
        payload.setdefault("positionSide", "BOTH")
        for flag in ("reduceOnly", "closePosition"):
            if isinstance(payload.get(flag), bool):
                payload[flag] = "true" if payload[flag] else "false"
        return submit(payload)

    def lookup_protection_by_client_id(self, symbol: str, client_order_id: str) -> dict[str, Any]:
        symbol = str(symbol or "").strip().upper()
        client_order_id = str(client_order_id or "").strip()
        if not symbol or not client_order_id:
            raise ValueError("lookup_symbol_and_client_order_id_required")
        read = getattr(self.client, "open_algo_orders", None)
        if not callable(read):
            return ClientIdLookup(LookupStatus.UNKNOWN, symbol, client_order_id,
                                  source="open_algo_orders", reason="algo_read_unavailable").as_dict()
        response = read(symbol)
        if not isinstance(response, Mapping) or response.get("ok") is not True:
            return ClientIdLookup(LookupStatus.UNKNOWN, symbol, client_order_id,
                                  source="open_algo_orders", reason="algo_read_failed").as_dict()
        rows = response.get("data")
        if not isinstance(rows, list):
            return ClientIdLookup(LookupStatus.UNKNOWN, symbol, client_order_id,
                                  source="open_algo_orders", reason="algo_read_malformed").as_dict()
        for row in rows:
            if isinstance(row, Mapping) and str(
                    row.get("clientAlgoId") or row.get("clientOrderId") or "") == client_order_id:
                return ClientIdLookup(LookupStatus.FOUND, symbol, client_order_id, row,
                                      "open_algo_orders").as_dict()
        return ClientIdLookup(LookupStatus.NOT_FOUND, symbol, client_order_id,
                              source="open_algo_orders").as_dict()

    def cancel_protection_by_client_id(self, symbol: str, client_order_id: str) -> dict[str, Any]:
        """Cancel only one exact CPC protection identity, with read-before-write."""
        lookup = self.lookup_protection_by_client_id(symbol, client_order_id)
        if lookup.get("status") == LookupStatus.NOT_FOUND.value:
            return {"status": "ALREADY_ABSENT", "symbol": symbol,
                    "client_order_id": client_order_id, "lookup": lookup}
        if lookup.get("status") != LookupStatus.FOUND.value:
            return {"status": "OUTCOME_UNKNOWN", "symbol": symbol,
                    "client_order_id": client_order_id, "lookup": lookup}
        cancel = getattr(self.client, "cancel_algo_order", None)
        if not callable(cancel):
            return {"status": "OUTCOME_UNKNOWN", "symbol": symbol,
                    "client_order_id": client_order_id,
                    "reason": "cancel_algo_order_unavailable"}
        response = cancel(symbol=symbol, client_algo_id=client_order_id)
        if not isinstance(response, Mapping) or response.get("ok") is not True:
            return {"status": "OUTCOME_UNKNOWN", "symbol": symbol,
                    "client_order_id": client_order_id, "response": response}
        return {"status": "CANCELLED", "symbol": symbol,
                "client_order_id": client_order_id, "response": response}

    def reconcile_ioc(
        self, execution_request: Mapping[str, Any], submit_response: Mapping[str, Any]
    ) -> dict[str, Any]:
        outcome = classify_ioc_outcome(execution_request, submit_response)
        if not outcome.get("is_ioc") or outcome.get("terminal"):
            return outcome
        request = _request_from(execution_request, field="execution_request")
        symbol = _request_symbol(request)
        client_order_id = _request_order_id(request)
        lookup = self.lookup_order_by_client_id(symbol, client_order_id)
        result = {**outcome, "lookup": lookup, "reconciliation_source": "client_id_lookup"}
        order = lookup.get("order") if lookup.get("status") == LookupStatus.FOUND.value else None
        if isinstance(order, Mapping):
            ack = {"ok": True, "data": order}
            reconciled = classify_ioc_outcome(request, ack)
            result.update(reconciled)
            result["lookup"] = lookup
        elif lookup.get("status") == LookupStatus.UNKNOWN.value:
            result["classification"] = "ioc_reconciliation_unknown"
            result["reconciliation_required"] = True
            result["protection_required"] = True
        else:
            result["classification"] = "ioc_client_id_not_found"
            result["reconciliation_required"] = False
        return result

    reconcile_entry = reconcile_ioc

    @staticmethod
    def _require_ok(response: Any, label: str, expected: type) -> Any:
        if not isinstance(response, Mapping) or response.get("ok") is not True:
            raise RuntimeError(f"{label}_read_failed")
        data = response.get("data")
        if not isinstance(data, expected):
            raise RuntimeError(f"{label}_response_invalid")
        return data

    def capture_candidate_evidence(self, symbol: str, *, observed_at_ms: int | None = None) -> dict[str, Any]:
        """Capture current public/Demo quote, account fee and Demo filters."""
        symbol = str(symbol or "").strip().upper()
        if not symbol or isinstance(observed_at_ms, bool) or (
                observed_at_ms is not None and not isinstance(observed_at_ms, int)):
            raise ValueError("symbol_and_observed_at_ms_required")
        # These reads are independent evidence. Parallelism reduces decision
        # latency without changing any exchange-write ordering.
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="cpc-evidence") as pool:
            pending = {
                "fee": pool.submit(self.client.signed_get, "/fapi/v1/commissionRate", {"symbol": symbol}),
                "public": pool.submit(self._public_price_response, symbol),
                "book": pool.submit(self.client.signed_get, "/fapi/v1/ticker/bookTicker", {"symbol": symbol}),
                # Request only the candidate symbol. The unfiltered response
                # contains the full Demo universe and materially extends the
                # immutable entry-zone latency without adding evidence.
                "rules": pool.submit(self.capture_symbol_rules, symbol),
            }
            responses = {name: future.result() for name, future in pending.items()}
        fee = self._require_ok(responses["fee"], "account_commission", dict)
        public = self._require_ok(responses["public"], "public_price", dict)
        book = self._require_ok(responses["book"], "demo_book", dict)
        observed_at_ms = observed_at_ms or self._clock_ms()
        rules = dict(responses["rules"])
        quote = {"ok": True, "symbol": symbol, "execution_environment": "binance_futures_demo",
                 "public_environment": "binance_usdm_public", "public_price": public.get("price"),
                 "best_bid": book.get("bidPrice"), "best_ask": book.get("askPrice"),
                 "public_observed_at_ms": observed_at_ms, "demo_observed_at_ms": observed_at_ms,
                 "observed_at_ms": observed_at_ms}
        if any(_decimal(quote.get(name)) <= 0 for name in ("public_price", "best_bid", "best_ask")):
            raise RuntimeError("candidate_quote_invalid")
        rate_raw = fee.get("takerCommissionRate")
        try:
            rate = Decimal(str(rate_raw))
        except (InvalidOperation, TypeError, ValueError):
            raise RuntimeError("candidate_commission_invalid") from None
        if not rate.is_finite() or rate < 0:
            raise RuntimeError("candidate_commission_invalid")
        commission = {"execution_environment": "binance_futures_demo", "symbol": symbol,
                      "taker_rate": str(rate),
                      "observed_at_ms": observed_at_ms,
                      "source_ref": f"demo-account-commission:{symbol}:{observed_at_ms}"}
        return {"quote": quote, "commission": commission, "rules": rules}

    def capture_candidate_static_evidence(
        self, symbol: str, *, observed_at_ms: int | None = None,
    ) -> dict[str, Any]:
        """Capture fee and symbol rules without a redundant hot-path quote."""
        symbol = str(symbol or "").strip().upper()
        if not symbol or isinstance(observed_at_ms, bool) or (
                observed_at_ms is not None and not isinstance(observed_at_ms, int)):
            raise ValueError("symbol_and_observed_at_ms_required")
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cpc-static-evidence") as pool:
            commission_future = pool.submit(
                self._capture_commission, symbol, observed_at_ms=observed_at_ms,
                label="candidate_commission")
            rules_future = pool.submit(self.capture_symbol_rules, symbol)
            commission = commission_future.result()
            rules = rules_future.result()
        return {
            "commission": commission,
            "rules": dict(rules),
        }

    def _capture_commission(
        self, symbol: str, *, observed_at_ms: int | None, label: str,
    ) -> dict[str, Any]:
        """Read a symbol fee with a short, timestamp-preserving cache.

        The cached object retains its original observation time, so the
        runtime's independent 60-second age contract remains authoritative.
        Explicit test/replay timestamps bypass the cache.
        """
        use_cache = observed_at_ms is None
        now_mono = self._monotonic_ms()
        if use_cache:
            with self._commission_cache_lock:
                cached = self._commission_cache.get(symbol)
                if cached is not None and 0 <= now_mono - cached[0] <= self._commission_cache_ttl_ms:
                    return dict(cached[1])
        fee = self._require_ok(
            self.client.signed_get("/fapi/v1/commissionRate", {"symbol": symbol}),
            "account_commission", dict)
        captured_at_ms = observed_at_ms or self._clock_ms()
        try:
            rate = Decimal(str(fee.get("takerCommissionRate")))
        except (InvalidOperation, TypeError, ValueError):
            raise RuntimeError(f"{label}_invalid") from None
        if not rate.is_finite() or rate < 0:
            raise RuntimeError(f"{label}_invalid")
        value = {"execution_environment": "binance_futures_demo", "symbol": symbol,
                 "taker_rate": str(rate), "observed_at_ms": captured_at_ms,
                 "source_ref": f"demo-account-commission:{symbol}:{captured_at_ms}"}
        if use_cache:
            with self._commission_cache_lock:
                self._commission_cache[symbol] = (now_mono, dict(value))
        return value

    def _demo_exchange_rows(self) -> dict[str, Mapping[str, Any]]:
        """Read the Demo execution universe once per short-lived gateway."""
        now_mono = self._monotonic_ms()
        with self._demo_exchange_info_cache_lock:
            cached = self._demo_exchange_info_cache
            if cached is not None and 0 <= now_mono - cached[0] <= self._rules_cache_ttl_ms:
                return dict(cached[1])
            response = self.client.signed_get("/fapi/v1/exchangeInfo", {})
            if not isinstance(response, Mapping) or response.get("ok") is not True:
                raise RuntimeError("demo_exchange_info_read_failed")
            exchange = self._require_ok(response, "demo_exchange_info", dict)
            rows = {
                str(item.get("symbol")): item
                for item in exchange.get("symbols", ())
                if isinstance(item, Mapping) and isinstance(item.get("symbol"), str)
            }
            if not rows:
                raise RuntimeError("demo_exchange_info_response_invalid")
            self._demo_exchange_info_cache = (now_mono, rows)
            return dict(rows)

    def capture_symbol_rules(self, symbol: str) -> dict[str, Any]:
        """Return bounded Demo symbol rules, using only a short cold-path cache."""
        symbol = str(symbol or "").strip().upper()
        if not symbol:
            raise ValueError("symbol_required")
        now_mono = self._monotonic_ms()
        with self._rules_cache_lock:
            cached = self._rules_cache.get(symbol)
            if cached is not None and 0 <= now_mono - cached[0] <= self._rules_cache_ttl_ms:
                return dict(cached[1])
        row = self._demo_exchange_rows().get(symbol)
        if not isinstance(row, Mapping):
            raise DemoSymbolUnavailableError(
                "not_listed_in_demo_execution_universe")
        if (row.get("status") != "TRADING"
                or row.get("contractType") != "PERPETUAL"
                or row.get("quoteAsset") != "USDT"):
            raise DemoSymbolUnavailableError(
                "not_tradeable_in_demo_execution_universe")
        filters = {item.get("filterType"): item for item in row.get("filters", ())
                   if isinstance(item, Mapping)}
        lot, price = filters.get("LOT_SIZE") or {}, filters.get("PRICE_FILTER") or {}
        notional = filters.get("MIN_NOTIONAL") or filters.get("NOTIONAL") or {}
        rules = {"symbol": symbol, "step_size": lot.get("stepSize"),
                 "min_qty": lot.get("minQty"), "max_qty": lot.get("maxQty"),
                 "tick_size": price.get("tickSize"),
                 "min_notional": notional.get("notional") or notional.get("minNotional")}
        if any(_decimal(rules.get(name)) <= 0 for name in
               ("step_size", "min_qty", "max_qty", "tick_size", "min_notional")):
            raise RuntimeError("demo_exchange_rules_invalid")
        with self._rules_cache_lock:
            self._rules_cache[symbol] = (now_mono, dict(rules))
        return rules

    def capture_execution_quote(self, symbol: str, *, observed_at_ms: int | None = None) -> dict[str, Any]:
        """Capture only the prices needed by the final execution plan.

        Candidate evidence also reads account commission and exchange filters.
        Reusing its quote after the independent final account guard can exceed
        the strict quote-age limit. This bounded refresh performs no write and
        deliberately does not refresh the immutable intent or its expiry.
        """
        symbol = str(symbol or "").strip().upper()
        if not symbol or isinstance(observed_at_ms, bool) or (
                observed_at_ms is not None and not isinstance(observed_at_ms, int)):
            raise ValueError("symbol_and_observed_at_ms_required")
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cpc-execution-quote") as pool:
            public_future = pool.submit(self._public_price_response, symbol)
            book_future = pool.submit(
                self.client.signed_get, "/fapi/v1/ticker/bookTicker", {"symbol": symbol})
            public_response, book_response = public_future.result(), book_future.result()
        public = self._require_ok(public_response, "public_price", dict)
        book = self._require_ok(book_response, "demo_book", dict)
        observed_at_ms = observed_at_ms or self._clock_ms()
        quote = {"ok": True, "symbol": symbol,
                 "execution_environment": "binance_futures_demo",
                 "public_environment": "binance_usdm_public",
                 "public_price": public.get("price"),
                 "best_bid": book.get("bidPrice"), "best_ask": book.get("askPrice"),
                 "public_observed_at_ms": observed_at_ms,
                 "demo_observed_at_ms": observed_at_ms,
                 "observed_at_ms": observed_at_ms}
        if any(_decimal(quote.get(name)) <= 0 for name in
               ("public_price", "best_bid", "best_ask")):
            raise RuntimeError("execution_quote_invalid")
        return quote

    def capture_execution_commission(
        self, symbol: str, *, observed_at_ms: int | None = None,
    ) -> dict[str, Any]:
        """Refresh the account taker rate immediately before one intent.

        Portfolio candidates share a parallel evidence batch, but ordered
        submit/protection work can outlive the commission-age contract for a
        later candidate.  This bounded read renews only exchange-cost evidence;
        it does not renew the immutable snapshot, candidate, or intent TTL.
        """
        symbol = str(symbol or "").strip().upper()
        if not symbol or isinstance(observed_at_ms, bool) or (
                observed_at_ms is not None and not isinstance(observed_at_ms, int)):
            raise ValueError("symbol_and_observed_at_ms_required")
        return self._capture_commission(
            symbol, observed_at_ms=observed_at_ms, label="execution_commission")

    def final_guard(self, *, intent_id: str, observed_at_ms: int | None = None) -> dict[str, Any]:
        """Fail closed unless the Demo account is flat, empty and one-way."""
        with ThreadPoolExecutor(max_workers=5, thread_name_prefix="cpc-guard") as pool:
            pending = {
                "positions": pool.submit(self.client.position_risk),
                "orders": pool.submit(self.client.open_orders),
                "algos": pool.submit(self.client.open_algo_orders),
                "account": pool.submit(
                    self.client.signed_get, "/fapi/v1/multiAssetsMargin"),
                "mode": pool.submit(self.client.signed_get, "/fapi/v1/positionSide/dual"),
            }
            responses = {name: future.result() for name, future in pending.items()}
        positions = self._require_ok(responses["positions"], "position_risk", list)
        orders = self._require_ok(responses["orders"], "open_orders", list)
        algos = self._require_ok(responses["algos"], "open_algo_orders", list)
        account = self._require_ok(responses["account"], "account", dict)
        mode = self._require_ok(responses["mode"], "position_mode", dict)
        observed_at_ms = observed_at_ms or self._clock_ms()
        nonzero = [row for row in positions if isinstance(row, Mapping)
                   and _decimal(row.get("positionAmt")) != 0]
        reasons = []
        if nonzero: reasons.append("account_has_open_position")
        if orders: reasons.append("account_has_open_order")
        if algos: reasons.append("account_has_open_algo_order")
        if bool(account.get("multiAssetsMargin")): reasons.append("multi_asset_margin_enabled")
        if bool(mode.get("dualSidePosition")): reasons.append("hedge_mode_enabled")
        evidence = {"intent_id": intent_id, "environment": "binance_futures_demo",
                    "observed_at_ms": observed_at_ms, "position_count": len(nonzero),
                    "open_order_count": len(orders), "open_algo_count": len(algos),
                    "multi_assets_margin": bool(account.get("multiAssetsMargin")),
                    "position_mode": "HEDGE" if mode.get("dualSidePosition") else "ONE_WAY"}
        evidence["reference"] = "cpc-final-guard:" + hashlib.sha256(
            json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        evidence.update(status="REJECTED" if reasons else "ALLOWED", reasons=reasons)
        return evidence

    def portfolio_guard(
        self, *, intent_id: str, owned_positions: list[Mapping[str, Any]],
        observed_at_ms: int | None = None,
    ) -> dict[str, Any]:
        """V2 guard: permit only exact CPC-owned and protected exposure."""
        with ThreadPoolExecutor(max_workers=5, thread_name_prefix="cpc-portfolio-guard") as pool:
            pending = {
                "positions": pool.submit(self.client.position_risk),
                "orders": pool.submit(self.client.open_orders),
                "algos": pool.submit(self.client.open_algo_orders),
                "account": pool.submit(
                    self.client.signed_get, "/fapi/v1/multiAssetsMargin"),
                "mode": pool.submit(self.client.signed_get, "/fapi/v1/positionSide/dual"),
            }
            responses = {name: future.result() for name, future in pending.items()}
        return evaluate_portfolio_guard(
            intent_id=intent_id, observed_at_ms=observed_at_ms or self._clock_ms(),
            exchange_positions=self._require_ok(responses["positions"], "position_risk", list),
            exchange_orders=self._require_ok(responses["orders"], "open_orders", list),
            exchange_algos=self._require_ok(responses["algos"], "open_algo_orders", list),
            account=self._require_ok(responses["account"], "account", dict),
            position_mode=self._require_ok(responses["mode"], "position_mode", dict),
            owned_positions=owned_positions)

    def prepare_symbol_settings(self, *, symbol: str, margin_type: str,
                                leverage: int) -> dict[str, Any]:
        if margin_type != "ISOLATED" or isinstance(leverage, bool) or not 1 <= leverage <= 20:
            return {"status": "REJECTED", "reason": "symbol_settings_policy_invalid"}
        margin = self.client.set_margin_type(symbol, margin_type)
        lev = self.client.set_leverage(symbol, leverage)
        margin_data = margin.get("data") if isinstance(margin, Mapping) else None
        margin_accepted = bool(
            isinstance(margin, Mapping)
            and (margin.get("ok") is True
                 or (isinstance(margin_data, Mapping) and margin_data.get("code") == -4046))
        )
        if not margin_accepted:
            return {"status": "REJECTED", "reason": "margin_type_write_failed"}
        if not isinstance(lev, Mapping) or lev.get("ok") is not True:
            return {"status": "REJECTED", "reason": "leverage_write_failed"}
        rows = self._require_ok(self.client.position_risk(symbol), "position_risk", list)
        row = next((item for item in rows if isinstance(item, Mapping)
                    and item.get("symbol") == symbol), None)
        if isinstance(row, Mapping):
            if (str(row.get("marginType", "")).lower() != "isolated"
                    or int(row.get("leverage") or 0) != leverage):
                return {"status": "REJECTED", "reason": "symbol_settings_not_verified"}
            verification_source = "position_risk_readback"
        else:
            # Binance Futures Demo can omit a completely flat symbol from
            # positionRisk even immediately after accepting both settings.
            # The existing V4 symbol-settings path treats those write ACKs as
            # cycle-local proof pending periodic exchange read-back.
            verification_source = "successful_write_ack_pending_position_risk_convergence"
        if isinstance(row, Mapping) and row.get("symbol") != symbol:
            return {"status": "REJECTED", "reason": "symbol_settings_not_verified"}
        return {"status": "VERIFIED", "symbol": symbol,
                "margin_type": margin_type, "leverage": leverage,
                "verification_source": verification_source}

    def open_position(self, symbol: str) -> Mapping[str, Any] | None:
        rows = self._require_ok(self.client.position_risk(symbol), "position_risk", list)
        return next((row for row in rows if isinstance(row, Mapping)
                     and row.get("symbol") == symbol and _decimal(row.get("positionAmt")) != 0), None)

    def mark_price(self, symbol: str) -> Any:
        row = self._require_ok(
            self.client.signed_get("/fapi/v1/premiumIndex", {"symbol": symbol}),
            "mark_price", dict)
        return row.get("markPrice")


def build_cpc_v4_gateway(
    settings: Mapping[str, Any],
    *,
    client: Any | None = None,
    client_factory: Callable[[Mapping[str, Any]], Any] | None = None,
    **kwargs: Any,
) -> CpcV4Gateway:
    """Explicit production-wrapper factory, pinned to Binance Demo."""
    return CpcV4Gateway.from_settings(settings, client=client, client_factory=client_factory, **kwargs)


__all__ = [
    "CpcV4Gateway",
    "CpcV4GatewayProtocol",
    "ClientIdLookup",
    "DEMO_HOSTNAME",
    "DemoEndpointError",
    "ExchangeGateway",
    "LookupStatus",
    "build_cpc_v4_gateway",
    "classify_ioc_outcome",
    "classify_ioc_submit_response",
    "require_demo_base_url",
]
