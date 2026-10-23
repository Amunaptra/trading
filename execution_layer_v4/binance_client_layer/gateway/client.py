from __future__ import annotations

import json
import time
from pathlib import Path

from .endpoint_registry import PUBLIC_ENDPOINTS, SIGNED_READ_ENDPOINTS, SIGNED_WRITE_ENDPOINTS
from .env_loader import load_v4_binance_env
from .request import public_request, signed_request
from .signer import BinanceCredentials


class BinanceGatewayClient:
    def __init__(self, root: Path):
        self.root = root
        env = load_v4_binance_env(root)
        self.base_url = (env.get("BINANCE_FUTURES_BASE_URL") or "https://demo-fapi.binance.com").rstrip("/")
        self.credentials = BinanceCredentials(
            api_key=env.get("BINANCE_FUTURES_API_KEY") or "",
            api_secret=env.get("BINANCE_FUTURES_API_SECRET") or "",
            recv_window=env.get("BINANCE_FUTURES_RECV_WINDOW") or "60000",
        )

    def public(self, name: str, params: dict | None = None, timeout: int = 10) -> dict:
        method, path = PUBLIC_ENDPOINTS[name]
        return public_request(self.base_url, method, path, params=params, timeout=timeout)

    def signed_read(self, name: str, params: dict | None = None, timeout: int = 10) -> dict:
        method, path = SIGNED_READ_ENDPOINTS[name]
        return signed_request(self.base_url, self.credentials, method, path, params=params, timeout=timeout)

    def account(self) -> dict:
        return self.signed_read("account_v2")

    def balance(self) -> dict:
        return self.signed_read("balance_v2")

    def position_risk(self, symbol: str | None = None) -> dict:
        return self.signed_read("position_risk_v2", {"symbol": symbol} if symbol else None)

    def open_orders(self, symbol: str | None = None) -> dict:
        return self.signed_read("open_orders", {"symbol": symbol} if symbol else None)

    def open_algo_orders(self, symbol: str | None = None) -> dict:
        return self.signed_read("open_algo_orders", {"symbol": symbol} if symbol else None)

    def signed_write(self, name: str, params: dict | None = None, timeout: int = 10) -> dict:
        method, path = SIGNED_WRITE_ENDPOINTS[name]
        response = signed_request(self.base_url, self.credentials, method, path, params=params, timeout=timeout)
        self._append_write_event(method, path, params, response, name)
        return response

    def _append_write_event(self, method: str, path: str, params: dict | None, response: dict, name: str) -> None:
        try:
            event_path = self.root / "runtime" / "exchange_write_events.jsonl"
            event_path.parent.mkdir(parents=True, exist_ok=True)
            row = {
                "schema_version": "execution_v4_exchange_write_event_v1",
                "source_layer": "execution_layer_v4",
                "producer": "execution_layer_v4/binance_client_layer/gateway/client.py",
                "created_at_ms": int(time.time() * 1000),
                "name": name,
                "method": method.upper(),
                "path": path,
                "params": dict(params or {}),
                "ok": bool(response.get("ok")),
                "http_status": response.get("http_status"),
                "error": response.get("error"),
                "response_data": response.get("data"),
            }
            with event_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
        except Exception:
            pass

    def set_margin_type(self, symbol: str, margin_type: str) -> dict:
        return self.signed_write("set_margin_type", {"symbol": symbol.upper(), "marginType": margin_type.upper()})

    def set_leverage(self, symbol: str, leverage: int) -> dict:
        return self.signed_write("set_leverage", {"symbol": symbol.upper(), "leverage": int(leverage)})
