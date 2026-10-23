from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import submit_entry_once as submit_mod  # noqa: E402
from gateway_prepare_output import parse_gateway_prepare_output  # noqa: E402

SETTINGS = ROOT / "config" / "settings.json"
CANDIDATES = ROOT / "runtime" / "execution_candidates.json"
STATE = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_state.json"
OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_prepare_current_candidates_result.json"
BLOCKLIST = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_blocklist.json"

settings = json.loads(SETTINGS.read_text())
candidate_doc = json.loads(CANDIDATES.read_text()) if CANDIDATES.exists() else {}
candidates = candidate_doc.get("candidates") if isinstance(candidate_doc, dict) else []

def load_blocklist() -> set[str]:
    if not BLOCKLIST.exists():
        return set()
    try:
        d = json.loads(BLOCKLIST.read_text())
    except Exception:
        return set()
    if isinstance(d, list):
        return {str(x).upper() for x in d}
    if isinstance(d, dict):
        return {str(x).upper() for x in d.get("symbols", [])}
    return set()

blocklisted_symbols = load_blocklist()

targets = []
seen = set()

for c in candidates or []:
    try:
        intent = submit_mod.build_intent(settings, c)
    except Exception as e:
        targets.append({
            "symbol": str(c.get("symbol") or "").upper(),
            "ok": False,
            "stage": "build_intent",
            "error": repr(e),
        })
        continue

    symbol = str(intent.get("symbol") or "").upper()
    margin_type = str(intent.get("margin_type") or "ISOLATED").upper()
    leverage = int(intent.get("leverage"))

    if symbol in blocklisted_symbols:
        targets.append({
            "symbol": symbol,
            "ok": False,
            "stage": "blocklist",
            "reason": "symbol_blocklisted",
            "target_margin_type": margin_type,
            "target_leverage": leverage,
            "side": intent.get("side"),
            "engine": intent.get("engine"),
            "timeframe": intent.get("timeframe"),
        })
        continue

    key = (symbol, margin_type, leverage)
    if key in seen:
        continue
    seen.add(key)

    targets.append({
        "symbol": symbol,
        "target_margin_type": margin_type,
        "target_leverage": leverage,
        "side": intent.get("side"),
        "engine": intent.get("engine"),
        "timeframe": intent.get("timeframe"),
        "notional_usdt": str(intent.get("notional_usdt")),
        "margin_usdt": str(intent.get("margin_usdt")),
        "client_order_id": ((intent.get("orders") or {}).get("entry") or {}).get("newClientOrderId"),
        "ok": True,
    })

results = []
prepare_payloads = {}

state = json.loads(STATE.read_text()) if STATE.exists() else {"symbols": {}}
symbols = state.get("symbols")
if not isinstance(symbols, dict):
    symbols = {}
    state["symbols"] = symbols


def normalize_margin_type(value: object) -> str:
    text = str(value or "").upper()
    return "CROSSED" if text == "CROSS" else text


def ready_state_matches(target: dict) -> bool:
    row = symbols.get(str(target.get("symbol") or "").upper())
    if not isinstance(row, dict):
        return False
    if row.get("status") != "READY" or row.get("entry_allowed") is not True:
        return False
    if normalize_margin_type(row.get("target_margin_type")) != normalize_margin_type(target.get("target_margin_type")):
        return False
    if normalize_margin_type(row.get("actual_margin_type")) != normalize_margin_type(target.get("target_margin_type")):
        return False
    try:
        target_leverage = int(target.get("target_leverage"))
        row_target_leverage = int(row.get("target_leverage"))
        row_actual_leverage = int(row.get("actual_leverage"))
    except Exception:
        return False
    return row_target_leverage == target_leverage and row_actual_leverage == target_leverage

