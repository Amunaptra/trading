"""Frozen, pre-registered specification for B1 EMA21/55.

This module only builds and seals the specification. It must be imported and
sealed before any Development outcome is computed; ``engine.py`` and
``cost_views.py`` read the frozen numbers back out of this module rather than
redefining them, so the engine cannot silently drift from what was sealed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .partitions import partition_plan

STRATEGY_ID = "simple_indicator_benchmark_ema_cross_b1_v1"

FAST_SPAN = 21
SLOW_SPAN = 55
WARMUP_BARS = SLOW_SPAN * 3  # 165: heuristic 3x-span EMA initialization decay, frozen pre-outcome

TP1_FAVORABLE_PCT = 0.5
TP1_CLOSE_FRACTION = 0.60
TP2_FAVORABLE_PCT = 1.0
TP2_CLOSE_FRACTION = 0.30
TP3_FAVORABLE_PCT = 1.5
TP3_CLOSE_FRACTION = 0.10
INITIAL_STOP_ADVERSE_PCT = 1.0

CORE_10_SYMBOLS = (
    "ADAUSDT", "AVAXUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT",
    "ETHUSDT", "LINKUSDT", "SOLUSDT", "SUIUSDT", "XRPUSDT",
)

VARIANTS = ("RAW", "TREND")

assert abs(TP1_CLOSE_FRACTION + TP2_CLOSE_FRACTION + TP3_CLOSE_FRACTION - 1.0) < 1e-12


def build_spec() -> dict[str, Any]:
    spec: dict[str, Any] = {
        "schema_version": "SimpleIndicatorBenchmarkSpecV1",
        "lab": "simple_indicator_benchmark_lab",
        "strategy_id": STRATEGY_ID,
        "status": "PREREGISTERED_NOT_YET_MEASURED",
        "runtime_authority": "NONE",
        "promotion_eligible": False,
        "outcomes_observed_before_seal": False,
        "timeframe": "1h_closed",
        "indicator": {
            "fast_span": FAST_SPAN,
            "slow_span": SLOW_SPAN,
            "ema_semantics": "pandas ewm(span=n, adjust=False).mean(); causal, no lookahead",
            "warmup_bars": WARMUP_BARS,
            "warmup_rule": "discard signals until 3x slow_span closed bars are available on that symbol",
        },
        "signal": {
            "long": "on a closed bar, ema_fast crosses from <= ema_slow (previous closed bar) to > ema_slow (this closed bar)",
            "short": "on a closed bar, ema_fast crosses from >= ema_slow (previous closed bar) to < ema_slow (this closed bar)",
            "decision_bar": "the closed bar on which the cross condition first evaluates true",
        },
        "entry": {
            "reference": "open of the 1h bar immediately after the decision bar",
            "never_signal_bar_close": True,
        },
        "position": {
            "one_campaign_per_symbol": True,
            "no_overlapping_campaign_same_symbol": True,
            "new_signals_ignored_while_campaign_open": True,
        },
        "exits": {
            "tp1": {"favorable_pct": TP1_FAVORABLE_PCT, "close_fraction": TP1_CLOSE_FRACTION},
            "tp2": {"favorable_pct": TP2_FAVORABLE_PCT, "close_fraction": TP2_CLOSE_FRACTION},
            "tp3": {"favorable_pct": TP3_FAVORABLE_PCT, "close_fraction": TP3_CLOSE_FRACTION},
            "initial_stop_adverse_pct": INITIAL_STOP_ADVERSE_PCT,
            "break_even_after_tp1": True,
            "break_even_effective_from": "the bar after the bar on which TP1 fills",
            "fill_price_rule": "each TP or stop fills at its exact barrier price, not the bar's high/low extreme",
            "multi_tp_same_bar_rule": (
                "if a bar's favorable extreme reaches more than one unfilled TP level, all reached TP "
                "levels fill sequentially in that bar; this is not a favorable/adverse ordering "
                "assumption because reaching a farther same-direction level implies passing the nearer "
                "one under a continuous intrabar path"
            ),
            "same_bar_tp_vs_stop_rule": (
                "ADVERSE_FIRST: for every bar, the currently active stop (initial adverse stop, or "
                "break-even stop once active) is checked before any TP fill for that bar; if the stop "
                "is touched, remaining quantity exits at the stop price and no TP fills in that bar"
            ),
            "forced_end_of_data_close": {
                "exit_reason": "FORCED_END_OF_DATA_CLOSE",
                "price_reference": "close of the last available bar",
            },
        },
        "symmetry": "SHORT is the exact sign-mirrored image of LONG for signal, entry, exits and stop",
        "variants": [
            {
                "variant_id": "RAW",
                "eligibility_filter": "NONE",
            },
            {
                "variant_id": "TREND",
                "eligibility_filter": (
                    "decision bar's causal MarketContextV0.trendiness_state == 'TRENDING' "
                    "(research_lab/alpha_program_v1/market_context_v0.py, unmodified)"
                ),
            },
        ],
        "excluded_this_phase": [
            "parameter_grid_search",
            "post_outcome_symbol_exclusion",
            "leverage_optimization",
            "dca_averaging",
            "trailing_stop",
            "alternate_exit_rules",
            "5m_or_1m_variant",
        ],
        "notional_normalization": "1x notional; leverage excluded from all reported economic returns",
        "universe": {
            "symbols": list(CORE_10_SYMBOLS),
            "label": "FIXED_CURRENT_ARCHIVE_CORE_10_NOT_SURVIVORSHIP_FREE",
            "source": "research_lab/alpha_program_v1/acquire_official_funding.py::DEFAULT_SYMBOLS",
        },
        "data_source": {
            "kline_root": "data_lake/raw/binance_um/monthly/klines/<SYMBOL>/1h/<SYMBOL>-1h-<YYYY-MM>.zip",
            "funding_root": "data_lake/raw/binance_um/monthly/fundingRate/<SYMBOL>/<SYMBOL>-fundingRate-<YYYY-MM>.zip",
            "loader": "research_lab/alpha_program_v1/historical_dataset.py (load_monthly_1h, load_monthly_funding)",
            "provenance": "official Binance USD-M futures monthly archives, same source as TrendV0",
        },
        "partitions": partition_plan(),
        "cost_views_required": [
            "gross",
            "cost_model_v2_base",
            "cost_model_v2_stress",
            "legacy_26bp_round_trip",
            "legacy_39bp_round_trip",
            "break_even_round_trip_bps",
        ],
        "cost_component_boundary": (
            "commission, spread/slippage-impact and signed funding are kept as distinguishable "
            "components (research_lab/alpha_program_v1/cost_model_v2.py); spread is never charged "
            "on top of an already-executable fill price"
        ),
    }
    spec_bytes = json.dumps(spec, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    import hashlib

    spec["spec_payload_sha256"] = hashlib.sha256(spec_bytes).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal the frozen B1 EMA21/55 specification")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
