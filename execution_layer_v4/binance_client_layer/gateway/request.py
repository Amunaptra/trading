from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

from .error_classifier import classify_response
from .signer import BinanceCredentials, sign_params, timestamp_ms


def parse_body(body: str) -> Any:
    try:
        return json.loads(body) if body else None
    except Exception:
        return body


def public_request(base_url: str, method: str, path: str, params: dict | None = None, timeout: int = 10) -> dict:
    params = dict(params or {})
    qs = urllib.parse.urlencode(params)
    url = base_url.rstrip("/") + path + (("?" + qs) if qs else "")
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode()
            data = parse_body(body)
            return {
                "ok": True,
                "http_status": r.status,
                "class": classify_response(r.status, data),
                "data": data,
                "headers": dict(r.headers),
            }
    except Exception as e:
        body = ""
        if hasattr(e, "read"):
            try:
                body = e.read().decode()
            except Exception:
                pass
        data = parse_body(body)
        http_status = getattr(e, "code", None)
        return {
            "ok": False,
            "http_status": http_status,
            "class": classify_response(http_status, data, str(e)),
            "error": str(e),
            "data": data,
        }


def signed_request(
    base_url: str,
    credentials: BinanceCredentials,
    method: str,
    path: str,
    params: dict | None = None,
    timeout: int = 10,
) -> dict:
    params = dict(params or {})
    params["timestamp"] = timestamp_ms()
    params["recvWindow"] = credentials.recv_window
    qs, sig = sign_params(params, credentials.api_secret)

    if method.upper() in ("GET", "DELETE"):
        url = base_url.rstrip("/") + path + "?" + qs + "&signature=" + sig
        data = None
    else:
        url = base_url.rstrip("/") + path
        data = (qs + "&signature=" + sig).encode()

    req = urllib.request.Request(
        url,
        data=data,
        method=method.upper(),
        headers={"X-MBX-APIKEY": credentials.api_key},
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode()
            payload = parse_body(body)
            return {
                "ok": True,
                "http_status": r.status,
                "class": classify_response(r.status, payload),
                "data": payload,
                "headers": dict(r.headers),
            }
    except Exception as e:
        body = ""
        if hasattr(e, "read"):
            try:
                body = e.read().decode()
            except Exception:
                pass
        payload = parse_body(body)
        http_status = getattr(e, "code", None)
        return {
            "ok": False,
            "http_status": http_status,
            "class": classify_response(http_status, payload, str(e)),
            "error": str(e),
            "data": payload,
        }
