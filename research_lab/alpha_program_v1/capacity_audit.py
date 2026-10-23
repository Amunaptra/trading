from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

from .feature_engine import align_completed_4h, build_causal_features
from .models import canonical_sha256


KLINE_COLUMNS = ("open_time", "close_time", "open", "high", "low", "close", "volume")


def _paths(root: Path, symbol: str, timeframe: str) -> list[Path]:
    return sorted(
        (root / "klines" / f"symbol={symbol}" / f"timeframe={timeframe}").glob(
            "year=*/month=*/data.parquet"
        )
    )


def list_symbols(root: Path) -> list[str]:
    symbols: list[str] = []
    for path in (root / "klines").glob("symbol=*"):
        symbol = path.name.split("=", 1)[1]
        if _paths(root, symbol, "1h") and _paths(root, symbol, "4h"):
            symbols.append(symbol)
    return sorted(symbols)


def load_bars(root: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:  # pragma: no cover - server runtime dependency
        raise RuntimeError("pyarrow is required only for parquet-backed capacity runs") from exc
    frames: list[pd.DataFrame] = []
    for path in _paths(root, symbol, timeframe):
        available = set(pq.ParquetFile(path).schema_arrow.names)
        columns = [column for column in KLINE_COLUMNS if column in available]
        frames.append(pq.ParquetFile(path).read(columns=columns).to_pandas())
    if not frames:
        return pd.DataFrame(columns=KLINE_COLUMNS)
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.sort_values(["open_time", "close_time"]).drop_duplicates("open_time", keep="last")
    return frame.reset_index(drop=True)


def _partition(close_time: int, start: int, end: int) -> str:
    span = end - start + 1
    ratio = (close_time - start) / span
    if ratio < 0.60:
        return "development"
    if ratio < 0.80:
        return "validation"
    return "holdout"


def count_episode_capacity(aligned: pd.DataFrame, threshold: float = 0.40) -> list[dict[str, Any]]:
    """Count flat-to-flat score episodes; no PnL, fill or promotion inference."""
    if aligned.empty:
        return []
    start = int(aligned["close_time"].min())
    end = int(aligned["close_time"].max())
    position: str | None = None
    entry_time = 0
    entry_partition = ""
    cooldown_until = 0
    episodes: list[dict[str, Any]] = []
    max_hold_ms = 336 * 3_600_000
    for _, row in aligned.iterrows():
        now = int(row["close_time"])
        score = row.get("trend.score")
        score_4h = row.get("4h.trend.score")
        core_valid = row.get("core.valid", False)
        core_4h_valid = row.get("4h.core.valid", False)
        shock = row.get("shock.state", False)
        if pd.isna(score) or pd.isna(score_4h):
            continue
        score = float(score)
        if position is not None:
            crossed = (position == "LONG" and score < 0) or (position == "SHORT" and score > 0)
            timed_out = now - entry_time >= max_hold_ms
            if crossed or timed_out:
                episodes.append(
                    {
                        "side": position,
                        "entry_time": entry_time,
                        "exit_time": now,
                        "partition": entry_partition,
                        "exit_reason": "ZERO_CROSS" if crossed else "MAX_HOLD",
                    }
                )
                position = None
                cooldown_until = now + 3_600_000
            continue
        if now < cooldown_until or not bool(core_valid) or not bool(core_4h_valid) or bool(shock):
            continue
        if score >= threshold:
            position = "LONG"
        elif score <= -threshold:
            position = "SHORT"
        else:
            continue
        entry_time = now
        entry_partition = _partition(now, start, end)
    return episodes


def run_capacity_audit(data_root: Path, symbols: list[str]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    coverage: list[dict[str, Any]] = []
    for symbol in symbols:
        try:
            one_raw = load_bars(data_root, symbol, "1h")
            four_raw = load_bars(data_root, symbol, "4h")
            if one_raw.empty or four_raw.empty:
                continue
            one = build_causal_features(one_raw, "1h")
            four = build_causal_features(four_raw, "4h")
            aligned = align_completed_4h(one, four)
            episodes = count_episode_capacity(aligned)
            for episode in episodes:
                rows.append({"symbol": symbol, **episode})
            coverage.append(
                {
                    "symbol": symbol,
                    "bars_1h": len(one),
                    "bars_4h": len(four),
                    "first_close": int(one["close_time"].min()),
                    "last_close": int(one["close_time"].max()),
                }
            )
        except Exception as exc:
            errors.append({"symbol": symbol, "error": repr(exc)})
    counts = Counter(row["partition"] for row in rows)
    sides = Counter(row["side"] for row in rows)
    report: dict[str, Any] = {
        "schema_version": "TrendV0CapacityAuditV1",
        "status": "NOT_PROMOTION_ELIGIBLE",
        "purpose": "episode capacity only; no fills, PnL, costs, funding or liquidity rank",
        "universe_label": "CURRENT-ARCHIVE HISTORICAL SAMPLE; NOT SURVIVORSHIP-FREE",
        "symbols_requested": symbols,
        "symbols_with_coverage": len(coverage),
        "episode_count": len(rows),
        "partition_counts": dict(sorted(counts.items())),
        "side_counts": dict(sorted(sides.items())),
        "coverage": coverage,
        "errors": errors,
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,AVAXUSDT,BNBUSDT,ADAUSDT,DOGEUSDT,LINKUSDT,SUIUSDT,XRPUSDT")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    symbols = [value.strip().upper() for value in args.symbols.split(",") if value.strip()]
    report = run_capacity_audit(args.data_root, symbols)
    payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
