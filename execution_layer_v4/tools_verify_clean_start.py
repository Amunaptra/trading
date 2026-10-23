#!/usr/bin/env python3
import json
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path("/srv/ai-server/trading")

snap = json.load(urllib.request.urlopen("http://127.0.0.1:8094/api/snapshot", timeout=10))
print("snapshot_counts", snap.get("counts"))
print("reset_marker", snap.get("reset_marker"))
print("db_summary", (snap.get("db_read_model") or {}).get("summary"))

for rel in [
    "execution_layer_v4/runtime/positions_state.json",
    "signal_layer/runtime/shadow_positions.json",
    "research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json",
]:
    path = ROOT / rel
    data = json.load(open(path, encoding="utf-8"))
    positions = data.get("positions") or []
    print(rel, "count=", data.get("count"), "positions_len=", len(positions), "reset=", data.get("reset"))

for rel in [
    "execution_layer_v4/runtime/closed_trades.jsonl",
    "research_lab/rooms/llm_signal_trader_lab/runtime/paper_closed_trades.jsonl",
    "signal_layer/data/shadow_events.jsonl",
]:
    path = ROOT / rel
    print(rel, "exists=", path.exists(), "size=", path.stat().st_size if path.exists() else None)

sys.path.insert(0, str(ROOT / "execution_layer_v4/src"))
from binance_client import BinanceClient

settings = json.load(open(ROOT / "execution_layer_v4/config/settings.json", encoding="utf-8"))
client = BinanceClient(settings)
pos = client.position_risk()
orders = client.open_orders()
algos = client.open_algo_orders()
open_pos = [
    (row.get("symbol"), row.get("positionAmt"), row.get("unRealizedProfit"))
    for row in (pos.get("data") or [])
    if str(row.get("positionAmt")) not in ("0", "0.0", "0.00", "0.000")
]
print("exchange_open_positions", len(open_pos), open_pos)
print("exchange_open_orders", orders.get("ok"), len(orders.get("data") or []), orders.get("error"))
print("exchange_open_algos", algos.get("ok"), len(algos.get("data") or []), algos.get("error"))

