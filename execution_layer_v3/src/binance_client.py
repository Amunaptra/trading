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

from .io_utils import atomic_write_json, read_json, utc_now


class BinanceClient:
    def __init__(self, settings: dict[str, Any]):
        self.base_url = settings["base_url"].rstrip("/")
        self.public_base_url = settings.get("public_base_url", self.base_url).rstrip("/")
        self.recv_window = int(settings.get("recv_window", 5000))
        self.env_file = settings.get("env_file")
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

    def _request(self, method: str, base: str, path: str, params: dict[str, Any] | None = None, signed: bool = False) -> dict[str, Any]:
        params = {k: v for k, v in (params or {}).items() if v is not None}
        headers = {"User-Agent": "execution-layer-v3/1.0"}
        if signed:
            if not self.api_key or not self.api_secret:
                raise RuntimeError("missing_binance_api_credentials")
            params.setdefault("recvWindow", self.recv_window)
            params["timestamp"] = int(time.time() * 1000)
            query = urllib.parse.urlencode(params, doseq=True)
            signature = hmac.new(self.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
            query = query + "&signature=" + signature
            headers["X-MBX-APIKEY"] = self.api_key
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
        return self._request("GET", self.base_url, path, params=params, signed=True)

    def signed_post(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("POST", self.base_url, path, params=params, signed=True)

    def submit_order(self, params: dict[str, Any]) -> dict[str, Any]:
        return self.signed_post("/fapi/v1/order", params=params)

    def set_leverage(self, symbol: str, leverage: int) -> dict[str, Any]:
        return self.signed_post("/fapi/v1/leverage", {"symbol": symbol, "leverage": leverage})

    def set_margin_type(self, symbol: str, margin_type: str) -> dict[str, Any]:
        return self.signed_post("/fapi/v1/marginType", {"symbol": symbol, "marginType": margin_type})

    def submit_algo_order(self, params: dict[str, Any]) -> dict[str, Any]:
        params = {k: v for k, v in params.items() if v is not None}
        if not self.api_key or not self.api_secret:
            raise RuntimeError("missing_binance_api_credentials")
        params.setdefault("recvWindow", self.recv_window)
        params["timestamp"] = int(time.time() * 1000)
        query = urllib.parse.urlencode(params, doseq=True)
        signature = hmac.new(self.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
        body = (query + "&signature=" + signature).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/fapi/v1/algoOrder",
            data=body,
            method="POST",
            headers={
                "X-MBX-APIKEY": self.api_key,
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "execution-layer-v3/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return {"ok": True, "http_status": resp.status, "data": json.loads(raw) if raw else None}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"raw": raw}
            return {"ok": False, "http_status": exc.code, "error": payload}
        except Exception as exc:
            return {"ok": False, "http_status": None, "error": str(exc)}

    def cancel_algo_order(self, symbol: str, algo_id: Any = None, client_algo_id: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"symbol": symbol}
        if algo_id:
            params["algoId"] = algo_id
        if client_algo_id:
            params["clientAlgoId"] = client_algo_id
        if not params.get("algoId") and not params.get("clientAlgoId"):
            return {"ok": False, "http_status": None, "error": "missing_algo_identifier"}
        params.setdefault("recvWindow", self.recv_window)
        params["timestamp"] = int(time.time() * 1000)
        query = urllib.parse.urlencode(params, doseq=True)
        signature = hmac.new(self.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
        url = self.base_url + "/fapi/v1/algoOrder?" + query + "&signature=" + signature
        req = urllib.request.Request(
            url,
            method="DELETE",
            headers={
                "X-MBX-APIKEY": self.api_key or "",
                "User-Agent": "execution-layer-v3/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return {"ok": True, "http_status": resp.status, "data": json.loads(raw) if raw else None}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"raw": raw}
            return {"ok": False, "http_status": exc.code, "error": payload}
        except Exception as exc:
            return {"ok": False, "http_status": None, "error": str(exc)}

    def exchange_info(self, cache_path: str, max_age_seconds: int) -> dict[str, Any]:
        path = Path(cache_path)
        cached = read_json(path, default=None)
        if isinstance(cached, dict) and path.exists():
            age = time.time() - path.stat().st_mtime
            if age <= max_age_seconds and cached.get("symbols"):
                return cached
        result = self.public_get("/fapi/v1/exchangeInfo")
        if not result.get("ok"):
            if isinstance(cached, dict):
                return cached
            raise RuntimeError(f"exchange_info_failed: {result}")
        data = result["data"]
        data["_v3_cached_at"] = utc_now()
        atomic_write_json(path, data)
        return data
