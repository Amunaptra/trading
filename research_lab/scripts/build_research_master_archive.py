#!/usr/bin/env python3
import json
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd


READ_MODEL = Path(
    "/srv/ai-server/trading/research_lab/reports/"
    "shadow_closed_db_read_model.json"
)

OUT_FILE = Path(
    "/srv/ai-server/trading/research_lab/reports/"
    "research_trade_archive_master.jsonl"
)


WIN_OUTCOMES = {
    "won_tp2",
    "won_tp1_be_stop",
    "won_profit_lock_stop",
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def normalize_trade(p, source_name):
    entry = p.get("entry") or p.get("entry_price")
    stop = p.get("stop") or p.get("stop_price")
    tp1 = p.get("tp1") or p.get("tp1_price")
    tp2 = p.get("tp2") or p.get("tp2_price")

    realized = (
        p.get("realized_pct_est")
        if p.get("realized_pct_est") is not None
        else p.get("realized_pct")
    )

    row = {
        "archive_source": source_name,
        "archive_created_at": now_iso(),

        "symbol": str(p.get("symbol", "")).upper(),
        "engine": p.get("engine"),
        "side": p.get("side"),

        "status": p.get("status"),
        "outcome": p.get("outcome"),

        "opened_at": p.get("opened_at") or p.get("created_at"),
        "closed_at": p.get("closed_at") or p.get("updated_at"),

        "entry_price": entry,
        "stop_price": stop,
        "tp1_price": tp1,
        "tp2_price": tp2,
        "exit_price": (
            p.get("exit_price")
            or p.get("last_price")
            or p.get("close_price")
        ),

        "realized_pct": realized,
        "unrealized_pct": p.get("unrealized_pct"),
        "locked_pct": p.get("locked_pct"),

        "tp1_hit": p.get("tp1_hit"),
        "tp2_hit": p.get("tp2_hit"),

        "risk_level": p.get("risk_level"),
        "confidence": p.get("confidence"),

        "forecast_alignment": p.get("forecast_alignment"),
        "forecast_direction": p.get("forecast_direction"),

        "raw": p,
    }

    return row


def trade_key(r):
    return "|".join([
        str(r.get("symbol", "")),
        str(r.get("engine", "")),
        str(r.get("side", "")),
        str(r.get("opened_at", "")),
        str(r.get("closed_at", "")),
        str(r.get("outcome", "")),
    ])


def extract_from_read_model(read_model_path, source_name):
    if not read_model_path.exists():
        print(f"Warning: Read model not found at {read_model_path}")
        return []
    try:
        data = json.loads(read_model_path.read_text(encoding="utf-8"))
        recent = data.get("recent_closed") or []
        rows = []
        for p in recent:
            if not isinstance(p, dict):
                continue
            row = normalize_trade(p, source_name)
            if row["symbol"]:
                rows.append(row)
        return rows
    except Exception as e:
        print(f"Error reading read model file: {e}")
        return []


def main():
    all_rows = []

    # Database-backed read model'den verileri çekiyoruz
    all_rows.extend(
        extract_from_read_model(
            READ_MODEL,
            "db_read_model"
        )
    )

    dedup = {}

    for r in all_rows:
        dedup[trade_key(r)] = r

    rows = list(dedup.values())

    df = pd.DataFrame(rows)

    if df.empty:
        OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        OUT_FILE.write_text("", encoding="utf-8")
        print("===== MASTER ARCHIVE BUILT =====")
        print("output:", OUT_FILE)
        print("rows:", 0)
        print("wins:", 0)
        print("losses:", 0)
        print("winrate_pct:", None)
        print("note: no closed production trades yet; empty archive written")
        return

    df["opened_dt"] = pd.to_datetime(df["opened_at"], utc=True, errors="coerce")
    df["closed_dt"] = pd.to_datetime(df["closed_at"], utc=True, errors="coerce")

    df["realized_pct"] = (
        pd.to_numeric(df["realized_pct"], errors="coerce")
        .fillna(0.0)
    )

    df["is_win"] = df["outcome"].isin(WIN_OUTCOMES)
    df["is_loss"] = (
        (df["outcome"] == "lost")
        | (df["realized_pct"] < 0)
    )

    df = df.sort_values(
        ["opened_dt", "closed_dt"],
        ascending=True,
    )

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    write_df = df.drop(columns=["opened_dt", "closed_dt"], errors="ignore").copy()

    with OUT_FILE.open("w", encoding="utf-8") as f:
        for row in write_df.to_dict(orient="records"):
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    print("===== MASTER ARCHIVE BUILT =====")
    print("output:", OUT_FILE)
    print("rows:", len(df))
    print("wins:", int(df["is_win"].sum()))
    print("losses:", int(df["is_loss"].sum()))
    print("winrate_pct:", round(float(df["is_win"].mean() * 100), 3))

    print()
    print("by_engine:")
    print(
        df.groupby("engine")
        .agg(
            total=("symbol", "count"),
            wins=("is_win", "sum"),
            avg_return=("realized_pct", "mean"),
        )
        .round(4)
        .sort_values("avg_return", ascending=False)
        .to_string()
    )


if __name__ == "__main__":
    main()
