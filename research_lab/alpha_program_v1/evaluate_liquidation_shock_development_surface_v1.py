"""Evaluate the frozen Hyperliquid-to-Binance Development execution surface."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .historical_dataset import KLINE_COLUMNS, load_monthly_funding
from .spec_liquidation_shock_development_surface_v1 import build_spec

FIVE_MINUTES_MS = 300_000
FIFTEEN_MINUTES_MS = 900_000


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_spec(path: Path) -> dict[str, Any]:
    sealed = json.loads(path.read_text(encoding="utf-8"))
    claimed = sealed.pop("spec_payload_sha256")
    actual = hashlib.sha256(json.dumps(sealed, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    sealed["spec_payload_sha256"] = claimed
    if actual != claimed or sealed != build_spec():
        raise RuntimeError("liquidation-shock surface spec seal mismatch")
    return sealed


def _read_kline_zip(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if len(members) != 1:
            raise ValueError(f"expected one CSV in {path}")
        with archive.open(members[0]) as handle:
            frame = pd.read_csv(io.BytesIO(handle.read()))
    if tuple(frame.columns) != KLINE_COLUMNS:
        raise ValueError(f"unexpected 5m kline columns in {path}")
    return frame


def load_5m(root: Path, symbol: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    base = root / "data_lake/raw/binance_um/monthly/klines" / symbol / "5m"
    frames = [_read_kline_zip(path) for path in sorted(base.glob(f"{symbol}-5m-*.zip"))]
    if not frames:
        raise RuntimeError(f"no Binance 5m archives for {symbol}")
    frame = pd.concat(frames, ignore_index=True)
    for column in ("open_time", "close_time"):
        frame[column] = pd.to_numeric(frame[column], errors="raise").astype("int64")
    for column in ("open", "high", "low", "close"):
        frame[column] = pd.to_numeric(frame[column], errors="raise").astype("float64")
    frame = frame[(frame["open_time"] >= start_ms) & (frame["open_time"] <= end_ms)].copy()
    frame = frame.sort_values("open_time").drop_duplicates("open_time", keep="last").reset_index(drop=True)
    return frame


def _exact_row(frame: pd.DataFrame, open_time: int) -> pd.Series | None:
    match = frame.loc[frame["open_time"] == open_time]
    return None if match.empty else match.iloc[0]


def _funding_bps(funding: pd.DataFrame, bars: pd.DataFrame, entry_time: int, exit_time: int, entry_price: float) -> tuple[float, float]:
    events = funding[(funding["timestamp"] > entry_time) & (funding["timestamp"] <= exit_time)]
    base = stress = 0.0
    close_times = bars["close_time"].to_numpy(dtype="int64", copy=False)
    closes = bars["close"].to_numpy(dtype="float64", copy=False)
    for _, event in events.iterrows():
        timestamp = int(event["timestamp"])
        index = int(np.searchsorted(close_times, timestamp, side="right")) - 1
        mark = entry_price if index < 0 else float(closes[index])
        cashflow = -float(event["funding_rate"]) * mark / entry_price * 10_000.0
        base += cashflow
        stress += min(cashflow, 0.0)
    return base, stress


def evaluate_event(event: dict[str, Any], bars: pd.DataFrame, funding: pd.DataFrame, horizons: list[int]) -> list[dict[str, Any]]:
    trigger_start = int(event["trigger_bin_starts_ms"][0])
    entry_time = trigger_start + FIFTEEN_MINUTES_MS
    entry_bar = _exact_row(bars, entry_time)
    if entry_bar is None:
        return []
    entry_price = float(entry_bar["open"])
    rows: list[dict[str, Any]] = []
    for horizon in horizons:
        exit_time = entry_time + horizon * 60_000
        exit_bar = _exact_row(bars, exit_time)
        if exit_bar is None:
            continue
        path = bars[(bars["open_time"] >= entry_time) & (bars["open_time"] < exit_time)]
        if path.empty:
            continue
        exit_price = float(exit_bar["open"])
        gross = (exit_price - entry_price) / entry_price * 10_000.0
        base_funding, stress_funding = _funding_bps(funding, bars, entry_time, exit_time, entry_price)
        rows.append(
            {
                "event_id": event["event_id"],
                "asset": event["asset"],
                "trigger_percentile": event["trigger_percentile"],
                "trigger_start_ms": trigger_start,
                "entry_time_ms": entry_time,
                "entry_price": entry_price,
                "horizon_minutes": horizon,
                "exit_time_ms": exit_time,
                "exit_price": exit_price,
                "gross_bps": gross,
                "base_net_bps": gross - 18.0 + base_funding,
                "stress_net_bps": gross - 26.0 + stress_funding,
                "funding_base_bps": base_funding,
                "mfe_bps": (float(path["high"].max()) - entry_price) / entry_price * 10_000.0,
                "mae_bps": (float(path["low"].min()) - entry_price) / entry_price * 10_000.0,
            }
        )
    return rows


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"events": 0}
    gross = np.asarray([r["gross_bps"] for r in rows], dtype=float)
    base = np.asarray([r["base_net_bps"] for r in rows], dtype=float)
    stress = np.asarray([r["stress_net_bps"] for r in rows], dtype=float)
    wins, losses = base[base > 0], base[base < 0]
    return {
        "events": len(rows),
        "mean_gross_bps": float(gross.mean()),
        "median_gross_bps": float(np.median(gross)),
        "mean_base_net_bps": float(base.mean()),
        "median_base_net_bps": float(np.median(base)),
        "mean_stress_net_bps": float(stress.mean()),
        "median_stress_net_bps": float(np.median(stress)),
        "base_hit_rate": float((base > 0).mean()),
        "base_profit_factor": float(wins.sum() / abs(losses.sum())) if len(losses) else None,
        "mean_mfe_bps": float(np.mean([r["mfe_bps"] for r in rows])),
        "mean_mae_bps": float(np.mean([r["mae_bps"] for r in rows])),
    }


def build_report(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    event_path = root / spec["source"]["event_path"]
    if _sha256(event_path) != spec["source"]["event_sha256"]:
        raise RuntimeError("event artifact SHA-256 mismatch")
    payload = json.loads(event_path.read_text(encoding="utf-8"))
    if payload.get("event_outcomes_computed") is not False:
        raise RuntimeError("preoutcome event artifact boundary violated")
    start = pd.Timestamp(spec["partition"]["start_inclusive"])
    end = pd.Timestamp(spec["partition"]["end_exclusive"])
    start_ms, end_ms = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    horizons = list(spec["time_exits"]["minutes_after_entry"])
    data: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
    for asset in spec["source"]["assets"]:
        symbol = f"{asset}USDT"
        bars = load_5m(root, symbol, start_ms - 3_600_000, end_ms)
        funding = load_monthly_funding(root, symbol, start_inclusive=spec["partition"]["start_inclusive"], end_exclusive=spec["partition"]["end_exclusive"])
        data[asset] = (bars, funding)

    records: list[dict[str, Any]] = []
    selected_events = [
        event for event in payload["events"]
        if event.get("split") == "DEVELOPMENT" and event.get("eligible_after_split_purge") is True
    ]
    for event in selected_events:
        bars, funding = data[event["asset"]]
        records.extend(evaluate_event(event, bars, funding, horizons))

    cells: dict[str, Any] = {}
    for percentile in ("0.95", "0.99"):
        for horizon in horizons:
            cell = [r for r in records if r["trigger_percentile"] == percentile and r["horizon_minutes"] == horizon]
            key = f"q{int(float(percentile)*100)}_h{horizon}m"
            cells[key] = {
                "all": _summary(cell),
                "BTC": _summary([r for r in cell if r["asset"] == "BTC"]),
                "ETH": _summary([r for r in cell if r["asset"] == "ETH"]),
            }
    report: dict[str, Any] = {
        "schema_version": "LiquidationShockDevelopmentSurfaceReportV1",
        "status": "DEVELOPMENT_EXPLORATORY_NOT_PROMOTION_ELIGIBLE",
        "runtime_authority": "NONE",
        "spec_payload_sha256": spec["spec_payload_sha256"],
        "scope": {"development_events": len(selected_events), "validation_read": False, "holdout_read": False},
        "cells": cells,
        "records": records,
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate liquidation shock Development surface")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = verify_spec(args.spec)
    report = build_report(args.root, spec)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "events": report["scope"]["development_events"], "records": len(report["records"]), "sha256": report["report_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
