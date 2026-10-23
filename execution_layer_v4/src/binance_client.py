from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


class BinanceClient:
    def __init__(self, settings: dict[str, Any]):
        self.settings = settings
        self.base_url = str(settings.get("base_url") or "https://demo-fapi.binance.com").rstrip("/")
        self.public_base_url = str(settings.get("public_base_url") or "https://fapi.binance.com").rstrip("/")
        self.recv_window = int(settings.get("recv_window", 5000))
        self.env_file = settings.get("env_file")
        self.runtime_dir = Path(settings.get("runtime_dir") or Path(__file__).resolve().parents[1] / "runtime")
        read_retry = settings.get("private_read_retry") if isinstance(settings.get("private_read_retry"), dict) else {}
        get_retry = settings.get("private_get_retry") if isinstance(settings.get("private_get_retry"), dict) else {}
        self.private_get_retry_attempts = int(get_retry.get("attempts") or read_retry.get("attempts") or 3)
        self.private_get_retry_delay = float(get_retry.get("delay_seconds") or read_retry.get("delay_seconds") or 0.35)
        self.private_get_retry_statuses = {
            int(value)
            for value in (
                get_retry.get("http_statuses")
                or read_retry.get("http_statuses")
                or [403, 408, 425, 429, 500, 502, 503, 504]
            )
        }
        self.api_key = None
        self.api_secret = None
        self._load_env()

    def _load_env(self) -> None:
        if self.env_file and Path(self.env_file).exists():
            for line in Path(self.env_file).read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        self.api_key = os.environ.get("BINANCE_FUTURES_API_KEY") or os.environ.get("BINANCE_API_KEY")
        self.api_secret = os.environ.get("BINANCE_FUTURES_API_SECRET") or os.environ.get("BINANCE_API_SECRET")

    def has_credentials(self) -> bool:
        return bool(self.api_key and self.api_secret)

    def _utc_now_ms(self) -> int:
        return int(time.time() * 1000)

    def _safe_float(self, value: Any, default: float = 0.0) -> float:
        try:
            return float(value)
        except Exception:
            return default

    def _write_safety_cfg(self) -> dict[str, Any]:
        cfg = self.settings.get("exchange_write_safety")
        return cfg if isinstance(cfg, dict) else {}

    def _append_write_event(self, event: dict[str, Any]) -> None:
        try:
            self.runtime_dir.mkdir(parents=True, exist_ok=True)
            row = {
                "schema_version": "execution_v4_exchange_write_event_v1",
                "source_layer": "execution_layer_v4",
                "producer": "execution_layer_v4/src/binance_client.py",
                "created_at_ms": self._utc_now_ms(),
                **event,
            }
            path = self.runtime_dir / "exchange_write_events.jsonl"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
        except Exception:
            pass

    def _blocked_write(self, path: str, params: dict[str, Any], reason: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        res = {
            "ok": False,
            "http_status": None,
            "error": {
                "code": "EXCHANGE_WRITE_SAFETY_BLOCK",
                "msg": reason,
                "details": details or {},
            },
            "write_safety_blocked": True,
        }
        self._append_write_event({
            "method": "BLOCK",
            "path": path,
            "params": params,
            "ok": False,
            "reason": reason,
            "details": details or {},
        })
        return res

    def _log_signed_write(self, method: str, path: str, params: dict[str, Any] | None, response: dict[str, Any]) -> None:
        payload = dict(params or {})
        self._append_write_event({
            "method": method.upper(),
            "path": path,
            "params": payload,
            "ok": bool(response.get("ok")),
            "http_status": response.get("http_status"),
            "error": response.get("error"),
            "response_data": response.get("data"),
        })

    def _request(self, method: str, base: str, path: str, params: dict[str, Any] | None = None, signed: bool = False) -> dict[str, Any]:
        params = {k: v for k, v in (params or {}).items() if v is not None}
        headers = {"User-Agent": "execution-layer-v4/1.0"}
        if signed:
            if not self.has_credentials():
                return {"ok": False, "http_status": None, "error": "missing_binance_api_credentials"}
            params.setdefault("recvWindow", self.recv_window)
            params["timestamp"] = int(time.time() * 1000)
            query = urllib.parse.urlencode(params, doseq=True)
            signature = hmac.new(str(self.api_secret).encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
            query = query + "&signature=" + signature
            headers["X-MBX-APIKEY"] = str(self.api_key)
        else:
            query = urllib.parse.urlencode(params, doseq=True)
        url = base + path + (("?" + query) if query else "")
        req = urllib.request.Request(url, method=method.upper(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = resp.read().decode("utf-8")
                return {"ok": True, "http_status": resp.status, "data": json.loads(body) if body else None}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                payload = {"raw": body}
            return {"ok": False, "http_status": exc.code, "error": payload}
        except Exception as exc:
            return {"ok": False, "http_status": None, "error": str(exc)}

    def public_get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("GET", self.public_base_url, path, params=params, signed=False)

    def signed_get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        attempts = max(1, self.private_get_retry_attempts)
        last: dict[str, Any] = {}
        errors: list[Any] = []
        for attempt in range(1, attempts + 1):
            last = self._request("GET", self.base_url, path, params=params, signed=True)
            if last.get("ok"):
                if attempt > 1:
                    last = dict(last)
                    last["retry_recovered"] = True
                    last["retry_attempt"] = attempt
                    last["retry_attempts"] = attempts
                return last

            errors.append({
                "http_status": last.get("http_status"),
                "error": last.get("error"),
            })
            status = last.get("http_status")
            if status not in self.private_get_retry_statuses or attempt >= attempts:
                break
            time.sleep(max(0.0, self.private_get_retry_delay))

        if isinstance(last, dict) and attempts > 1:
            last = dict(last)
            last["retry_attempts"] = attempts
            last["retry_errors"] = errors[-3:]
        return last

    def signed_post(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self._request("POST", self.base_url, path, params=params, signed=True)
        self._log_signed_write("POST", path, params, response)
        return response

    def signed_delete(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self._request("DELETE", self.base_url, path, params=params, signed=True)
        self._log_signed_write("DELETE", path, params, response)
        return response

    def account(self) -> dict[str, Any]:
        return self.signed_get("/fapi/v2/account")

    def position_risk(self, symbol: str | None = None) -> dict[str, Any]:
        params = {"symbol": symbol} if symbol else None
        res = self.signed_get("/fapi/v3/positionRisk", params=params)
        if res.get("ok"):
            res["endpoint_version"] = "v3"
            return res
        err = res.get("error") if isinstance(res, dict) else None
        if isinstance(err, dict) and err.get("code") == -1109:
            fallback = self.signed_get("/fapi/v2/positionRisk", params=params)
            fallback["endpoint_version"] = "v2_fallback"
            fallback["primary_error"] = err
            return fallback
        res["endpoint_version"] = "v3"
        return res

    def open_orders(self, symbol: str | None = None) -> dict[str, Any]:
        params = {"symbol": symbol} if symbol else None
        return self.signed_get("/fapi/v1/openOrders", params=params)

    def open_algo_orders(self, symbol: str | None = None) -> dict[str, Any]:
        params = {"symbol": symbol} if symbol else None
        return self.signed_get("/fapi/v1/openAlgoOrders", params=params)

    def all_algo_orders(self, symbol: str, limit: int = 100) -> dict[str, Any]:
        return self.signed_get("/fapi/v1/allAlgoOrders", {"symbol": symbol, "limit": limit})

    def set_leverage(self, symbol: str, leverage: int) -> dict[str, Any]:
        return self.signed_post("/fapi/v1/leverage", {"symbol": symbol, "leverage": leverage})

    def set_margin_type(self, symbol: str, margin_type: str) -> dict[str, Any]:
        res = self.signed_post("/fapi/v1/marginType", {"symbol": symbol, "marginType": margin_type})
        err = res.get("error") if isinstance(res, dict) else None
        if not res.get("ok") and isinstance(err, dict) and err.get("code") == -4046:
            res["ok"] = True
            res["already_set"] = True
        return res

    def submit_order(self, params: dict[str, Any]) -> dict[str, Any]:
        return self.signed_post("/fapi/v1/order", params=params)

    def submit_algo_order(self, params: dict[str, Any]) -> dict[str, Any]:
        payload = dict(params)
        payload.setdefault("algoType", "CONDITIONAL")
        return self.signed_post("/fapi/v1/algoOrder", payload)

    def cancel_algo_order(self, symbol: str, algo_id: int | None = None, client_algo_id: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"symbol": symbol}
        if algo_id is not None:
            params["algoId"] = algo_id
        if client_algo_id:
            params["clientAlgoId"] = client_algo_id
        return self.signed_delete("/fapi/v1/algoOrder", params)

    def user_trades(self, symbol: str | None = None, limit: int = 100) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if symbol:
            params["symbol"] = symbol
        return self.signed_get("/fapi/v1/userTrades", params)

    def adjust_position_margin(self, symbol: str, amount: str, add: bool = True, position_side: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"symbol": symbol, "amount": amount, "type": 1 if add else 2}
        if position_side:
            params["positionSide"] = position_side
        if add:
            guard = self._position_margin_add_guard(symbol=symbol, amount=amount, params=params)
            if guard is not None:
                return guard
        return self.signed_post("/fapi/v1/positionMargin", params)

    def _position_margin_add_guard(self, symbol: str, amount: str, params: dict[str, Any]) -> dict[str, Any] | None:
        # Production invariant after the 2026-06-23 incident: isolated-margin adds must be explicitly enabled
        # and must prove fresh exchange state plus recent-history safety before any write leaves this client.
        cfg = self._write_safety_cfg()
        if not bool(cfg.get("position_margin_add_enabled", False)):
            return self._blocked_write(
                "/fapi/v1/positionMargin",
                params,
                "position_margin_add_disabled_by_exchange_write_safety",
                {"required_config": "exchange_write_safety.position_margin_add_enabled=true"},
            )

        max_wallet = self._safe_float(cfg.get("max_isolated_wallet_before_add_usdt"), 25.0)
        history_window_ms = int(self._safe_float(cfg.get("position_margin_add_history_window_seconds"), 3600) * 1000)
        max_recent_adds = int(self._safe_float(cfg.get("max_position_margin_adds_per_symbol_window"), 1))
        min_amount = self._safe_float(cfg.get("min_position_margin_add_amount_usdt"), 0.0)
        max_amount = self._safe_float(cfg.get("max_position_margin_add_amount_usdt"), 5.0)
        amount_f = self._safe_float(amount)
        symbol = symbol.upper()

        if amount_f < min_amount or amount_f > max_amount:
            return self._blocked_write(
                "/fapi/v1/positionMargin",
                params,
                "position_margin_add_amount_out_of_bounds",
                {"amount": amount, "min": min_amount, "max": max_amount},
            )

        risk = self.position_risk(symbol)
        if not risk.get("ok"):
            return self._blocked_write(
                "/fapi/v1/positionMargin",
                params,
                "position_margin_add_requires_fresh_position_risk",
                {"position_risk_error": risk.get("error"), "http_status": risk.get("http_status")},
            )
        rows = risk.get("data") if isinstance(risk.get("data"), list) else []
        open_rows = [row for row in rows if self._safe_float(row.get("positionAmt")) != 0.0]
        if not open_rows:
            return self._blocked_write("/fapi/v1/positionMargin", params, "position_margin_add_no_open_position")
        isolated_wallet = self._safe_float(open_rows[0].get("isolatedWallet"))
        if isolated_wallet >= max_wallet:
            return self._blocked_write(
                "/fapi/v1/positionMargin",
                params,
                "position_margin_add_existing_isolated_wallet_above_limit",
                {"isolatedWallet": isolated_wallet, "max_isolated_wallet_before_add_usdt": max_wallet},
            )

        history = self.position_margin_history(symbol, limit=100)
        if not history.get("ok"):
            return self._blocked_write(
                "/fapi/v1/positionMargin",
                params,
                "position_margin_add_requires_margin_history",
                {"history_error": history.get("error"), "http_status": history.get("http_status")},
            )
        now_ms = self._utc_now_ms()
        recent_adds = [
            row for row in (history.get("data") if isinstance(history.get("data"), list) else [])
            if row.get("type") == 1
            and str(row.get("deltaType") or "").upper() == "USER_ADJUST"
            and now_ms - int(self._safe_float(row.get("time"))) <= history_window_ms
        ]
        if len(recent_adds) >= max_recent_adds:
            return self._blocked_write(
                "/fapi/v1/positionMargin",
                params,
                "position_margin_add_recent_history_limit",
                {"recent_add_count": len(recent_adds), "max_recent_adds": max_recent_adds, "window_ms": history_window_ms},
            )
        return None

    def position_margin_history(self, symbol: str | None = None, limit: int = 100) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if symbol:
            params["symbol"] = symbol
        return self.signed_get("/fapi/v1/positionMargin/history", params)
