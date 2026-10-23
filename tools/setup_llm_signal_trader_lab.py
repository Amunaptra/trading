from pathlib import Path
import textwrap

ROOT = Path("/srv/ai-server/trading")
ROOM = ROOT / "research_lab" / "rooms" / "llm_signal_trader_lab"
SYSTEMD = Path.home() / ".config" / "systemd" / "user"

cycle_script = r'''#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ROOM = ROOT / "research_lab" / "rooms" / "llm_signal_trader_lab"
RUNTIME = ROOM / "runtime"
LOGS = ROOM / "logs"

MARKET_SNAPSHOT = ROOT / "ws_collector" / "runtime" / "market_cache_snapshot.json"
QUOTE_SNAPSHOT = ROOT / "ws_collector" / "runtime" / "quote_cache_snapshot.json"
COLLECTOR_STATUS = ROOT / "ws_collector" / "runtime" / "ws_collector_status.json"
MARKET_SENTIMENT = ROOT / "research_lab" / "reports" / "market_sentiment_advice.json"

CONFIG = ROOM / "config.json"
LATEST_SIGNALS = RUNTIME / "llm_signals_latest.json"
SIGNAL_EVENTS = RUNTIME / "llm_signal_events.jsonl"
PAPER_POSITIONS = RUNTIME / "paper_positions.json"
PAPER_CLOSED = RUNTIME / "paper_closed_trades.jsonl"
STATUS = RUNTIME / "llm_signal_trader_status.json"
EVIDENCE_LATEST = RUNTIME / "llm_evidence_latest.json"

DEFAULT_CONFIG = {
    "schema_version": "llm_signal_trader_lab_config_v1",
    "mode": "paper_only_no_execution",
    "model": "qwen3.6:35b",
    "ollama_url": "http://127.0.0.1:11434/api/chat",
    "timeframes": ["15m", "4h"],
    "max_market_candidates": 4,
    "max_llm_signals": 10,
    "paper_notional_usdt": 100.0,
    "fee_rate": 0.0005,
    "max_open_positions": 8,
    "same_symbol_timeframe_cooldown_minutes": {"15m": 180, "4h": 600},
    "signal_expiry_minutes": {"15m": 180, "4h": 1440},
    "default_rr": {"sl_pct": 0.008, "tp1_r": 1.0, "tp2_r": 2.0},
    "llm_timeout_seconds": 180,
    "llm_num_ctx": 8192,
    "llm_num_predict": 1500,
    "llm_keep_alive": "30m",
    "allow_internet_context": True,
    "writes_to_live_system": False
}

SYSTEM_PROMPT = """/no_think
You are an isolated research-only crypto futures signal engine.
You receive compact live market evidence from a Binance futures collector.
You must behave like a cautious trader, but you cannot execute real trades.
Return strict JSON only. Do not write prose outside JSON.

Hard rules:
- This is paper-only. Do not claim that an order was sent.
- Prefer no_trade if evidence is weak or stale.
- Use only symbols in the evidence.
- Penalize wide spread, stale quote, weak timeframe alignment, and market regime conflict.
- Produce long/short ideas only when the setup is clear.
- Every signal must include entry, stop, tp1, tp2, confidence, reason, invalidation.
- If you cannot justify a trade, return no signal for that symbol.

Output schema:
{
  "schema_version": "llm_signal_engine_v1",
  "market_bias": "long|short|mixed|unknown",
  "summary": "Turkish short summary",
  "signals": [
    {
      "symbol": "BTCUSDT",
      "timeframe": "15m",
      "side": "long|short",
      "entry": 1.23,
      "stop": 1.20,
      "tp1": 1.26,
      "tp2": 1.30,
      "confidence": 0.0,
      "entry_style": "market|pullback|breakout|wait",
      "reason": ["..."],
      "invalidation": ["..."],
      "risk_note": "..."
    }
  ],
  "no_trade_reasons": ["..."],
  "needed_telemetry": ["..."]
}
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig", errors="ignore"))
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def append_jsonl(path: Path, row: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def pct(a: float, b: float) -> float:
    if not b:
        return 0.0
    return (a - b) / b * 100.0


def ema(values: list[float], period: int) -> float:
    if not values:
        return 0.0
    k = 2.0 / (period + 1.0)
    v = values[0]
    for x in values[1:]:
        v = x * k + v * (1.0 - k)
    return v


def rsi(values: list[float], period: int = 14) -> float:
    if len(values) < period + 1:
        return 50.0
    gains = []
    losses = []
    for prev, cur in zip(values[-period-1:-1], values[-period:]):
        d = cur - prev
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if v is None:
            return default
        x = float(v)
        if math.isnan(x) or math.isinf(x):
            return default
        return x
    except Exception:
        return default


def tf_seconds(tf: str) -> int:
    return {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400}.get(tf, 900)


def build_features(config: dict[str, Any]) -> dict[str, Any]:
    snap = read_json(MARKET_SNAPSHOT, {})
    quotes = read_json(QUOTE_SNAPSHOT, {}).get("quotes", {})
    status = read_json(COLLECTOR_STATUS, {})
    sentiment = read_json(MARKET_SENTIMENT, {})
    rows: list[dict[str, Any]] = []
    tnow = time.time()
    symbols = snap.get("symbols") or {}
    for symbol, tf_map in symbols.items():
        q = quotes.get(symbol) or {}
        bid = safe_float(q.get("best_bid"))
        ask = safe_float(q.get("best_ask"))
        mid = (bid + ask) / 2.0 if bid and ask else 0.0
        spread_bps = ((ask - bid) / mid * 10000.0) if mid else None
        quote_age = tnow - safe_float(q.get("cached_at"), tnow)
        for tf in config.get("timeframes", ["5m", "15m", "4h"]):
            bars = tf_map.get(tf) or []
            if len(bars) < 30:
                continue
            closed = [b for b in bars if b.get("closed")]
            series = closed[-80:] if len(closed) >= 30 else bars[-80:]
            closes = [safe_float(b.get("close")) for b in series if safe_float(b.get("close")) > 0]
            vols = [safe_float(b.get("volume")) for b in series]
            if len(closes) < 30:
                continue
            last_bar = series[-1]
            last = mid or closes[-1]
            e7 = ema(closes[-40:], 7)
            e25 = ema(closes[-60:], 25)
            e99 = ema(closes[-80:], 99)
            r = rsi(closes)
            ch3 = pct(closes[-1], closes[-4]) if len(closes) >= 4 else 0.0
            ch6 = pct(closes[-1], closes[-7]) if len(closes) >= 7 else 0.0
            ch12 = pct(closes[-1], closes[-13]) if len(closes) >= 13 else 0.0
            rng = [abs(pct(safe_float(b.get("high")), safe_float(b.get("low")))) for b in series[-20:] if safe_float(b.get("low"))]
            vol_pct = sum(rng) / len(rng) if rng else 0.0
            vol_last = vols[-1] if vols else 0.0
            vol_avg = sum(vols[-21:-1]) / 20.0 if len(vols) >= 21 else (sum(vols) / max(len(vols), 1))
            vol_ratio = vol_last / vol_avg if vol_avg else 1.0
            trend = "mixed"
            if e7 > e25 > e99:
                trend = "bull"
            elif e7 < e25 < e99:
                trend = "bear"
            momentum_score = abs(ch3) * 1.4 + abs(ch6) + abs(ch12) * 0.6 + min(vol_ratio, 4.0) * 0.2
            if spread_bps is not None and spread_bps > 10:
                momentum_score *= 0.4
            if quote_age > 10:
                momentum_score *= 0.5
            rows.append({
                "symbol": symbol,
                "timeframe": tf,
                "last": round(last, 10),
                "trend": trend,
                "ema7": round(e7, 10),
                "ema25": round(e25, 10),
                "ema99": round(e99, 10),
                "rsi14": round(r, 2),
                "change_3": round(ch3, 4),
                "change_6": round(ch6, 4),
                "change_12": round(ch12, 4),
                "volatility_pct": round(vol_pct, 4),
                "volume_ratio": round(vol_ratio, 3),
                "spread_bps": round(spread_bps, 3) if spread_bps is not None else None,
                "quote_age_seconds": round(quote_age, 3),
                "bar_open_time": last_bar.get("open_time"),
                "bar_close_time": last_bar.get("close_time"),
                "closed_bar": bool(last_bar.get("closed")),
                "rank_score": round(momentum_score, 5),
            })
    rows.sort(key=lambda x: x.get("rank_score", 0), reverse=True)
    maxn = int(config.get("max_market_candidates", 24))
    return {
        "schema_version": "llm_signal_evidence_v1",
        "generated_at": now_iso(),
        "collector": {
            "connected": status.get("connected"),
            "quote_connected": status.get("quote_connected"),
            "symbols_count": status.get("symbols_count"),
            "last_message_age_seconds": status.get("last_message_age_seconds"),
            "quote_last_message_age_seconds": status.get("quote_last_message_age_seconds"),
        },
        "market_sentiment": {
            "generated_at": sentiment.get("generated_at"),
            "decision": sentiment.get("decision"),
            "binance_futures_24h": sentiment.get("binance_futures_24h"),
            "v4_symbol_universe_24h": sentiment.get("v4_symbol_universe_24h"),
        } if config.get("allow_internet_context") else {},
        "candidates": rows[:maxn],
    }


def extract_json(text: str) -> dict[str, Any]:
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "parse_error": "no_json", "raw": text[-4000:]}
    try:
        return json.loads(m.group(0))
    except Exception as exc:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "parse_error": str(exc), "raw": text[-4000:]}


def call_ollama(config: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    model = config.get("model", "qwen3.6:35b")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "/no_think\nEvidence JSON:\n" + json.dumps(evidence, ensure_ascii=False)},
        ],
        "stream": False,
        "format": "json",
        "keep_alive": config.get("llm_keep_alive", "30m"),
        "options": {
            "temperature": 0.2,
            "num_ctx": int(config.get("llm_num_ctx", 8192)),
            "num_predict": int(config.get("llm_num_predict", 1500)),
        },
    }
    timeout_seconds = int(config.get("llm_timeout_seconds", 160))
    try:
        proc = subprocess.run(
            ["curl", "-sS", config.get("ollama_url", DEFAULT_CONFIG["ollama_url"]), "-d", json.dumps(payload, ensure_ascii=False)],
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"ollama_timeout_after_{timeout_seconds}s model={model}") from exc
    if proc.returncode != 0:
        raise RuntimeError(f"ollama_call_failed rc={proc.returncode} stderr={proc.stderr[-1000:]}")
    outer = json.loads(proc.stdout)
    message = outer.get("message") or {}
    content = message.get("content") or message.get("thinking") or "{}"
    parsed = extract_json(content)
    parsed["_raw_model"] = model
    parsed["_ollama_done_reason"] = outer.get("done_reason")
    return parsed


def validate_signals(llm: dict[str, Any], evidence: dict[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    allowed = {(c["symbol"], c["timeframe"]) for c in evidence.get("candidates", [])}
    by_key = {(c["symbol"], c["timeframe"]): c for c in evidence.get("candidates", [])}
    out = []
    for row in (llm.get("signals") or [])[: int(config.get("max_llm_signals", 6))]:
        symbol = str(row.get("symbol", "")).upper()
        tf = str(row.get("timeframe", ""))
        side = str(row.get("side", "")).lower()
        if (symbol, tf) not in allowed or side not in ("long", "short"):
            continue
        market = by_key[(symbol, tf)]
        entry = safe_float(row.get("entry")) or safe_float(market.get("last"))
        stop = safe_float(row.get("stop"))
        tp1 = safe_float(row.get("tp1"))
        tp2 = safe_float(row.get("tp2"))
        if not entry or not stop or not tp1 or not tp2:
            continue
        if side == "long" and not (stop < entry < tp1 < tp2):
            continue
        if side == "short" and not (stop > entry > tp1 > tp2):
            continue
        sig = dict(row)
        sig.update({
            "schema_version": "llm_signal_paper_signal_v1",
            "id": f"llm_{int(time.time())}_{symbol}_{tf}_{side}",
            "created_at": now_iso(),
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "entry": entry,
            "stop": stop,
            "tp1": tp1,
            "tp2": tp2,
            "confidence": max(0.0, min(1.0, safe_float(row.get("confidence")))),
            "market_last": market.get("last"),
            "market_rank_score": market.get("rank_score"),
            "writes_to_live_system": False,
        })
        out.append(sig)
    return out


def load_positions() -> list[dict[str, Any]]:
    data = read_json(PAPER_POSITIONS, {"positions": []})
    return list(data.get("positions") or [])


def save_positions(positions: list[dict[str, Any]]) -> None:
    write_json(PAPER_POSITIONS, {"schema_version": "llm_paper_positions_v1", "updated_at": now_iso(), "positions": positions})


def current_price(symbol: str, quotes: dict[str, Any], fallback: float) -> float:
    q = quotes.get(symbol) or {}
    bid = safe_float(q.get("best_bid"))
    ask = safe_float(q.get("best_ask"))
    return (bid + ask) / 2.0 if bid and ask else fallback


def update_paper_trades(signals: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    quotes = read_json(QUOTE_SNAPSHOT, {}).get("quotes", {})
    positions = load_positions()
    closed_now = []
    fee_rate = safe_float(config.get("fee_rate"), 0.0005)
    now = now_iso()

    still_open = []
    for p in positions:
        px = current_price(p["symbol"], quotes, safe_float(p.get("last_price") or p.get("entry")))
        side = p.get("side")
        entry = safe_float(p.get("entry"))
        stop = safe_float(p.get("stop"))
        tp1 = safe_float(p.get("tp1"))
        tp2 = safe_float(p.get("tp2"))
        qty = safe_float(p.get("qty"))
        exit_reason = None
        if side == "long":
            if px <= stop:
                exit_reason = "stop"
            elif px >= tp2:
                exit_reason = "tp2"
            elif px >= tp1 and not p.get("tp1_touched"):
                p["tp1_touched"] = True
                p["stop"] = entry
        else:
            if px >= stop:
                exit_reason = "stop"
            elif px <= tp2:
                exit_reason = "tp2"
            elif px <= tp1 and not p.get("tp1_touched"):
                p["tp1_touched"] = True
                p["stop"] = entry
        p["last_price"] = px
        p["unrealized_pnl"] = (px - entry) * qty if side == "long" else (entry - px) * abs(qty)
        p["updated_at"] = now
        if exit_reason:
            gross = p["unrealized_pnl"]
            fee = abs(entry * qty) * fee_rate + abs(px * qty) * fee_rate
            closed = dict(p)
            closed.update({"closed_at": now, "exit": px, "outcome": exit_reason, "gross_pnl": gross, "fee": fee, "net_pnl": gross - fee, "status": "closed"})
            append_jsonl(PAPER_CLOSED, closed)
            closed_now.append(closed)
        else:
            still_open.append(p)

    max_open = int(config.get("max_open_positions", 8))
    open_keys = {(p["symbol"], p["timeframe"], p["side"]) for p in still_open}
    for s in signals:
        if len(still_open) >= max_open:
            break
        key = (s["symbol"], s["timeframe"], s["side"])
        if key in open_keys:
            continue
        notional = safe_float(config.get("paper_notional_usdt"), 100.0)
        entry = safe_float(s["entry"])
        qty = notional / entry if entry else 0.0
        if s["side"] == "short":
            qty = -qty
        pos = {
            "schema_version": "llm_paper_position_v1",
            "id": s["id"],
            "opened_at": now,
            "status": "open",
            "symbol": s["symbol"],
            "timeframe": s["timeframe"],
            "side": s["side"],
            "entry": entry,
            "stop": safe_float(s["stop"]),
            "tp1": safe_float(s["tp1"]),
            "tp2": safe_float(s["tp2"]),
            "qty": qty,
            "notional": notional,
            "last_price": current_price(s["symbol"], quotes, entry),
            "confidence": s.get("confidence"),
            "source_signal_id": s["id"],
            "reason": s.get("reason"),
            "invalidation": s.get("invalidation"),
        }
        still_open.append(pos)
        open_keys.add(key)
    save_positions(still_open)
    return {"open_count": len(still_open), "closed_now": len(closed_now)}


def ensure_config() -> dict[str, Any]:
    ROOM.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    if not CONFIG.exists():
        write_json(CONFIG, DEFAULT_CONFIG)
    current = read_json(CONFIG, {})
    merged = dict(DEFAULT_CONFIG)
    merged.update(current)
    return merged


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--no-llm", action="store_true", help="Only build evidence and update existing paper marks.")
    args = ap.parse_args()
    config = ensure_config()
    if args.model:
        config["model"] = args.model
    started = now_iso()
    status = {"schema_version": "llm_signal_trader_status_v1", "status": "running", "started_at": started, "model": config.get("model"), "writes_to_live_system": False}
    write_json(STATUS, status)
    try:
        evidence = build_features(config)
        write_json(EVIDENCE_LATEST, evidence)
        if args.no_llm:
            llm = {"schema_version": "llm_signal_engine_v1", "signals": [], "summary": "no_llm mark-only cycle"}
        else:
            llm = call_ollama(config, evidence)
        signals = validate_signals(llm, evidence, config)
        report = {
            "schema_version": "llm_signal_trader_latest_v1",
            "mode": "paper_only_no_execution",
            "generated_at": now_iso(),
            "model": config.get("model"),
            "market_bias": llm.get("market_bias", "unknown"),
            "summary": llm.get("summary", ""),
            "signals": signals,
            "raw_llm_meta": {k: v for k, v in llm.items() if k.startswith("_") or k in ("no_trade_reasons", "needed_telemetry", "parse_error")},
            "writes_to_live_system": False,
        }
        write_json(LATEST_SIGNALS, report)
        append_jsonl(SIGNAL_EVENTS, report)
        paper = update_paper_trades(signals, config)
        status.update({"status": "ok", "finished_at": now_iso(), "candidate_count": len(evidence.get("candidates", [])), "signal_count": len(signals), **paper})
        write_json(STATUS, status)
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        err = str(exc)
        if len(err) > 500:
            err = err[:500] + "...<truncated>"
        status.update({"status": "degraded", "finished_at": now_iso(), "error": err})
        write_json(STATUS, status)
        print(json.dumps(status, ensure_ascii=False, indent=2), file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

ui_script = r"""#!/usr/bin/env python3
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
ROOM = ROOT / "research_lab" / "rooms" / "llm_signal_trader_lab"
RUNTIME = ROOM / "runtime"


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig", errors="ignore"))
    except Exception:
        return default


def read_jsonl_tail(path: Path, limit: int = 50):
    if not path.exists():
        return []
    rows = []
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()[-limit:]
        for line in lines:
            if line.strip():
                rows.append(json.loads(line))
    except Exception:
        return rows
    return rows[::-1]


def snapshot():
    positions = read_json(RUNTIME / "paper_positions.json", {"positions": []}).get("positions", [])
    closed = read_jsonl_tail(RUNTIME / "paper_closed_trades.jsonl", 100)
    signals = read_json(RUNTIME / "llm_signals_latest.json", {})
    evidence = read_json(RUNTIME / "llm_evidence_latest.json", {})
    status = read_json(RUNTIME / "llm_signal_trader_status.json", {})
    net = sum(float(x.get("net_pnl") or 0) for x in closed)
    wins = sum(1 for x in closed if float(x.get("net_pnl") or 0) > 0)
    losses = sum(1 for x in closed if float(x.get("net_pnl") or 0) < 0)
    open_pnl = sum(float(x.get("unrealized_pnl") or 0) for x in positions)
    return {
        "ok": True,
        "status": status,
        "signals": signals,
        "positions": positions,
        "closed": closed[:50],
        "evidence_candidates": (evidence.get("candidates") or [])[:30],
        "metrics": {
            "open": len(positions),
            "closed": len(closed),
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / max(wins + losses, 1) * 100, 2),
            "closed_net": round(net, 6),
            "open_pnl": round(open_pnl, 6),
        },
    }


HTML = r'''<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LLM Signal Trader Lab</title>
<style>
:root{--bg:#07111f;--panel:#101c2b;--line:#27415f;--text:#eaf2ff;--muted:#91a8c0;--green:#00e68a;--red:#ff5b7a;--blue:#69adff;--yellow:#ffd15c}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.4 system-ui,Segoe UI,Arial}header{padding:18px 22px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:16px;align-items:center}h1{margin:0;font-size:24px}.sub{color:var(--muted);font-size:12px}.wrap{padding:16px;display:grid;gap:14px}.grid{display:grid;grid-template-columns:repeat(6,minmax(120px,1fr));gap:10px}.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px;min-width:0}.label{color:var(--muted);font-size:11px;text-transform:uppercase}.val{font-size:24px;font-weight:800;margin-top:8px}.green{color:var(--green)}.red{color:var(--red)}.blue{color:var(--blue)}.yellow{color:var(--yellow)}table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}th,td{padding:9px 10px;border-bottom:1px solid #203650;text-align:left;vertical-align:top;font-size:12px}th{background:#13243a;color:#9cc7ff}.scroll{max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:8px}button{background:#10243b;color:var(--text);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-weight:700}.pill{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:2px 8px}.muted{color:var(--muted)}@media(max-width:1100px){.grid{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<header><div><h1>LLM Signal Trader Lab</h1><div class="sub">Research-only paper trader. V4, signal layer ve Binance submit hattına bağlı değildir.</div></div><button onclick="load()">Yenile</button></header>
<div class="wrap">
  <div class="grid" id="cards"></div>
  <section class="card"><h2>Son LLM Sinyalleri</h2><div class="scroll"><table id="signals"></table></div></section>
  <section class="card"><h2>Paper Açık İşlemler</h2><div class="scroll"><table id="positions"></table></div></section>
  <section class="card"><h2>Paper Kapananlar</h2><div class="scroll"><table id="closed"></table></div></section>
  <section class="card"><h2>Collector Aday Özeti</h2><div class="scroll"><table id="evidence"></table></div></section>
</div>
<script>
function fmt(v,n=4){let x=Number(v);return Number.isFinite(x)?x.toFixed(n):'-'}
function cls(v){let x=Number(v);return x>0?'green':x<0?'red':'blue'}
function esc(s){return String(s??'-').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function table(id, cols, rows){
 let h='<tr>'+cols.map(c=>`<th>${c[0]}</th>`).join('')+'</tr>';
 h+=rows.map(r=>'<tr>'+cols.map(c=>`<td>${c[2]?c[2](r[c[1]],r):esc(r[c[1]])}</td>`).join('')+'</tr>').join('');
 document.getElementById(id).innerHTML=h;
}
async function load(){
 const d=await fetch('/api/snapshot').then(r=>r.json());
 const m=d.metrics||{}, st=d.status||{}, sig=d.signals||{};
 document.getElementById('cards').innerHTML=[
  ['STATUS',st.status||'-','blue'],['MODEL',st.model||'-','blue'],['SIGNALS',st.signal_count??(sig.signals||[]).length,'yellow'],
  ['OPEN',m.open,'blue'],['CLOSED',m.closed,'blue'],['WIN RATE',fmt(m.win_rate,2)+'%','yellow'],
  ['CLOSED NET',fmt(m.closed_net,4)+' USDT',cls(m.closed_net)],['OPEN PNL',fmt(m.open_pnl,4)+' USDT',cls(m.open_pnl)]
 ].map(c=>`<div class="card"><div class="label">${c[0]}</div><div class="val ${c[2]}">${esc(c[1])}</div></div>`).join('');
 table('signals', [['Coin','symbol'],['TF','timeframe'],['Side','side'],['Entry','entry',(v)=>fmt(v,8)],['Stop','stop',(v)=>fmt(v,8)],['TP1','tp1',(v)=>fmt(v,8)],['TP2','tp2',(v)=>fmt(v,8)],['Conf','confidence',(v)=>fmt(v,2)],['Reason','reason',(v)=>Array.isArray(v)?esc(v.join('; ')):esc(v)]], sig.signals||[]);
 table('positions', [['Coin','symbol'],['TF','timeframe'],['Side','side'],['Entry','entry',(v)=>fmt(v,8)],['Last','last_price',(v)=>fmt(v,8)],['Stop','stop',(v)=>fmt(v,8)],['TP1','tp1',(v)=>fmt(v,8)],['TP2','tp2',(v)=>fmt(v,8)],['PnL','unrealized_pnl',(v)=>`<span class="${cls(v)}">${fmt(v,4)}</span>`],['Opened','opened_at']], d.positions||[]);
 table('closed', [['Coin','symbol'],['TF','timeframe'],['Side','side'],['Outcome','outcome'],['Entry','entry',(v)=>fmt(v,8)],['Exit','exit',(v)=>fmt(v,8)],['Net','net_pnl',(v)=>`<span class="${cls(v)}">${fmt(v,4)}</span>`],['Closed','closed_at']], d.closed||[]);
 table('evidence', [['Coin','symbol'],['TF','timeframe'],['Trend','trend'],['Last','last',(v)=>fmt(v,8)],['RSI','rsi14',(v)=>fmt(v,1)],['C3%','change_3',(v)=>fmt(v,3)],['C6%','change_6',(v)=>fmt(v,3)],['Spread bps','spread_bps',(v)=>fmt(v,2)],['Score','rank_score',(v)=>fmt(v,3)]], d.evidence_candidates||[]);
}
load(); setInterval(load,15000);
</script>
</body>
</html>'''


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, content_type: str):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/snapshot":
            self._send(200, json.dumps(snapshot(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif path == "/api/health":
            self._send(200, b'{"ok":true,"service":"llm_signal_trader_lab_ui"}', "application/json")
        else:
            self._send(200, HTML.encode(), "text/html; charset=utf-8")

    def log_message(self, fmt, *args):
        return


def main():
    server = ThreadingHTTPServer(("0.0.0.0", 8097), Handler)
    print("LLM Signal Trader Lab UI listening on 0.0.0.0:8097", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
"""

readme = '''# LLM Signal Trader Lab

Bu oda çalışan trading sisteminden izole, research-only bir LLM paper trader denemesidir.

## Kaynak

- `ws_collector/runtime/market_cache_snapshot.json`
- `ws_collector/runtime/quote_cache_snapshot.json`
- Opsiyonel bağlam: `research_lab/reports/market_sentiment_advice.json`

## Yazdığı Yerler

Sadece bu klasörün `runtime/` altına yazar:

- `llm_evidence_latest.json`
- `llm_signals_latest.json`
- `llm_signal_events.jsonl`
- `paper_positions.json`
- `paper_closed_trades.jsonl`
- `llm_signal_trader_status.json`

## Güvenlik Sınırı

- V4 runtime/config dosyalarına yazmaz.
- Signal layer tradeable plan dosyalarına yazmaz.
- Binance veya execution submit hattına emir göndermez.
- Ürettiği sinyaller sadece paper-trade simülasyonudur.
'''

service = '''[Unit]
Description=LLM Signal Trader Lab paper signal cycle

[Service]
Type=oneshot
WorkingDirectory=/srv/ai-server/trading
ExecStart=/usr/bin/python3 /srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py
'''

timer = '''[Unit]
Description=Run LLM Signal Trader Lab every 15 minutes

[Timer]
OnBootSec=90
OnUnitActiveSec=15min
AccuracySec=10s
Persistent=false
Unit=llm-signal-trader-lab.service

[Install]
WantedBy=timers.target
'''

ui_service = '''[Unit]
Description=LLM Signal Trader Lab UI
After=network.target

[Service]
Type=simple
WorkingDirectory=/srv/ai-server/trading
ExecStart=/usr/bin/python3 /srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/ui_server.py
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
'''

def main() -> None:
    (ROOM / "runtime").mkdir(parents=True, exist_ok=True)
    (ROOM / "logs").mkdir(parents=True, exist_ok=True)
    SYSTEMD.mkdir(parents=True, exist_ok=True)
    files = {
        ROOM / "run_llm_signal_trader_once.py": cycle_script,
        ROOM / "ui_server.py": ui_script,
        ROOM / "README.md": readme,
        SYSTEMD / "llm-signal-trader-lab.service": service,
        SYSTEMD / "llm-signal-trader-lab.timer": timer,
        SYSTEMD / "llm-signal-trader-lab-ui.service": ui_service,
    }
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
        if path.suffix == ".py":
            path.chmod(0o755)
    print("installed", ROOM)

if __name__ == "__main__":
    main()
