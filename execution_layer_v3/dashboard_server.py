#!/usr/bin/env python3
from __future__ import annotations

import json
import mimetypes
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse


ROOT = Path(__file__).resolve().parent
DASHBOARD = ROOT / "dashboard"
RUNTIME = ROOT / "runtime"
CONFIG = ROOT / "config"
HOST = "0.0.0.0"
PORT = 8733


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default=None):
    try:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"_read_error": str(exc), "_path": str(path)}


def read_jsonl_tail(path: Path, limit: int = 50) -> list[dict]:
    rows: list[dict] = []
    try:
        if not path.exists():
            return rows
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue
            if isinstance(item, dict):
                rows.append(item)
    except Exception:
        return rows[-limit:]
    return rows[-limit:]


def read_closed_positions(limit: int = 100) -> list[dict]:
    return list(reversed(read_jsonl_tail(RUNTIME / "closed_positions.jsonl", limit)))


def _outcome(row: dict) -> str:
    if row.get("outcome"):
        return str(row.get("outcome"))
    realized = row.get("realized") if isinstance(row.get("realized"), dict) else {}
    source = str(realized.get("source") or "")
    reason = str(row.get("close_reason") or "")
    if "tp2" in reason.lower():
        return "won_tp2"
    if "tp1" in reason.lower():
        return "won_tp1"
    if "profit_lock" in reason.lower():
        return "profit_lock_stop"
    if "orphan_algos_cleaned" in reason.lower():
        return "stopped"
    if source and source != "not_yet_calculated":
        pnl = realized.get("pnl_usdt")
        try:
            return "won" if float(pnl) > 0 else "lost" if float(pnl) < 0 else "flat"
        except Exception:
            return source
    return reason or "closed"


