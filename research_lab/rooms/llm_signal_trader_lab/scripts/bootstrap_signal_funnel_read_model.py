#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def compact_report(report: dict) -> dict:
    skill_layer = report.get("skill_layer") if isinstance(report.get("skill_layer"), dict) else {}
    return {
        "schema_version": "llm_signal_funnel_event_v1",
        "generated_at": report.get("generated_at"),
        "model": report.get("model"),
        "candidate_count": len(skill_layer.get("market_pack_summary") or []),
        "signals": [
            {
                "id": row.get("id"),
                "created_at": row.get("created_at"),
                "symbol": row.get("symbol"),
                "timeframe": row.get("timeframe"),
                "side": row.get("side"),
                "source": row.get("source"),
            }
            for row in (report.get("signals") or [])
            if isinstance(row, dict)
        ],
        "market_pairs": [
            {
                "symbol": row.get("symbol"),
                "timeframe": row.get("timeframe"),
            }
            for row in (skill_layer.get("market_pack_summary") or [])
            if isinstance(row, dict)
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    temp = args.target.with_suffix(args.target.suffix + ".tmp")
    rows_written = 0
    temp.parent.mkdir(parents=True, exist_ok=True)
    with args.source.open("r", encoding="utf-8", errors="ignore") as source, temp.open(
        "w", encoding="utf-8"
    ) as target:
        for line in source:
            try:
                report = json.loads(line)
            except Exception:
                continue
            if not isinstance(report, dict):
                continue
            target.write(json.dumps(compact_report(report), ensure_ascii=False, separators=(",", ":")) + "\n")
            rows_written += 1
    temp.replace(args.target)
    print(json.dumps({"ok": True, "rows_written": rows_written, "target": str(args.target)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
