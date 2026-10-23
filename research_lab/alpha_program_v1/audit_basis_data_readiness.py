from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write, month_range
from .models import canonical_sha256


S3_ENDPOINT = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
S3_NAMESPACE = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
TIMEFRAME = "5m"


def parse_s3_listing(payload: bytes) -> dict[str, Any]:
    root = ET.fromstring(payload)
    contents = []
    for item in root.findall("s3:Contents", S3_NAMESPACE):
        key = item.findtext("s3:Key", default="", namespaces=S3_NAMESPACE)
        size = int(item.findtext("s3:Size", default="0", namespaces=S3_NAMESPACE))
        contents.append({"key": key, "bytes": size})
    prefixes = [
        item.findtext("s3:Prefix", default="", namespaces=S3_NAMESPACE)
        for item in root.findall("s3:CommonPrefixes", S3_NAMESPACE)
    ]
    return {
        "contents": contents,
        "prefixes": prefixes,
        "is_truncated": root.findtext("s3:IsTruncated", default="false", namespaces=S3_NAMESPACE).lower()
        == "true",
    }


def s3_list(prefix: str, *, delimiter: str = "/", timeout: float = 30.0) -> dict[str, Any]:
    query = urllib.parse.urlencode({"delimiter": delimiter, "prefix": prefix, "max-keys": "1000"})
    request = urllib.request.Request(f"{S3_ENDPOINT}?{query}", headers={"User-Agent": "trading-research-audit/1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        listing = parse_s3_listing(response.read())
    if listing["is_truncated"]:
        raise RuntimeError(f"S3 listing unexpectedly truncated: {prefix}")
    return listing


def expected_archive_keys(kind: str, symbol: str, months: Iterable[str]) -> list[str]:
    if kind == "fundingRate":
        root = f"data/futures/um/monthly/{kind}/{symbol}"
        return [f"{root}/{symbol}-{kind}-{month}.zip" for month in months]
    if kind == "spot_klines":
        root = f"data/spot/monthly/klines/{symbol}/{TIMEFRAME}"
        return [f"{root}/{symbol}-{TIMEFRAME}-{month}.zip" for month in months]
    if kind == "bookTicker":
        root = f"data/futures/um/monthly/{kind}/{symbol}"
        return [f"{root}/{symbol}-{kind}-{month}.zip" for month in months]
    root = f"data/futures/um/monthly/{kind}/{symbol}/{TIMEFRAME}"
    return [f"{root}/{symbol}-{TIMEFRAME}-{month}.zip" for month in months]


def prefix_for(kind: str, symbol: str) -> str:
    if kind == "spot_klines":
        return f"data/spot/monthly/klines/{symbol}/{TIMEFRAME}/"
    if kind in {"fundingRate", "bookTicker"}:
        return f"data/futures/um/monthly/{kind}/{symbol}/"
    return f"data/futures/um/monthly/{kind}/{symbol}/{TIMEFRAME}/"


def summarize_component(kind: str, symbols: list[str], months: list[str]) -> dict[str, Any]:
    expected = {key for symbol in symbols for key in expected_archive_keys(kind, symbol, months)}
    with ThreadPoolExecutor(max_workers=min(10, len(symbols))) as pool:
        listings = list(pool.map(lambda symbol: s3_list(prefix_for(kind, symbol)), symbols))
    rows = [row for listing in listings for row in listing["contents"] if row["key"].endswith(".zip")]
    available = {row["key"]: row["bytes"] for row in rows if row["key"] in expected}
    all_archives = sorted(
        (row for listing in listings for row in listing["contents"] if row["key"].endswith(".zip")),
        key=lambda row: row["key"],
    )
    return {
        "expected_archives": len(expected),
        "available_archives": len(available),
        "available_bytes": sum(available.values()),
        "complete": len(available) == len(expected),
        "missing_sample": sorted(expected - set(available))[:5],
        "latest_available_key_sample": [row["key"] for row in all_archives[-3:]],
    }


def evaluate_readiness(components: dict[str, dict[str, Any]], spot_categories: set[str], um_categories: set[str]) -> dict[str, Any]:
    candle_inputs = all(
        components[name]["complete"]
        for name in ("perpetual_mark", "index_price", "premium_index", "spot_price", "funding_schedule")
    )
    executable_inputs = {
        "perpetual_executable_bid_ask": components["perpetual_book_ticker"]["complete"],
        "spot_executable_bid_ask": "data/spot/monthly/bookTicker/" in spot_categories,
        "perpetual_depth": "data/futures/um/monthly/bookDepth/" in um_categories,
        "spot_depth": "data/spot/monthly/bookDepth/" in spot_categories,
    }
    blockers = [name for name, ready in executable_inputs.items() if not ready]
    return {
        "candle_and_funding_inputs_complete": candle_inputs,
        "executable_inputs": executable_inputs,
        "hard_blockers": blockers,
        "development_authorized": candle_inputs and not blockers,
        "classification": "READY_FOR_DEVELOPMENT" if candle_inputs and not blockers else "BLOCKED_DATA_NOT_READY",
        "outcome_runs": 0,
    }


def run_audit(symbols: list[str], months: list[str]) -> dict[str, Any]:
    mapping = {
        "perpetual_mark": "markPriceKlines",
        "index_price": "indexPriceKlines",
        "premium_index": "premiumIndexKlines",
        "spot_price": "spot_klines",
        "funding_schedule": "fundingRate",
        "perpetual_book_ticker": "bookTicker",
    }
    components = {name: summarize_component(kind, symbols, months) for name, kind in mapping.items()}
    um_root = s3_list("data/futures/um/monthly/")
    spot_root = s3_list("data/spot/monthly/")
    readiness = evaluate_readiness(components, set(spot_root["prefixes"]), set(um_root["prefixes"]))
    report: dict[str, Any] = {
        "schema_version": "BasisDataReadinessAuditV1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "candidate_id": "HYP-PERP-BASIS-CONVERGENCE-0005-V0",
        "candidate_spec_sha256": "b53c4be25e5593408391c2692406209d9e01f0e98fa95417b5dab00c360bbe48",
        "runtime_authority": "NONE",
        "partition": "DEVELOPMENT_ONLY_NOT_READ",
        "scope": {"symbols": symbols, "months": months, "timeframe": TIMEFRAME},
        "source": S3_ENDPOINT,
        "components": components,
        "archive_categories": {
            "futures_um_monthly": sorted(um_root["prefixes"]),
            "spot_monthly": sorted(spot_root["prefixes"]),
        },
        "readiness": readiness,
        "decision": {
            "download_authorized": False,
            "reason": "Required executable bid/ask and both-leg depth evidence is absent for the frozen Development window.",
            "no_substitution": "OHLC, mark, index, premium, trades or aggregate trades are not executable BBO/depth evidence.",
        },
    }
    report["manifest_payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit official data readiness for the frozen perp-spot basis candidate")
    parser.add_argument("--start-month", default="2025-02")
    parser.add_argument("--end-month", default="2025-12")
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    symbols = sorted({value.strip().upper() for value in args.symbols.split(",") if value.strip()})
    report = run_audit(symbols, month_range(args.start_month, args.end_month))
    _atomic_write(args.manifest, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({
        "manifest": str(args.manifest),
        "classification": report["readiness"]["classification"],
        "hard_blockers": report["readiness"]["hard_blockers"],
        "manifest_payload_sha256": report["manifest_payload_sha256"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
