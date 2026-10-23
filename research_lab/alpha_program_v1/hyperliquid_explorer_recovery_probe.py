from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .hyperliquid_mirror_measurement import AUTHORITY, MirrorContractError, _atomic_write
from .models import canonical_sha256


SCHEMA_VERSION = "HyperliquidExplorerRecoveryProbeV1"
EXPLORER_URL = "https://rpc.hyperliquid.xyz/explorer"
FROZEN_HEIGHT = 676_713_999
TIFFS = ("Alo", "Ioc")


def _post(payload: dict[str, Any], *, timeout: int = 30) -> dict[str, Any]:
    body = json.dumps(payload).encode()
    request = urllib.request.Request(
        EXPLORER_URL,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "trading-research-probe/1"},
        method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read().decode())
            if not isinstance(result, dict):
                raise MirrorContractError("explorer_response_not_object")
            return result
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, MirrorContractError) as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(2**attempt)
    raise MirrorContractError(f"explorer_unavailable:{last_error}")


def select_samples(block_payload: dict[str, Any]) -> list[dict[str, str]]:
    details = block_payload.get("blockDetails")
    if block_payload.get("type") != "blockDetails" or not isinstance(details, dict):
        raise MirrorContractError("block_details_missing")
    if details.get("height") != FROZEN_HEIGHT:
        raise MirrorContractError("block_height_mismatch")
    txs = details.get("txs")
    if not isinstance(txs, list):
        raise MirrorContractError("block_transactions_missing")
    selected: list[dict[str, str]] = []
    for tif in TIFFS:
        match: dict[str, str] | None = None
        for tx in txs:
            if not isinstance(tx, dict) or tx.get("error") not in (None, ""):
                continue
            action = tx.get("action")
            if not isinstance(action, dict) or action.get("type") != "order":
                continue
            orders = action.get("orders")
            if isinstance(orders, dict):
                orders = [orders]
            if not isinstance(orders, list):
                continue
            if any(
                isinstance(order, dict)
                and isinstance(order.get("t"), dict)
                and isinstance(order["t"].get("limit"), dict)
                and order["t"]["limit"].get("tif") == tif
                for order in orders
            ):
                tx_hash = tx.get("hash")
                if isinstance(tx_hash, str) and tx_hash:
                    match = {"tif": tif, "hash": tx_hash}
                    break
        if match is None:
            raise MirrorContractError(f"representative_order_missing:{tif}")
        selected.append(match)
    return selected


def summarize_tx_detail(sample: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    tx = payload.get("tx")
    if payload.get("type") != "txDetails" or not isinstance(tx, dict):
        raise MirrorContractError(f"tx_details_missing:{sample['tif']}")
    if tx.get("hash") != sample["hash"] or tx.get("block") != FROZEN_HEIGHT:
        raise MirrorContractError(f"tx_details_identity_mismatch:{sample['tif']}")
    keys = sorted(str(key) for key in tx)
    has_response = "response" in tx and tx.get("response") is not None
    has_fills = "fills" in tx and tx.get("fills") is not None
    has_events = "events" in tx and tx.get("events") is not None
    return {
        "tif": sample["tif"],
        "transaction_hash": sample["hash"],
        "top_level_keys": sorted(str(key) for key in payload),
        "transaction_keys": keys,
        "has_response": has_response,
        "has_fills": has_fills,
        "has_events": has_events,
        "has_fill_result_payload": has_response or has_fills or has_events,
    }


def run_probe(post: Callable[[dict[str, Any]], dict[str, Any]] = _post) -> dict[str, Any]:
    block = post({"height": FROZEN_HEIGHT, "type": "blockDetails"})
    samples = select_samples(block)
    summaries: list[dict[str, Any]] = []
    for index, sample in enumerate(samples):
        if index:
            time.sleep(2)
        detail = post({"hash": sample["hash"], "type": "txDetails"})
        summaries.append(summarize_tx_detail(sample, detail))
    any_fill_payload = any(row["has_fill_result_payload"] for row in summaries)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": AUTHORITY,
        "canonical": False,
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "future_outcomes_read": False,
        "frozen_height": FROZEN_HEIGHT,
        "sample_count": len(summaries),
        "samples": summaries,
        "required_fill_fields": [
            "address", "coin", "px", "sz", "side", "time", "hash", "oid", "tid", "liquidation"
        ],
        "decision": (
            "REVIEW_FILL_PAYLOAD_AVAILABLE"
            if any_fill_payload
            else "INSUFFICIENT_FOR_FILL_ENVELOPE_RECONSTRUCTION"
        ),
        "next_official_object": "s3://hl-mainnet-node-data/node_fills_by_block/hourly/20250727/11.lz4",
        "invariants": {
            "raw_transaction_bodies_persisted": False,
            "fills_inferred_from_actions": False,
            "collector_changed": False,
            "v4_changed": False,
        },
    }
    report["payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe explorer fill-recovery feasibility")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run_probe()
    except MirrorContractError as exc:
        report = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "authority": AUTHORITY,
            "canonical": False,
            "runtime_authority": "NONE",
            "strategy_authority": "NONE",
            "future_outcomes_read": False,
            "decision": "PROBE_UNAVAILABLE",
            "error": str(exc),
            "invariants": {"collector_changed": False, "v4_changed": False},
        }
        report["payload_sha256"] = canonical_sha256(report)
    _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({"decision": report["decision"], "payload_sha256": report["payload_sha256"]}, sort_keys=True))
    return 2 if report["decision"] == "PROBE_UNAVAILABLE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