for t in targets:
    if not t.get("ok"):
        results.append(t)
        continue

    key = (
        str(t.get("symbol") or "").upper(),
        str(t.get("target_margin_type") or "").upper(),
        int(t.get("target_leverage") or 0),
    )

    if ready_state_matches(t):
        results.append({
            **t,
            "prepare_returncode": 0,
            "prepare_stdout_tail": "",
            "prepare_stderr_tail": "",
            "prepare_ok": True,
            "prepare_skipped": True,
            "prepare_skip_reason": "gateway_symbol_settings_already_ready",
        })
        continue

    cmd = [
        sys.executable,
        str(ROOT / "binance_client_layer" / "scripts" / "gateway_prepare_one_symbol.py"),
        "--symbol", t["symbol"],
        "--target-margin-type", t["target_margin_type"],
        "--target-leverage", str(t["target_leverage"]),
        "--apply",
    ]

    proc = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True)
    parsed_output = parse_gateway_prepare_output(proc.stdout)
    prepare_payloads[key] = parsed_output
    process_ok = proc.returncode == 0
    item = {
        **t,
        "prepare_returncode": proc.returncode,
        "prepare_stdout_tail": proc.stdout[-4000:],
        "prepare_stderr_tail": proc.stderr[-4000:],
        "prepare_process_ok": process_ok,
        "prepare_parse_ok": isinstance(parsed_output, dict),
        "prepare_ok": process_ok and isinstance(parsed_output, dict),
    }
    if process_ok and parsed_output is None:
        item["prepare_error"] = "prepare_stdout_invalid_json"
    results.append(item)

# Build a fresh state for the candidate target leverage.
# Existing builder is target-param based, so rebuild once per distinct target leverage would overwrite.
# For submit preflight, we update just the current candidate symbols in the current gateway state
# from the prepare_one_symbol output when available. Already-ready symbols are kept as-is.

for r in results:
    if not r.get("prepare_ok"):
        continue

    key = (
        str(r.get("symbol") or "").upper(),
        str(r.get("target_margin_type") or "").upper(),
        int(r.get("target_leverage") or 0),
    )
    parsed = prepare_payloads.get(key)

    after = (parsed or {}).get("after") if isinstance(parsed, dict) else None
    if not isinstance(after, dict):
        continue

    ready = bool(after.get("ready"))
    block_reason = after.get("block_reason")
    status = "READY" if ready else "NOT_READY"

    symbols[r["symbol"]] = {
        "symbol": r["symbol"],
        "status": status,
        "entry_allowed": ready,
        "target_margin_type": after.get("target_margin_type"),
        "target_leverage": after.get("target_leverage"),
        "actual_margin_type": after.get("actual_margin_type"),
        "actual_leverage": after.get("actual_leverage"),
        "actual_isolated": after.get("actual_isolated"),
        "leverage_match": after.get("leverage_match"),
        "margin_match": after.get("margin_match"),
        "reason": None if ready else (block_reason or "symbol_settings_not_verified"),
        "required_actions": [] if ready else (after.get("required_actions") or []),
        "source": "gateway_prepare_current_candidates",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

ready_count = sum(1 for x in symbols.values() if isinstance(x, dict) and x.get("status") == "READY")
blocked_count = sum(1 for x in symbols.values() if isinstance(x, dict) and x.get("status") == "BLOCKED")
inspect_count = sum(1 for x in symbols.values() if isinstance(x, dict) and x.get("status") == "INSPECT_REQUIRED")
not_ready_count = sum(1 for x in symbols.values() if isinstance(x, dict) and x.get("status") == "NOT_READY")

state["updated_at"] = datetime.now(timezone.utc).isoformat()
state["symbol_count"] = len(symbols)
state["ready_count"] = ready_count
state["blocked_count"] = blocked_count
state["inspect_required_count"] = inspect_count
state["not_ready_count"] = not_ready_count

submit_mod.atomic_write(STATE, state)

out = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "candidate_count": len(candidates or []),
    "target_count": len([x for x in targets if x.get("ok")]),
    "blocked_candidate_count": len([x for x in targets if x.get("stage") == "blocklist"]),
    "blocklisted_symbols": sorted(blocklisted_symbols),
    "targets": targets,
    "results": results,
    "state_file": str(STATE),
    "state_summary": {
        "symbol_count": state["symbol_count"],
        "ready_count": ready_count,
        "blocked_count": blocked_count,
        "inspect_required_count": inspect_count,
        "not_ready_count": not_ready_count,
    },
}

submit_mod.atomic_write(OUT, out)
print(json.dumps(out, indent=2, ensure_ascii=False))
