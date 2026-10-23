#!/usr/bin/env python3
import json
import re
import subprocess
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path("/srv/ai-server/trading/execution_layer_v4")
OUT = ROOT / "binance_client_layer" / "runtime" / "binance_private_endpoint_regression_audit.json"

PATTERNS = [
    "positionRisk", "position_risk", "/fapi/v2/positionRisk", "/fapi/v3/positionRisk",
    "/fapi/v2/account", "/fapi/v3/account", "/fapi/v2/balance", "/fapi/v3/balance",
    "Invalid account", '"code":-1109', '"code": -1109',
    "-1007", "timeout waiting", "leverage", "recvWindow",
    "BINANCE_FUTURES_BASE_URL", "BINANCE_FUTURES_ENV_ROLE",
    "fast_exchange_snapshot", "demo_degraded_positions_state",
]

SKIP_DIRS = {".venv", "__pycache__", "node_modules"}
MAX_FILE_BYTES = 8_000_000

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def safe_read(path):
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(errors="ignore")
    except Exception:
        return None

def file_age_meta(path):
    st = path.stat()
    return {
        "path": str(path),
        "size": st.st_size,
        "mtime_utc": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
    }

def scan_files():
    hits = []
    for p in ROOT.rglob("*"):
        try:
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            if not p.is_file():
                continue
            if "/binance_client_layer/runtime/" in str(p):
                continue
            if p.suffix.lower() not in [".py", ".json", ".jsonl", ".env", ".txt", ".service", ".timer", ".path", ".sh"]:
                continue
            txt = safe_read(p)
            if txt is None:
                continue

            lines = txt.splitlines()
            for i, line in enumerate(lines, 1):
                if any(x.lower() in line.lower() for x in PATTERNS):
                    masked = re.sub(r'(API_KEY|API_SECRET|SECRET|KEY)([^=\n]*=).*', r'\1\2***MASKED***', line, flags=re.I)
                    hits.append({
                        **file_age_meta(p),
                        "line": i,
                        "match": masked[:700],
                    })
        except Exception:
            continue
    hits.sort(key=lambda x: (x["mtime_utc"], x["path"], x["line"]))
    return hits

def grep_journal_user():
    units = [
        "execution-layer-v4-signal-ready.service",
        "execution-layer-v4-manage.service",
        "execution-layer-v4-sync.service",
        "execution-layer-v4-symbol-settings.service",
        "execution-layer-v4-position-margin.service",
        "execution-layer-v4-ui.service",
    ]
    out = {}
    for u in units:
        try:
            cmd = [
                "journalctl", "--user", "-u", u,
                "--since", "2026-06-07 00:00:00",
                "--no-pager", "-o", "short-iso"
            ]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            text = r.stdout + "\n" + r.stderr
            keep = []
            for line in text.splitlines():
                low = line.lower()
                if any(x.lower() in low for x in PATTERNS):
                    keep.append(line[:1000])
            out[u] = {
                "return_code": r.returncode,
                "matched_lines": keep[-300:],
                "matched_count": len(keep),
            }
        except Exception as e:
            out[u] = {"error": str(e)}
    return out

def list_recent_relevant_files():
    candidates = []
    for p in [
        ROOT / "secrets" / "binance_futures_trade.env",
        ROOT / "config" / "settings.json",
        ROOT / "runtime" / "fast_exchange_snapshot.json",
        ROOT / "runtime" / "binance_connection_probe_20260609_093325.json",
        ROOT / "runtime" / "demo_degraded_positions_state.json",
        ROOT / "runtime" / "positions_state.json",
        ROOT / "runtime" / "lifecycle_reconcile.json",
        ROOT / "runtime" / "symbol_settings_events.jsonl",
        ROOT / "runtime" / "position_margin_events.jsonl",
        ROOT / "runtime" / "order_submit_failures.jsonl",
        ROOT / "runtime" / "execution_quality_events.jsonl",
    ]:
        if p.exists():
            candidates.append(file_age_meta(p))
    for p in (ROOT / "config").glob("settings.json.bak*"):
        candidates.append(file_age_meta(p))
    for p in (ROOT / "runtime").glob("latest_*patch_id.txt"):
        candidates.append(file_age_meta(p))
    candidates.sort(key=lambda x: x["mtime_utc"], reverse=True)
    return candidates[:200]

def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "updated_at": now_iso(),
        "version": "v4_binance_private_endpoint_regression_audit_v1",
        "write_to_exchange": False,
        "write_to_v4_core_state": False,
        "goal": "Find when account/positionRisk/balance stopped working and whether config/env/endpoint changed.",
        "recent_relevant_files": list_recent_relevant_files(),
        "file_pattern_hits": scan_files(),
        "journal_hits_since_2026_06_07": grep_journal_user(),
    }
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps({
        "updated_at": result["updated_at"],
        "recent_relevant_files": len(result["recent_relevant_files"]),
        "file_pattern_hits": len(result["file_pattern_hits"]),
        "journal_units": len(result["journal_hits_since_2026_06_07"]),
        "out": str(OUT)
    }, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