def _closed_display_rows(rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        realized = row.get("realized") if isinstance(row.get("realized"), dict) else {}
        planned = row.get("planned") if isinstance(row.get("planned"), dict) else {}
        protection = row.get("protection") if isinstance(row.get("protection"), dict) else {}
        cleanup = row.get("cleanup") if isinstance(row.get("cleanup"), dict) else {}
        out.append(
            {
                **row,
                "status_display": "closed",
                "outcome_display": _outcome(row),
                "last_price": row.get("exit_price") or row.get("last_price"),
                "realized_r": realized.get("r"),
                "realized_pnl_usdt": realized.get("pnl_usdt"),
                "realized_source": realized.get("source"),
                "locked_r": row.get("locked_r"),
                "latency_ms": row.get("latency_ms"),
                "planned_entry": planned.get("entry"),
                "planned_stop": planned.get("stop"),
                "planned_tp1": planned.get("tp1"),
                "planned_tp2": planned.get("tp2"),
                "actual_stop": protection.get("stop"),
                "actual_tp1": protection.get("tp1"),
                "actual_tp2": protection.get("tp2"),
                "cleanup_cancelled_count": cleanup.get("cancelled_count", 0),
            }
        )
    return out


def engine_performance(rows: list[dict]) -> list[dict]:
    groups: dict[str, dict] = {}
    for row in rows:
        engine = row.get("engine") or "unknown"
        g = groups.setdefault(
            engine,
            {
                "engine": engine,
                "total": 0,
                "tp1": 0,
                "tp2": 0,
                "stop": 0,
                "be_stop": 0,
                "expired": 0,
                "expectancy_values": [],
            },
        )
        g["total"] += 1
        outcome = _outcome(row)
        if "tp1" in outcome or "tp2" in outcome:
            g["tp1"] += 1
        if "tp2" in outcome:
            g["tp2"] += 1
        if outcome in {"stopped", "lost"} or "stop" in outcome and "profit_lock" not in outcome:
            g["stop"] += 1
        if "be" in outcome or "profit_lock" in outcome:
            g["be_stop"] += 1
        if "expired" in outcome:
            g["expired"] += 1
        realized = row.get("realized") if isinstance(row.get("realized"), dict) else {}
        try:
            if realized.get("r") is not None:
                g["expectancy_values"].append(float(realized.get("r")))
        except Exception:
            pass

    out = []
    for g in groups.values():
        total = g["total"] or 1
        vals = g.pop("expectancy_values")
        expectancy = sum(vals) / len(vals) if vals else None
        out.append(
            {
                **g,
                "tp1_pct": round(g["tp1"] / total * 100, 2),
                "tp2_pct": round(g["tp2"] / total * 100, 2),
                "stop_pct": round(g["stop"] / total * 100, 2),
                "be_pct": round(g["be_stop"] / total * 100, 2),
                "expectancy_pct": expectancy,
            }
        )
    return sorted(out, key=lambda x: x["total"], reverse=True)


def position_rows() -> list[dict]:
    rows: list[dict] = []
    pos_dir = RUNTIME / "positions"
    if not pos_dir.exists():
        return rows
    for state_path in sorted(pos_dir.glob("*/state.json")):
        state = read_json(state_path, {}) or {}
        symbol = state.get("symbol") or state_path.parent.name
        protection = state.get("protection") or {}
        algo = state.get("algo_classification") or protection.get("algo_classification") or {}
        lifecycle = state.get("lifecycle") or {}
        profit_lock = state.get("profit_lock") or {}
        plan = state.get("plan_snapshot") or {}
        position = state.get("position") or {}
        thresholds = profit_lock.get("hard_profit_lock_thresholds") or {}
        actual_entry = position.get("entryPrice")
        planned_entry = plan.get("entry")
        planned_stop = plan.get("stop") or plan.get("initial_stop")
        current_stop = protection.get("current_stop")
        tp_algos = protection.get("tp_algos") or []
        actual_tps = [a.get("triggerPrice") for a in tp_algos if isinstance(a, dict) and a.get("orderType") == "TAKE_PROFIT_MARKET"]
        side = plan.get("side") or position.get("side")
        slippage = _slippage(side, planned_entry, planned_stop, actual_entry)
        rows.append(
            {
                "symbol": symbol,
                "plan_hash": state.get("plan_hash"),
                "state": state.get("state"),
                "state_reasons": state.get("state_reasons") or [],
                "status": state.get("status"),
                "updated_at": state.get("updated_at"),
                "position_open": bool(state.get("position_open")),
                "position": position,
                "plan": {
                    "engine": plan.get("engine"),
                    "timeframe": plan.get("timeframe"),
                    "side": plan.get("side") or position.get("side"),
                    "entry": plan.get("entry"),
                    "stop": plan.get("stop") or plan.get("initial_stop"),
                    "tp1": plan.get("tp1"),
                    "tp2": plan.get("tp2"),
                    "risk_level": plan.get("risk_level"),
                    "score": plan.get("score"),
                    "confidence": plan.get("confidence"),
                },
                "prices": {
                    "planned_entry": planned_entry,
                    "actual_entry": actual_entry,
                    "planned_stop": planned_stop,
                    "actual_stop": current_stop,
                    "planned_tp1": plan.get("tp1"),
                    "actual_tp1": actual_tps[0] if len(actual_tps) > 0 else None,
                    "planned_tp2": plan.get("tp2"),
                    "actual_tp2": actual_tps[1] if len(actual_tps) > 1 else None,
                    "slippage_pct": slippage.get("pct"),
                    "slippage_r": slippage.get("r"),
                    "slippage_direction": slippage.get("direction"),
                },
                "lifecycle": {
                    "current_r": lifecycle.get("current_r"),
                    "tp1_hit": lifecycle.get("tp1_hit"),
                    "tp2_hit": lifecycle.get("tp2_hit"),
                    "exchange_unrealized_pnl_usdt": lifecycle.get("exchange_unrealized_pnl_usdt"),
                    "risk_abs": lifecycle.get("risk_abs"),
                },
                "protection": {
                    "stop_count": algo.get("stop_count", 0),
                    "tp1_count": algo.get("tp1_count", 0),
                    "tp2_count": algo.get("tp2_count", 0),
                    "other_count": algo.get("other_count", 0),
                    "current_stop": protection.get("current_stop"),
                },
                "profit_lock": {
                    "recommended_stop_update": profit_lock.get("recommended_stop_update"),
                    "hard": profit_lock.get("hard_profit_lock"),
                    "smart": profit_lock.get("smart_profit_lock"),
                    "trailing": profit_lock.get("pro_trailing"),
                    "start_r": thresholds.get("start_r"),
                    "start_price": thresholds.get("start_price"),
                    "start_profit_usdt": thresholds.get("start_profit_usdt"),
                },
                "cleanup": read_json(state_path.parent / "cleanup_orphan_algos_result.json", {}),
            }
        )
    rows.sort(key=lambda x: (not x.get("position_open"), x.get("symbol") or ""))
    return rows


def _as_float(value):
    try:
        if value is None or value == "":
            return None
        return float(value)
    except Exception:
        return None


def _slippage(side, planned_entry, planned_stop, actual_entry) -> dict:
    pe = _as_float(planned_entry)
    ps = _as_float(planned_stop)
    ae = _as_float(actual_entry)
    if pe is None or ae is None or pe == 0:
        return {"pct": None, "r": None, "direction": None}
    side = str(side or "").lower()
    if side == "long":
        adverse = ae - pe
    elif side == "short":
        adverse = pe - ae
    else:
        adverse = abs(ae - pe)
    pct = adverse / pe * 100
    slip_r = None
    if ps is not None:
        risk = abs(ps - pe)
        if risk > 0:
            slip_r = adverse / risk
    return {
        "pct": pct,
        "r": slip_r,
        "direction": "adverse" if adverse > 0 else "favorable" if adverse < 0 else "neutral",
    }


def payload() -> dict:
    all_positions = position_rows()
    positions = [row for row in all_positions if row.get("position_open")]
    open_count = len(positions)
    closed_count = sum(1 for row in all_positions if not row.get("position_open"))
    risk = read_json(CONFIG / "risk_policy.json", {}) or {}
    settings = read_json(CONFIG / "settings.json", {}) or {}
    manager = read_json(RUNTIME / "manage_open_position_result.json", {}) or {}
    auto = read_json(RUNTIME / "auto_execute_once_result.json", {}) or {}
    health = read_json(RUNTIME / "health.json", {}) or {}
    cleanup = read_json(RUNTIME / "cleanup_orphan_algos_result.json", {}) or {}
    archive = read_json(RUNTIME / "archive_closed_positions_result.json", {}) or {}
    closed_positions = _closed_display_rows(read_closed_positions(750))
    ledger = list(reversed(read_jsonl_tail(RUNTIME / "ledger.jsonl", 30)))
    max_open = int(risk.get("max_open_positions") or 0)
    return {
        "updated_at": utc_now(),
        "version": "execution_layer_v3_dashboard_v1",
        "settings": {
            "mode": settings.get("mode"),
            "allow_order_submit": settings.get("allow_order_submit"),
            "environment": settings.get("environment"),
            "base_url": settings.get("base_url"),
            "max_plan_age_seconds": settings.get("max_plan_age_seconds"),
            "entry_window_seconds_by_timeframe": settings.get("entry_window_seconds_by_timeframe"),
        },
        "risk": {
            "max_open_positions": max_open,
            "open_count": open_count,
            "free_slots": max(max_open - open_count, 0) if max_open else None,
            "margin_usdt_per_trade": risk.get("margin_usdt_per_trade"),
            "leverage": risk.get("leverage"),
            "margin_type": risk.get("margin_type"),
            "max_notional_usdt": risk.get("max_notional_usdt"),
        },
        "counts": {
            "tracked": len(positions),
            "tracked_total": len(all_positions),
            "open": open_count,
            "closed": closed_count,
            "needs_stop_update": sum(1 for row in positions if row.get("state") == "NEEDS_STOP_UPDATE"),
            "unprotected": sum(1 for row in positions if row.get("state") == "UNPROTECTED_OPEN"),
        },
        "positions": positions,
        "manager": manager,
        "auto_execute": auto,
        "health": health,
        "cleanup": cleanup,
        "closed_positions": closed_positions,
        "engine_performance": engine_performance(closed_positions),
        "archive_closed": archive,
        "ledger": ledger,
    }


def safe_static_path(path: str) -> Path | None:
    rel = unquote(path).lstrip("/") or "index.html"
    if rel == "dashboard":
        rel = "index.html"
    target = (DASHBOARD / rel).resolve()
    base = DASHBOARD.resolve()
    try:
        target.relative_to(base)
    except ValueError:
        return None
    return target


class Handler(BaseHTTPRequestHandler):
    def send_json(self, code: int, data: dict) -> None:
        raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/api/status", "/api/execution-v3/status"}:
            self.send_json(200, payload())
            return
        if path == "/":
            path = "/index.html"
        static = safe_static_path(path)
        if not static or not static.exists() or not static.is_file():
            self.send_json(404, {"ok": False, "error": "not_found"})
            return
        raw = static.read_bytes()
        ctype = mimetypes.guess_type(str(static))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


def main() -> None:
    DASHBOARD.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"execution_layer_v3_dashboard listening on http://{HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
