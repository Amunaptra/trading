#!/usr/bin/env python3
"""Read-only Grid Lab V2 dashboard server."""
from __future__ import annotations

import json
import mimetypes
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


LAB_ROOT = Path(os.environ.get("GRID_V2_ROOT", "/srv/ai-server/trading/grid_lab"))
STATIC_ROOT = Path(__file__).resolve().parent / "static"
STATE_PATH = LAB_ROOT / "runtime" / "grid_tracking_v2.json"
PERFORMANCE_PATH = LAB_ROOT / "runtime" / "grid_performance_v2.json"
CANDIDATES_PATH = LAB_ROOT / "runtime" / "grid_candidates.json"
CANDIDATES_V2_PATH = LAB_ROOT / "runtime" / "grid_candidates_v2.json"
EVENTS_PATH = LAB_ROOT / "runtime" / "grid_order_events_v2.jsonl"
LEGACY_STATE_PATH = LAB_ROOT / "runtime" / "grid_tracking_v1_legacy.json"
LEGACY_PERFORMANCE_PATH = LAB_ROOT / "runtime" / "grid_performance_v1_legacy.json"
LEGACY_EVENTS_PATH = LAB_ROOT / "runtime" / "grid_order_events_v1_legacy.jsonl"
PORT = int(os.environ.get("GRID_V2_UI_PORT", "8751"))
MAX_EVENT_BYTES = 256 * 1024
MAX_EVENT_LIMIT = 200


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def read_json_optional(path: Path) -> dict:
    try:
        return read_json(path)
    except FileNotFoundError:
        return {"schema_version": "grid_tracking_v1_legacy", "active": [], "closed": []}


def read_event_tail(
    path: Path, limit: int = 100, symbol: str = "", event_type: str = "",
) -> list[dict]:
    limit = max(1, min(int(limit), MAX_EVENT_LIMIT))
    symbol = symbol.upper().strip()
    event_type = event_type.strip()
    with path.open("rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        start = max(0, size - MAX_EVENT_BYTES)
        handle.seek(start)
        chunk = handle.read(MAX_EVENT_BYTES)
    if start:
        newline = chunk.find(b"\n")
        chunk = chunk[newline + 1:] if newline >= 0 else b""
    rows: list[dict] = []
    for raw in reversed(chunk.splitlines()):
        try:
            row = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if symbol and str(row.get("symbol") or "").upper() != symbol:
            continue
        if event_type and row.get("event_type") != event_type:
            continue
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def dashboard_payload() -> dict:
    state = read_json(STATE_PATH)
    performance = read_json(PERFORMANCE_PATH)
    candidates = read_json(CANDIDATES_PATH)
    candidates_v2 = read_json(CANDIDATES_V2_PATH)
    legacy_state = read_json_optional(LEGACY_STATE_PATH)
    legacy_performance = read_json_optional(LEGACY_PERFORMANCE_PATH)
    return {
        "ok": True,
        "served_at": datetime.now(timezone.utc).isoformat(),
        "state": state,
        "performance": performance,
        "candidates": candidates,
        "candidates_v2": candidates_v2,
        "legacy_state": legacy_state,
        "legacy_performance": legacy_performance,
        "contract": {
            "mode": "paper_public_market_data_no_orders",
            "candidate_source": "grid_candidates_v2",
            "legacy_source": "frozen_v1_tracker_cutover_snapshot",
            "event_tail_max_bytes": MAX_EVENT_BYTES,
            "event_limit": MAX_EVENT_LIMIT,
        },
    }


class GridV2Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    server_version = "GridLabV2UI/1.0"

    def _headers(self, status: int, content_type: str, length: int) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'",
        )
        self.end_headers()

    def _json(self, value: object, status: int = 200) -> None:
        body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def _error(self, exc: Exception) -> None:
        self._json({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 503)

    def _static(self, name: str) -> None:
        allowed = {"index.html", "app.js", "styles.css"}
        if name not in allowed:
            self.send_error(404)
            return
        path = STATIC_ROOT / name
        try:
            body = path.read_bytes()
        except OSError as exc:
            self._error(exc)
            return
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type == "application/javascript":
            content_type += "; charset=utf-8"
        self._headers(200, content_type, len(body))
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/dashboard":
                self._json(dashboard_payload())
                return
            if parsed.path == "/api/events":
                query = parse_qs(parsed.query)
                cohort = query.get("cohort", ["v2"])[0]
                event_path = LEGACY_EVENTS_PATH if cohort == "v1_legacy" else EVENTS_PATH
                rows = read_event_tail(
                    event_path,
                    int(query.get("limit", ["100"])[0]),
                    query.get("symbol", [""])[0],
                    query.get("type", [""])[0],
                )
                self._json({"ok": True, "events": rows, "count": len(rows)})
                return
            if parsed.path == "/healthz":
                state = read_json(STATE_PATH)
                self._json({
                    "ok": True,
                    "service": "grid-lab-ui-v2",
                    "state_updated_at": state.get("updated_at"),
                    "active_count": len(state.get("active") or []),
                    "candidate_source": state.get("candidate_source"),
                    "legacy_active_count": len(read_json_optional(LEGACY_STATE_PATH).get("active") or []),
                })
                return
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self._error(exc)
            return
        if parsed.path in ("/", "/index.html"):
            self._static("index.html")
        elif parsed.path == "/favicon.ico":
            self._headers(204, "image/x-icon", 0)
        elif parsed.path == "/app.js":
            self._static("app.js")
        elif parsed.path == "/styles.css":
            self._static("styles.css")
        else:
            self.send_error(404)

    def log_message(self, fmt: str, *args: object) -> None:
        if args and str(args[1]).startswith("5"):
            super().log_message(fmt, *args)


def main() -> None:
    print(f"[grid-lab-ui-v2] listening on 0.0.0.0:{PORT}", flush=True)
    GridV2Server(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
