from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write
from .development_replay import DEVELOPMENT_END, START
from .feature_engine import build_causal_features
from .historical_dataset import load_monthly_1h
from .market_context_v0 import CONTEXT_VERSION, classify_market_context
from .models import canonical_sha256


def _state_counts(contexts: list[dict[str, Any]], field: str) -> dict[str, int]:
    return dict(sorted(Counter(str(context[field]) for context in contexts).items()))


def _transitions(contexts: list[dict[str, Any]], field: str) -> int:
    valid = [str(context[field]) for context in contexts if bool(context["valid"])]
    return sum(current != previous for previous, current in zip(valid, valid[1:]))


def _joint_counts(contexts: list[dict[str, Any]]) -> dict[str, int]:
    return dict(sorted(Counter(
        f"{context['trendiness_state']}|{context['volatility_state']}"
        for context in contexts
    ).items()))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    by_symbol: dict[str, Any] = {}
    aggregate: list[dict[str, Any]] = []
    for symbol in DEFAULT_SYMBOLS:
        bars = load_monthly_1h(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
        features = build_causal_features(bars, "1h")
        contexts = [classify_market_context(symbol, row).to_dict() for _, row in features.iterrows()]
        aggregate.extend(contexts)
        valid_count = sum(bool(context["valid"]) for context in contexts)
        by_symbol[symbol] = {
            "rows": len(contexts),
            "valid_rows": valid_count,
            "coverage": valid_count / len(contexts),
            "trendiness_counts": _state_counts(contexts, "trendiness_state"),
            "direction_counts": _state_counts(contexts, "direction_state"),
            "volatility_counts": _state_counts(contexts, "volatility_state"),
            "trendiness_volatility_counts": _joint_counts(contexts),
            "trendiness_transitions": _transitions(contexts, "trendiness_state"),
            "direction_transitions": _transitions(contexts, "direction_state"),
            "volatility_transitions": _transitions(contexts, "volatility_state"),
        }
    valid_count = sum(bool(context["valid"]) for context in aggregate)
    result: dict[str, Any] = {
        "schema_version": "MarketContextV0CoverageAuditV1",
        "status": "CONTEXT_MEASUREMENT_ONLY_NO_PNL",
        "context_version": CONTEXT_VERSION,
        "scope": {"start": START, "end_exclusive": DEVELOPMENT_END, "symbols": list(DEFAULT_SYMBOLS)},
        "rows": len(aggregate),
        "valid_rows": valid_count,
        "coverage": valid_count / len(aggregate),
        "trendiness_counts": _state_counts(aggregate, "trendiness_state"),
        "direction_counts": _state_counts(aggregate, "direction_state"),
        "volatility_counts": _state_counts(aggregate, "volatility_state"),
        "trendiness_volatility_counts": _joint_counts(aggregate),
        "by_symbol": by_symbol,
        "limitations": [
            "fixed core-10 sample; not point-in-time broad-universe coverage",
            "coverage/state cadence only; no PnL, signal, setup, or promotion inference",
            "validation and holdout not read",
        ],
    }
    result["report_payload_sha256"] = canonical_sha256(result)
    _atomic_write(args.output, json.dumps(result, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({
        "output": str(args.output),
        "report_payload_sha256": result["report_payload_sha256"],
        "rows": result["rows"],
        "valid_rows": result["valid_rows"],
        "coverage": result["coverage"],
        "trendiness_counts": result["trendiness_counts"],
        "direction_counts": result["direction_counts"],
        "volatility_counts": result["volatility_counts"],
        "trendiness_volatility_counts": result["trendiness_volatility_counts"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
