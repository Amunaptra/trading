#!/usr/bin/env python3
import json
import time
import hmac
import hashlib
import urllib.parse
import urllib.request
from urllib.error import HTTPError
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path("/srv/ai-server/trading/execution_layer_v4")
ENV = ROOT / "secrets" / "binance_futures_trade.env"
RUNTIME = ROOT / "binance_client_layer" / "runtime"
HEALTH = RUNTIME / "binance_client_health.json"
EVENTS = RUNTIME / "binance_client_events.jsonl"

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def load_env(path: Path):
    env = {}
    if not path.exists():
        return env
    for raw in path.read_text(errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env

def classify_error(http_status=None, body=None, exc=None):
    body_s = body if isinstance(body, str) else ""
    body_l = body_s.lower()

    code = None
    msg = None
    try:
        d = json.loads(body_s)
        code = d.get("code")
        msg = d.get("msg")
    except Exception:
        pass

    if exc:
        return {
            "class": "NETWORK_OR_CLIENT_EXCEPTION",
            "code": None,
            "msg": str(exc),
        }

    if http_status == 200:
        return {"class": "SUCCESS", "code": code, "msg": msg}

    if http_status == 418:
        return {"class": "IP_BAN", "code": code, "msg": msg}

    if http_status == 429:
        return {"class": "RATE_LIMIT", "code": code, "msg": msg}

    if http_status == 408 or code == -1007 or "timeout waiting" in body_l:
        return {"class": "BACKEND_TIMEOUT_UNKNOWN", "code": code, "msg": msg}

    if http_status == 503:
        if "unknown" in body_l:
            return {"class": "SERVICE_UNAVAILABLE_EXECUTION_UNKNOWN", "code": code, "msg": msg}
        return {"class": "SERVICE_UNAVAILABLE_RETRYABLE", "code": code, "msg": msg}

    if code == -1109 or "invalid account" in body_l:
        return {"class": "DEMO_ACCOUNT_UNSUPPORTED_OR_INVALID_ACCOUNT", "code": code, "msg": msg}

    if http_status and 400 <= http_status < 500:
        return {"class": "CLIENT_ERROR", "code": code, "msg": msg}

    if http_status and http_status >= 500:
        return {"class": "SERVER_ERROR_RETRYABLE", "code": code, "msg": msg}

    return {"class": "UNKNOWN_ERROR", "code": code, "msg": msg}

def public_get(base_url, path, params=None, timeout=6):
    qs = urllib.parse.urlencode(params or {})
    url = base_url + path + (("?" + qs) if qs else "")
    t0 = time.time()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = r.read().decode(errors="ignore")
            elapsed = round((time.time() - t0) * 1000, 3)
            return {
                "ok": True,
                "http_status": r.status,
                "elapsed_ms": elapsed,
                "body_sample": body[:300],
                "error_class": "SUCCESS",
            }
    except HTTPError as e:
        body = e.read().decode(errors="ignore")
        elapsed = round((time.time() - t0) * 1000, 3)
        cls = classify_error(e.code, body)
        return {
            "ok": False,
            "http_status": e.code,
            "elapsed_ms": elapsed,
            "body_sample": body[:500],
            "error_class": cls["class"],
            "error": cls,
        }
    except Exception as e:
        elapsed = round((time.time() - t0) * 1000, 3)
        cls = classify_error(exc=e)
        return {
            "ok": False,
            "http_status": None,
            "elapsed_ms": elapsed,
            "body_sample": str(e)[:500],
            "error_class": cls["class"],
            "error": cls,
        }

def signed_get(base_url, api_key, api_secret, path, params=None, recv_window=10000, timeout=6):
    params = dict(params or {})
    params["timestamp"] = int(time.time() * 1000)
    params["recvWindow"] = recv_window
    qs = urllib.parse.urlencode(params)
    sig = hmac.new(api_secret.encode(), qs.encode(), hashlib.sha256).hexdigest()
    url = f"{base_url}{path}?{qs}&signature={sig}"
    req = urllib.request.Request(url, headers={"X-MBX-APIKEY": api_key})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode(errors="ignore")
            elapsed = round((time.time() - t0) * 1000, 3)
            headers = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-mbx")}
            return {
                "ok": True,
                "http_status": r.status,
                "elapsed_ms": elapsed,
                "headers": headers,
                "body_sample": body[:300],
                "error_class": "SUCCESS",
            }
    except HTTPError as e:
        body = e.read().decode(errors="ignore")
        elapsed = round((time.time() - t0) * 1000, 3)
        headers = {k.lower(): v for k, v in e.headers.items() if k.lower().startswith("x-mbx")}
        cls = classify_error(e.code, body)
        return {
            "ok": False,
            "http_status": e.code,
            "elapsed_ms": elapsed,
            "headers": headers,
            "body_sample": body[:500],
            "error_class": cls["class"],
            "error": cls,
        }
    except Exception as e:
        elapsed = round((time.time() - t0) * 1000, 3)
        cls = classify_error(exc=e)
        return {
            "ok": False,
            "http_status": None,
            "elapsed_ms": elapsed,
            "headers": {},
            "body_sample": str(e)[:500],
            "error_class": cls["class"],
            "error": cls,
        }

def main():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    env = load_env(ENV)

    api_key = env.get("BINANCE_FUTURES_API_KEY") or env.get("BINANCE_API_KEY") or env.get("API_KEY")
    api_secret = env.get("BINANCE_FUTURES_API_SECRET") or env.get("BINANCE_API_SECRET") or env.get("API_SECRET")
    base_url = env.get("BINANCE_FUTURES_BASE_URL") or env.get("BINANCE_BASE_URL") or "https://demo-fapi.binance.com"

    try:
        recv_window = int(env.get("BINANCE_FUTURES_RECV_WINDOW") or env.get("BINANCE_RECV_WINDOW") or 10000)
    except Exception:
        recv_window = 10000

    tests = []

    def add(name, kind, fn):
        res = fn()
        row = {
            "ts": now_iso(),
            "name": name,
            "kind": kind,
            **res,
        }
        tests.append(row)
        EVENTS.open("a", encoding="utf-8").write(json.dumps(row, ensure_ascii=False) + "\n")

    add("public_time", "public", lambda: public_get(base_url, "/fapi/v1/time"))
    add("public_exchange_info", "public", lambda: public_get(base_url, "/fapi/v1/exchangeInfo"))

    if api_key and api_secret:
        add("private_open_orders", "private", lambda: signed_get(base_url, api_key, api_secret, "/fapi/v1/openOrders", recv_window=recv_window))
        add("private_open_algo_orders", "private", lambda: signed_get(base_url, api_key, api_secret, "/fapi/v1/openAlgoOrders", recv_window=recv_window))
        add("private_account_v2", "private", lambda: signed_get(base_url, api_key, api_secret, "/fapi/v2/account", recv_window=recv_window))
        add("private_position_risk_v2", "private", lambda: signed_get(base_url, api_key, api_secret, "/fapi/v2/positionRisk", recv_window=recv_window))
        add("private_balance_v2", "private", lambda: signed_get(base_url, api_key, api_secret, "/fapi/v2/balance", recv_window=recv_window))
    else:
        tests.append({
            "ts": now_iso(),
            "name": "credentials",
            "kind": "local_env",
            "ok": False,
            "error_class": "MISSING_CREDENTIALS",
            "env_path": str(ENV),
            "env_exists": ENV.exists(),
            "env_keys": sorted(env.keys()),
        })

    counts = {}
    for row in tests:
        counts[row.get("error_class") or "UNKNOWN"] = counts.get(row.get("error_class") or "UNKNOWN", 0) + 1

    public_tests = [x for x in tests if x.get("kind") == "public"]
    private_tests = [x for x in tests if x.get("kind") == "private"]

    public_ok = all(x.get("ok") for x in public_tests) if public_tests else False
    open_order_ok = any(x.get("name") == "private_open_orders" and x.get("ok") for x in private_tests)
    open_algo_ok = any(x.get("name") == "private_open_algo_orders" and x.get("ok") for x in private_tests)

    account_related = [
        x for x in private_tests
        if x.get("name") in ("private_account_v2", "private_position_risk_v2", "private_balance_v2")
    ]
    account_related_ok = all(x.get("ok") for x in account_related) if account_related else False
    account_invalid_count = sum(
        1 for x in account_related
        if x.get("error_class") == "DEMO_ACCOUNT_UNSUPPORTED_OR_INVALID_ACCOUNT"
    )

    if not public_ok:
        status = "public_connectivity_down"
    elif open_order_ok and open_algo_ok and account_invalid_count:
        status = "degraded_demo_private_account"
    elif open_order_ok and account_related_ok:
        status = "ok"
    elif open_order_ok or open_algo_ok:
        status = "partial_private_read"
    else:
        status = "private_read_down"

    health = {
        "updated_at": now_iso(),
        "version": "v4_binance_client_layer_health_v1",
        "write_to_exchange": False,
        "write_to_v4_core_state": False,
        "env_path": str(ENV),
        "env_exists": ENV.exists(),
        "env_keys": sorted(env.keys()),
        "base_url": base_url,
        "recv_window": recv_window,
        "has_api_key": bool(api_key),
        "has_api_secret": bool(api_secret),
        "tests": tests,
        "error_class_counts": counts,
        "capabilities": {
            "public_read_ok": public_ok,
            "open_orders_read_ok": open_order_ok,
            "open_algo_orders_read_ok": open_algo_ok,
            "account_read_ok": account_related_ok,
            "position_risk_read_ok": any(x.get("name") == "private_position_risk_v2" and x.get("ok") for x in private_tests),
            "balance_read_ok": any(x.get("name") == "private_balance_v2" and x.get("ok") for x in private_tests),
            "exchange_write_tested": False,
            "core_state_write": False
        },
        "status": status,
    }

    HEALTH.write_text(json.dumps(health, indent=2, ensure_ascii=False))
    print(json.dumps({
        "updated_at": health["updated_at"],
        "status": health["status"],
        "base_url": base_url,
        "has_api_key": bool(api_key),
        "has_api_secret": bool(api_secret),
        "error_class_counts": counts,
        "health": str(HEALTH),
        "events": str(EVENTS),
    }, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
