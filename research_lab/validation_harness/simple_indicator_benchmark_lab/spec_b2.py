"""Frozen, pre-registered specification for B2 Vortex(14) + EMA200.

This module only builds and seals the specification. It must be imported and
sealed before any Development outcome is computed; ``engine_b2.py`` and
``cost_views.py`` read the frozen numbers back out of this module (or, for
the universe and partition contract, out of ``spec_b1``/``partitions`` which
this lab already treats as shared, sealed-once constants) rather than
redefining them, so the engine cannot silently drift from what was sealed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .partitions import partition_plan
from .spec_b1 import CORE_10_SYMBOLS

STRATEGY_ID = "simple_indicator_benchmark_vortex14_ema200_b2_v1"

VORTEX_PERIOD = 14
EMA_FILTER_SPAN = 200
ATR_PERIOD = 14
WARMUP_BARS = EMA_FILTER_SPAN * 3  # 600: 3x EMA200 span, frozen pre-outcome, mirrors B1's warmup convention

ATR_STOP_MULTIPLIER = 1.5
ATR_TARGET_MULTIPLIER = 2.25  # = 1.5R given a 1.5x-ATR stop

VARIANTS = ("RAW", "TREND")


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
            "vortex_period": VORTEX_PERIOD,
            "vortex_semantics": {
                "true_range": "TR_t = max(high_t - low_t, abs(high_t - close_{t-1}), abs(low_t - close_{t-1})); causal",
                "vm_plus": "VM+_t = abs(high_t - low_{t-1}); causal",
                "vm_minus": "VM-_t = abs(low_t - high_{t-1}); causal",
                "vi_plus": "rolling 14-bar sum(VM+) / rolling 14-bar sum(TR), min_periods=14, causal",
                "vi_minus": "rolling 14-bar sum(VM-) / rolling 14-bar sum(TR), min_periods=14, causal",
            },
            "ema_filter_span": EMA_FILTER_SPAN,
            "ema_filter_semantics": "pandas ewm(span=200, adjust=False).mean(); causal, no lookahead",
            "atr_period": ATR_PERIOD,
            "atr_semantics": "Wilder RMA: true_range.ewm(alpha=1/14, adjust=False, min_periods=14).mean(); causal",
            "warmup_bars": WARMUP_BARS,
            "warmup_rule": "discard signals until 3x ema_filter_span closed bars are available on that symbol",
        },
        "signal": {
            "long": (
                "on a closed bar, previous VI+ <= previous VI-, current VI+ > current VI- "
                "(a Vortex bullish cross), and close > EMA200"
            ),
            "short": (
                "on a closed bar, previous VI- <= previous VI+, current VI- > current VI+ "
                "(a Vortex bearish cross), and close < EMA200"
            ),
            "decision_bar": "the closed bar on which the cross-and-EMA200 condition first evaluates true",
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
        "risk": {
            "stop_distance": "decision-bar ATR14 * 1.5, fixed at entry, never recalculated after entry",
            "target_distance": "decision-bar ATR14 * 2.25 (= 1.5R), fixed at entry, never recalculated after entry",
            "atr_stop_multiplier": ATR_STOP_MULTIPLIER,
            "atr_target_multiplier": ATR_TARGET_MULTIPLIER,
        },
        "exits": {
            "position_model": "single full-size exit per campaign; no partial take-profits",
            "target": {
                "exit_reason": "TARGET",
                "fill_price_rule": "exact target barrier price, not the bar's high/low extreme",
            },
            "stop": {
                "exit_reason": "PROTECTIVE_STOP",
                "fill_price_rule": "exact stop barrier price, not the bar's high/low extreme",
            },
            "same_bar_target_vs_stop_rule": (
                "ADVERSE_FIRST: if both the target and the protective stop are touched within the same "
                "bar, the full position exits at the protective stop and the target does not fill"
            ),
            "opposite_cross_exit": {
                "exit_reason": "OPPOSITE_CROSS_EXIT",
                "trigger": (
                    "an opposite-direction Vortex cross (exact mirror of the entry cross condition, "
                    "independent of EMA200) detected on a closed bar while the campaign is open, on a "
                    "bar where neither barrier (target/stop) has already closed the campaign"
                ),
                "execution": (
                    "schedules a full exit at the immediately following bar's open, executed before "
                    "evaluating that following bar's intrabar high/low"
                ),
            },
            "forced_end_of_data_close": {
                "exit_reason": "FORCED_END_OF_DATA_CLOSE",
                "price_reference": "close of the last available bar",
            },
        },
        "symmetry": "SHORT is the exact sign-mirrored image of LONG for signal, entry, exits, stop and target",
        "variants": [
            {"variant_id": "RAW", "eligibility_filter": "NONE"},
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
            "other_timeframes",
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
    spec["spec_payload_sha256"] = hashlib.sha256(spec_bytes).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal the frozen B2 Vortex14+EMA200 specification")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
