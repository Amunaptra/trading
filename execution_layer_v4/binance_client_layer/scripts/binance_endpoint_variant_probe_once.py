#!/usr/bin/env python3
import json, time, hmac, hashlib, urllib.parse, urllib.request
from urllib.error import HTTPError
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path("/srv/ai-server/trading/execution_layer_v4")
ENV = ROOT / "secrets" / "binance_futures_trade.env"
OUT = ROOT / "binance_client_layer" / "runtime" / "binance_endpoint_variant_probe.json"

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def load_env():
    env={}
    for raw in ENV.read_text(errors="ignore").splitlines():
        line=raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k,v=line.split("=",1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env

def classify(http=None, body=""):
    try:
        d=json.loads(body)
        code=d.get("code")
        msg=d.get("msg")
    except Exception:
        code=None
        msg=None
    if http == 200:
        return "SUCCESS", code, msg
    if http == 429:
        return "RATE_LIMIT", code, msg
    if http == 418:
        return "IP_BAN", code, msg
    if code == -1109 or "Invalid account" in body:
        return "INVALID_ACCOUNT", code, msg
    if code == -1007 or "timeout waiting" in body.lower():
        return "BACKEND_TIMEOUT", code, msg
    if http and 400 <= http < 500:
        return "CLIENT_ERROR", code, msg
    if http and http >= 500:
        return "SERVER_ERROR", code, msg
    return "UNKNOWN", code, msg

def signed_get(base, key, sec, path):
    params = {
        "timestamp": int(time.time()*1000),
        "recvWindow": 60000,
    }
    qs=urllib.parse.urlencode(params)
    sig=hmac.new(sec.encode(), qs.encode(), hashlib.sha256).hexdigest()
    url=f"{base}{path}?{qs}&signature={sig}"
    req=urllib.request.Request(url, headers={"X-MBX-APIKEY": key})
    t0=time.time()
    try:
        with urllib.request.urlopen(req, timeout=7) as r:
            body=r.read().decode(errors="ignore")
            cls, code, msg = classify(r.status, body)
            return {
                "path": path, "ok": True, "http_status": r.status,
                "elapsed_ms": round((time.time()-t0)*1000,3),
                "class": cls, "code": code, "msg": msg,
                "sample": body[:300],
                "headers": {k.lower():v for k,v in r.headers.items() if k.lower().startswith("x-mbx")}
            }
    except HTTPError as e:
        body=e.read().decode(errors="ignore")
        cls, code, msg = classify(e.code, body)
        return {
            "path": path, "ok": False, "http_status": e.code,
            "elapsed_ms": round((time.time()-t0)*1000,3),
            "class": cls, "code": code, "msg": msg,
            "sample": body[:500],
            "headers": {k.lower():v for k,v in e.headers.items() if k.lower().startswith("x-mbx")}
        }
    except Exception as e:
        return {
            "path": path, "ok": False, "http_status": None,
            "elapsed_ms": round((time.time()-t0)*1000,3),
            "class": "EXCEPTION", "error": str(e)
        }

env=load_env()
base=env.get("BINANCE_FUTURES_BASE_URL") or "https://demo-fapi.binance.com"
key=env.get("BINANCE_FUTURES_API_KEY")
sec=env.get("BINANCE_FUTURES_API_SECRET")

paths = [
    "/fapi/v1/openOrders",
    "/fapi/v1/openAlgoOrders",
    "/fapi/v1/account",
    "/fapi/v2/account",
    "/fapi/v3/account",
    "/fapi/v1/balance",
    "/fapi/v2/balance",
    "/fapi/v3/balance",
    "/fapi/v1/positionRisk",
    "/fapi/v2/positionRisk",
    "/fapi/v3/positionRisk",
]

rows=[]
for path in paths:
    rows.append(signed_get(base, key, sec, path))
    time.sleep(0.25)

result = {
    "updated_at": now_iso(),
    "version": "v4_binance_endpoint_variant_probe_v1",
    "write_to_exchange": False,
    "write_to_v4_core_state": False,
    "base_url": base,
    "rows": rows,
}
OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False))
print(json.dumps({
    "updated_at": result["updated_at"],
    "out": str(OUT),
    "summary": [f'{r["path"]}={r["class"]}' for r in rows],
}, indent=2, ensure_ascii=False))
