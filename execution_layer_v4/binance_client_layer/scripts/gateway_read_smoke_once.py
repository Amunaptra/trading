from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from binance_client_layer.gateway.client import BinanceGatewayClient  # noqa: E402

OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_read_smoke.json"

client = BinanceGatewayClient(ROOT)

results = {
    "time": client.public("time"),
    "exchange_info": client.public("exchange_info", timeout=20),
    "account": client.account(),
    "balance": client.balance(),
    "position_risk": client.position_risk(),
    "open_orders": client.open_orders(),
    "open_algo_orders": client.open_algo_orders(),
}

positions = []
pr = results["position_risk"].get("data")
if isinstance(pr, list):
    for row in pr:
        try:
            if Decimal(str(row.get("positionAmt") or "0")) != 0:
                positions.append(row)
        except Exception:
            pass

summary = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "base_url": client.base_url,
    "endpoint_classes": {k: v.get("class") for k, v in results.items()},
    "endpoint_ok": {k: v.get("ok") for k, v in results.items()},
    "nonzero_position_count": len(positions),
    "nonzero_positions": positions,
    "open_order_count": len(results["open_orders"].get("data") or []) if isinstance(results["open_orders"].get("data"), list) else None,
    "open_algo_order_count": len(results["open_algo_orders"].get("data") or []) if isinstance(results["open_algo_orders"].get("data"), list) else None,
}

OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(summary, indent=2, ensure_ascii=False))
