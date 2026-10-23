from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from binance_client_layer.gateway.client import BinanceGatewayClient  # noqa: E402
from binance_client_layer.gateway.symbol_settings import compare_symbol_settings, find_position_risk_row  # noqa: E402

OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_dry_run.json"


def load_settings() -> dict:
    p = ROOT / "config" / "settings.json"
    return json.loads(p.read_text())


def load_latest_symbols_from_order_intents(limit: int = 200) -> list[str]:
    p = ROOT / "runtime" / "order_intents.jsonl"
    if not p.exists():
        return []

    lines = p.read_text(errors="ignore").splitlines()[-limit:]
    symbols = []
    seen = set()

    for line in reversed(lines):
        try:
            row = json.loads(line)
        except Exception:
            continue
        sym = str(row.get("symbol") or "").upper()
        if sym and sym not in seen:
            symbols.append(sym)
            seen.add(sym)

    return list(reversed(symbols))


def target_from_settings(settings: dict) -> tuple[str, int]:
    risk = settings.get("risk") if isinstance(settings.get("risk"), dict) else {}
    margin_type = str(risk.get("margin_type") or settings.get("margin_type") or "ISOLATED").upper()
    lev = risk.get("leverage") or settings.get("leverage") or 10
    return margin_type, int(lev)


ap = argparse.ArgumentParser()
ap.add_argument("--symbols", default="", help="Comma-separated symbols. If empty, use recent order_intents.")
ap.add_argument("--target-margin-type", default="")
ap.add_argument("--target-leverage", type=int, default=0)
args = ap.parse_args()

settings = load_settings()
default_margin_type, default_leverage = target_from_settings(settings)

target_margin_type = args.target_margin_type.upper() if args.target_margin_type else default_margin_type
target_leverage = int(args.target_leverage or default_leverage)

symbols = [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
if not symbols:
    symbols = load_latest_symbols_from_order_intents(limit=200)

client = BinanceGatewayClient(ROOT)
pos = client.position_risk()
pos_data = pos.get("data") if pos.get("ok") else []

rows = []
for sym in symbols:
    risk_row = find_position_risk_row(pos_data, sym)
    rows.append(compare_symbol_settings(sym, target_margin_type, target_leverage, risk_row))

summary = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "mode": "read_only_dry_run",
    "exchange_write": False,
    "core_state_write": False,
    "target_margin_type": target_margin_type,
    "target_leverage": target_leverage,
    "symbols_checked": len(rows),
    "ready_count": sum(1 for x in rows if x.get("ready")),
    "not_ready_count": sum(1 for x in rows if not x.get("ready")),
    "entry_allowed_count": sum(1 for x in rows if x.get("entry_allowed")),
    "entry_blocked_count": sum(1 for x in rows if not x.get("entry_allowed")),
    "position_risk_status": {
        "ok": pos.get("ok"),
        "class": pos.get("class"),
        "http_status": pos.get("http_status"),
    },
    "rows": rows,
}

OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(summary, indent=2, ensure_ascii=False))
