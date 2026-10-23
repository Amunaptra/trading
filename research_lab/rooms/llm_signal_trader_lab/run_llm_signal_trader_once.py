#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import signal
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ROOM = ROOT / "research_lab" / "rooms" / "llm_signal_trader_lab"
RUNTIME = ROOM / "runtime"
LOGS = ROOM / "logs"
sys.path.insert(0, str(ROOM))

MARKET_SNAPSHOT = ROOT / "ws_collector" / "runtime" / "market_cache_snapshot.json"
QUOTE_SNAPSHOT = ROOT / "ws_collector" / "runtime" / "quote_cache_snapshot.json"
COLLECTOR_STATUS = ROOT / "ws_collector" / "runtime" / "ws_collector_status.json"
MARKET_SENTIMENT = ROOT / "research_lab" / "reports" / "market_sentiment_advice.json"
EXECUTION_POLICY_ADVICE = ROOT / "research_lab" / "reports" / "execution_policy_advice.json"
FINGERPRINT_MEMORY = ROOT / "research_lab" / "reports" / "fingerprint_memory_summary.json"
FINGERPRINT_EVOLUTION = ROOT / "research_lab" / "reports" / "fingerprint_evolution_summary.json"
SHADOW_FINGERPRINT_TRUTH = ROOT / "research_lab" / "reports" / "shadow_telemetry_fingerprint_truth.json"
BTC_CONTEXT_SUMMARY = ROOT / "research_lab" / "reports" / "btc_context_summary.csv"
V4_EXCHANGE_INFO = ROOT / "execution_layer_v4" / "runtime" / "exchange_info.json"
V4_ORDER_INTENTS = ROOT / "execution_layer_v4" / "runtime" / "order_intents.jsonl"
V4_EXCHANGE_WRITES = ROOT / "execution_layer_v4" / "runtime" / "exchange_write_events.jsonl"
V4_POSITIONS_STATE = ROOT / "execution_layer_v4" / "runtime" / "positions_state.json"
V4_CLOSED_TRADES = ROOT / "execution_layer_v4" / "runtime" / "closed_trades.jsonl"
V4_LIFECYCLE_REPORT = ROOT / "execution_layer_v4" / "runtime" / "lifecycle_report.json"

CONFIG = ROOM / "config.json"
LATEST_SIGNALS = RUNTIME / "llm_signals_latest.json"
SIGNAL_EVENTS = RUNTIME / "llm_signal_events.jsonl"
SIGNAL_FUNNEL_EVENTS = RUNTIME / "llm_signal_funnel_events.jsonl"
SKIP_EVENTS = RUNTIME / "llm_skip_events.jsonl"
PAPER_POSITIONS = RUNTIME / "paper_positions.json"
PAPER_CLOSED = RUNTIME / "paper_closed_trades.jsonl"
PAPER_EVENTS = RUNTIME / "paper_lifecycle_events.jsonl"
STATUS = RUNTIME / "llm_signal_trader_status.json"
EVIDENCE_LATEST = RUNTIME / "llm_evidence_latest.json"
DECISION_DB = RUNTIME / "llm_decisions.sqlite"
DECISION_MEMORY_LATEST = RUNTIME / "llm_decision_memory_latest.json"
CRITIC_LATEST = RUNTIME / "llm_critic_latest.json"
WATCH_CANDIDATES = RUNTIME / "llm_watch_candidates.json"
MISSED_ENTRY_WATCH = RUNTIME / "llm_missed_entry_watch.json"
REVERSAL_RETEST_WATCH = RUNTIME / "llm_reversal_retest_watch.json"

try:
    from llm_lab.skills.ohlcv_loader_skill import run as skill_ohlcv_loader_run
    from llm_lab.skills.market_pack_builder_skill import run as skill_market_pack_builder_run
    from llm_lab.skills.data_freshness_guard_skill import run as skill_data_freshness_guard_run
    from llm_lab.skills.decision_schema_validator_skill import run as skill_decision_schema_validator_run
    from llm_lab.skills.tool_result_auditor_skill import run as skill_tool_result_auditor_run
    from llm_lab.skills.trade_memory_skill import run as skill_trade_memory_run
    from llm_lab.skills.risk_sizing_skill import run as skill_risk_sizing_run
    from llm_lab.skills.paper_order_skill import run as skill_paper_order_run
    from llm_lab.skills.paper_lifecycle_skill import run as skill_paper_lifecycle_run
    from llm_lab.skills.post_trade_journal_skill import run as skill_post_trade_journal_run
    SKILL_LAYER_AVAILABLE = True
except Exception:
    skill_ohlcv_loader_run = None
    skill_market_pack_builder_run = None
    skill_data_freshness_guard_run = None
    skill_decision_schema_validator_run = None
    skill_tool_result_auditor_run = None
    skill_trade_memory_run = None
    skill_risk_sizing_run = None
    skill_paper_order_run = None
    skill_paper_lifecycle_run = None
    skill_post_trade_journal_run = None
    SKILL_LAYER_AVAILABLE = False

DEFAULT_CONFIG = {
    "schema_version": "llm_signal_trader_lab_config_v1",
    "mode": "paper_only_no_execution",
    "model": "gemma4:12b",
    "ollama_url": "http://127.0.0.1:11434/api/chat",
    "timeframes": ["15m", "1h", "4h"],
    "tradeable_timeframes": ["1h", "4h"],
    "max_market_candidates": 18,
    "max_llm_signals": 10,
    "paper_notional_usdt": 100.0,
    "fee_rate": 0.0005,
    "max_open_positions": 8,
    "max_open_positions_per_timeframe": {"15m": 3, "1h": 2, "4h": 2},
    "max_candidates_per_timeframe": {"15m": 6, "1h": 6, "4h": 6},
    "lab_exploration_fallback": {
        "enabled": True,
        "allow_trade_signals": False,
        "max_signals": 3,
        "min_confidence": 0.68,
        "prefer_timeframes": ["15m", "1h", "4h"],
        "max_rsi_long": 92.0,
        "min_rsi_short": 24.0,
        "risk_pct_factor": 0.65,
        "min_risk_pct": 0.35,
        "tp1_r": 1.15,
        "tp2_r": 2.25,
    },
    "same_symbol_timeframe_cooldown_minutes": {"15m": 180, "1h": 360, "4h": 600},
    "candle_open_acceptance": {
        "enabled": True,
        "windows_seconds_by_timeframe": {
            "15m": {"min": 0, "max": 300},
            "1h": {"min": 0, "max": 600},
            "4h": {"min": 0, "max": 900}
        },
        "signal_freshness_seconds_by_timeframe": {
            "15m": 120,
            "1h": 150,
            "4h": 180
        },
    },
    "exposure_policy": {
        "enabled": True,
        "max_open_same_symbol": 2,
        "max_open_same_symbol_side": 1,
        "same_symbol_side_cooldown_minutes": {"15m": 240, "1h": 480, "4h": 720},
        "lookback_minutes": 720,
        "max_closed_same_symbol_side_in_lookback": 3
    },
    "signal_expiry_minutes": {"15m": 180, "1h": 720, "4h": 1440},
    "default_rr": {"sl_pct": 0.008, "tp1_r": 1.0, "tp2_r": 2.0},
    "formation_capture": {
        "enabled": True,
        "min_open_move_pct_by_timeframe": {"15m": 0.28, "1h": 0.40, "4h": 0.55},
        "min_live_volume_ratio_by_timeframe": {"15m": 0.25, "1h": 0.22, "4h": 0.18},
        "max_early_elapsed_seconds_by_timeframe": {"15m": 300, "1h": 900, "4h": 3600},
        "min_body_pct": 0.42,
        "max_counter_wick_pct": 0.32,
        "late_open_move_pct_by_timeframe": {"15m": 0.95, "1h": 1.35, "4h": 1.8},
        "overextended_rsi_long_by_timeframe": {"15m": 76.0, "1h": 75.0, "4h": 74.0},
        "overextended_rsi_short_by_timeframe": {"15m": 24.0, "1h": 26.0, "4h": 28.0}
    },
    "llm_timeout_seconds": 60,
    "llm_num_ctx": 8192,
        "llm_num_predict": 4096,
    "llm_prompt_max_candidates": 8,
    "llm_prompt_context_candidates": 2,
    "llm_keep_alive": "30m",
    "allow_internet_context": True,
    "decision_memory": {
        "enabled": True,
        "inject_into_prompt": True,
        "lookback_closed": 120,
        "min_samples_for_reason": 2,
        "max_reason_items": 8,
        "max_symbol_items": 8
    },
    "trade_committee": {
        "enabled": True,
        "schema_version": "llm_chronos_trade_committee_adapter_v1",
        "mode": "paper_only_market_pack",
        "max_context_fingerprints": 8,
        "max_policy_rows": 8,
        "min_confidence_for_trade": 0.55,
        "prefer_observe_when_uncertain": True
    },
    "risk_policy": {
        "enabled": True,
        "max_spread_bps_by_timeframe": {"15m": 16.0, "1h": 20.0, "4h": 25.0},
        "max_risk_pct_by_timeframe": {"15m": 1.60, "1h": 2.20, "4h": 3.00},
        "max_tp1_pct_by_timeframe": {"15m": 4.00, "1h": 5.00, "4h": 6.00},
        "max_tp2_pct_by_timeframe": {"15m": 8.00, "1h": 10.00, "4h": 12.00},
        "min_tp1_r_by_timeframe": {"15m": 1.00, "1h": 1.05, "4h": 1.10},
        "min_tp2_r_by_timeframe": {"15m": 2.00, "1h": 2.10, "4h": 2.20},
        "min_rank_score_by_timeframe": {"15m": 0.70, "1h": 0.60, "4h": 0.50},
        "min_confidence_by_timeframe": {"15m": 0.60, "1h": 0.61, "4h": 0.62},
        "trend_conflict_blocks_by_timeframe": {"15m": True, "1h": True, "4h": False},
        "trend_conflict_override_confidence": 0.74,
        "memory_block_min_samples": 3,
        "memory_block_max_stop_rate": 70.0,
        "memory_block_max_net_pnl": -1.0,
        "notional_multiplier_by_band": {
            "high": 1.0,
            "medium": 0.75,
            "low": 0.50
        },
        "partial_tp1_pct_by_timeframe": {"15m": 0.50, "1h": 0.45, "4h": 0.40},
        "expectancy_tier_contract": {
            "enabled": True,
            "schema_version": "llm_expectancy_tier_contract_v1",
            "paper_notional_usdt": 100.0,
            "round_trip_fee_rate": 0.001,
            "core_min_tp2_net_usdt_by_timeframe": {"15m": 5.0, "1h": 5.0, "4h": 5.0},
            "mid_min_tp2_net_usdt_by_timeframe": {"15m": 1.5, "1h": 1.5, "4h": 1.5},
            "noise_requires_positive_memory": True,
            "noise_positive_memory_min_samples": 3,
            "noise_positive_memory_min_win_rate": 65.0,
            "noise_positive_memory_min_net_pnl": 2.0
        },
        "llm_profile_strength_contract": {
            "enabled": True,
            "wide_4h_early_risk_pct": 2.2,
            "oversold_short_chase_rsi": 32.0,
            "min_tp2_pct_by_entry_style_timeframe": {
                "market": {"15m": 2.4, "1h": 3.0, "4h": 4.0},
                "breakout": {"15m": 2.6, "1h": 3.2, "4h": 4.2},
                "pullback": {"15m": 1.8, "1h": 2.5, "4h": 3.5}
            },
            "max_4h_market_chase_move_pct": 6.0,
            "max_4h_market_chase_distance_ema25_pct": 5.0,
            "overbought_4h_market_long_rsi": 70.0,
            "oversold_4h_market_short_rsi": 30.0,
            "max_1h_late_pullback_move_pct": 5.5,
            "max_1h_late_pullback_distance_ema25_pct": 12.0,
            "min_1h_late_pullback_retest_depth_pct": 0.85,
            "min_4h_early_impulse_pullback_live_volume_ratio": 0.8
        },
        "llm_structure_stop_contract": {
            "enabled": True,
            "schema_version": "llm_structure_stop_contract_v1",
            "lookback_source": "skill_market_pack.range_state",
            "atr_buffer_mult_by_timeframe": {"15m": 0.20, "1h": 0.25, "4h": 0.20},
            "min_buffer_bps": 4.0,
            "max_risk_expand_mult": 1.75,
            "max_risk_pct_by_timeframe": {"15m": 1.60, "1h": 2.20, "4h": 3.00},
            "min_tp1_r_after_adjust_by_timeframe": {"15m": 1.00, "1h": 1.05, "4h": 1.10},
            "min_tp2_r_after_adjust_by_timeframe": {"15m": 2.00, "1h": 2.10, "4h": 2.20},
            "momentum_stop_contract": {
                "enabled": True,
                "apply_entry_styles": ["market", "breakout", "pullback"],
                "max_effective_move_pct_by_timeframe": {"15m": 3.60, "1h": 5.25, "4h": 6.00},
                "min_live_volume_ratio_by_timeframe": {"15m": 0.60, "1h": 0.70, "4h": 0.80},
                "min_live_volume_floor_by_timeframe": {"15m": 0.35, "1h": 0.40, "4h": 0.45},
                "max_elapsed_seconds_by_timeframe": {"15m": 300.0, "1h": 900.0, "4h": 3600.0},
                "atr_buffer_mult_by_timeframe": {"15m": 0.12, "1h": 0.16, "4h": 0.18},
                "min_buffer_bps": 4.0
            }
        },
        "repeat_entry_edge_reset_contract": {
            "enabled": True,
            "schema_version": "llm_repeat_entry_edge_reset_contract_v1",
            "lookback_hours_by_timeframe": {"15m": 4.0, "1h": 8.0, "4h": 16.0},
            "apply_to_tiers": ["mid", "noise"],
            "recent_outcomes": ["profit_lock", "stop", "tp2", "protective_market_close"],
            "min_reset_score": 2,
            "min_volume_ratio_by_timeframe": {"15m": 2.0, "1h": 2.0, "4h": 1.6},
            "max_fresh_move_from_watch_pct_by_timeframe": {"15m": 1.8, "1h": 2.2, "4h": 3.0},
            "strong_tokens": [
                "watch_reversal_break_trigger",
                "exhaustion_reversal_confirmation",
                "opening_impulse",
                "early_open_impulse",
                "early_formation",
                "live_impulse_match",
                "active_continuation"
            ]
        }
    },
    "profit_lock": {
        "enabled": True,
        "version": "llm_paper_profit_lock_v1",
        "tiers_by_timeframe": {
            "15m": [
                {"trigger_r": 1.20, "lock_r": 0.75, "name": "start"},
                {"trigger_r": 2.00, "lock_r": 1.00, "name": "mid"},
                {"trigger_r": 3.00, "lock_r": 1.50, "name": "high"}
            ],
            "1h": [
                {"trigger_r": 1.20, "lock_r": 0.75, "name": "start"},
                {"trigger_r": 2.25, "lock_r": 1.25, "name": "mid"},
                {"trigger_r": 3.50, "lock_r": 1.75, "name": "high"}
            ],
            "4h": [
                {"trigger_r": 1.20, "lock_r": 0.75, "name": "start"},
                {"trigger_r": 2.50, "lock_r": 1.50, "name": "mid"},
                {"trigger_r": 4.00, "lock_r": 2.00, "name": "high"}
            ]
        },
        "min_improve_bps": 3.0
    },
    "paper_lifecycle_skill": {
        "enabled": True,
        "mode": "audit_only",
        "max_projection_rows": 50
    },
    "extreme_chase_guard": {
        "enabled": True,
        "timeframes": ["15m", "1h", "4h"],
        "oversold_rsi": 32.0,
        "overbought_rsi": 68.0,
        "min_open_move_pct": 0.20,
        "min_volume_ratio": 0.0
    },
    "pending_entry_recheck": {
        "enabled": True,
        "replace_unsubmitted_pending": True,
        "request_cancel_for_submitted_limit": True,
        "unsubmitted_pending_expire_seconds_by_timeframe": {"15m": 195, "1h": 915, "4h": 1815},
        "min_confidence_improve": 0.02,
        "min_entry_reprice_pct": 0.15,
        "min_follow_through_pct": 0.55,
        "max_follow_through_market_upgrade_pct_by_timeframe": {"15m": 4.5, "1h": 5.25, "4h": 6.0},
        "min_follow_through_volume": 1.2,
        "market_upgrade_on_follow_through": True,
        "allow_opposite_reversal_confirmation": True,
        "market_upgrade_entry_styles": ["market", "breakout"],
        "strong_reason_tokens": ["early_open_impulse", "active_continuation", "watch_candidate_trigger", "volume"]
    },
    "missed_entry_watch": {
        "enabled": True,
        "ttl_seconds": 21600,
        "max_items": 80,
        "seed_from_lifecycle_events": True,
        "seed_event_limit": 500
    },
    "watch_candidate_trigger": {
        "enabled": True,
        "cold_start_rehydrate": {
            "enabled": True,
            "min_gap_seconds": 1800,
            "event_tail_limit": 800,
            "max_items": 30,
        },
            "ttl_seconds": 86400,
            "max_items": 80,
            "max_signals": 4,
            "enable_live_scan": True,
            "max_live_scan_rows": 80,
            "anchor_reset_after_seconds_by_timeframe": {"15m": 3600, "1h": 7200, "4h": 21600},
            "anchor_reset_move_pct_by_timeframe": {"15m": 12.0, "1h": 16.0, "4h": 24.0},
            "min_rank_score": 8.0,
            "min_move_from_watch_pct": 1.2,
            "min_live_volume_ratio": 1.2,
        "retest_pct": 0.35,
        "market_entry_min_move_from_watch_pct": 1.2,
        "market_entry_max_move_from_watch_pct_by_timeframe": {"15m": 4.5, "1h": 5.25, "4h": 6.0},
        "market_entry_min_live_impulse_move_pct_by_timeframe": {"15m": 1.1, "1h": 1.5, "4h": 2.0},
        "market_entry_max_effective_move_pct_by_timeframe": {"15m": 3.6, "1h": 5.25, "4h": 6.0},
        "watch_late_anchor_min_effective_move_pct_by_timeframe": {"15m": 6.0, "1h": 8.0, "4h": 12.0},
        "watch_late_anchor_min_gap_pct_by_timeframe": {"15m": 2.0, "1h": 2.5, "4h": 3.0},
        "market_long_max_rsi_by_timeframe": {"15m": 78.0, "1h": 76.0, "4h": 74.0},
        "market_short_min_rsi_by_timeframe": {"15m": 22.0, "1h": 24.0, "4h": 26.0},
        "max_move_from_watch_pct_for_continuation_by_timeframe": {"15m": 4.5, "1h": 5.25, "4h": 6.0},
        "max_extended_pullback_move_from_watch_pct_by_timeframe": {"15m": 18.0, "1h": 16.0, "4h": 24.0},
        "max_extended_pullback_live_impulse_pct_by_timeframe": {"15m": 3.6, "1h": 4.2, "4h": 5.0},
        "allow_extended_pullback_retest": True,
        "min_extended_pullback_retest_pct_by_timeframe": {"15m": 0.65, "1h": 0.85, "4h": 1.0},
        "min_extended_pullback_retest_volume": 1.2,
        "require_pullback_current_bar_volume": True,
        "pullback_min_current_bar_volume_ratio_by_timeframe": {"15m": 0.35, "1h": 0.30, "4h": 0.25},
        "late_extension_pullback_min_current_bar_volume_ratio_by_timeframe": {"15m": 0.65, "1h": 0.55, "4h": 0.45},
        "pullback_current_bar_volume_aggregate_override_enabled": True,
        "pullback_current_bar_volume_aggregate_override_min_by_timeframe": {"15m": 2.0, "1h": 1.8, "4h": 1.6},
        "pullback_current_bar_volume_aggregate_override_min_current_by_timeframe": {"15m": 0.20, "1h": 0.18, "4h": 0.15},
        "require_pullback_turn_confirmation": True,
        "pullback_turn_min_adverse_live_move_pct_by_timeframe": {"15m": 0.45, "1h": 0.62, "4h": 0.8},
        "pullback_turn_min_bounce_pct_by_timeframe": {"15m": 0.25, "1h": 0.40, "4h": 0.55},
        "pullback_turn_min_close_position_long": 0.45,
        "pullback_turn_max_close_position_short": 0.55,
        "pullback_turn_min_wick_pct": 0.18
    },
    "watch_reversal_break_trigger": {
        "enabled": True,
        "max_signals": 4,
        "min_move_against_watch_pct": 1.2,
        "min_live_volume_ratio": 1.0,
        "min_current_bar_volume_ratio_for_market_by_timeframe": {"15m": 0.8, "1h": 0.9, "4h": 1.0},
        "aggregate_volume_override_enabled": True,
        "aggregate_volume_override_min_by_timeframe": {"15m": 2.0, "1h": 1.8, "4h": 1.6},
        "aggregate_volume_override_min_current_by_timeframe": {"15m": 0.55, "1h": 0.60, "4h": 0.65},
        "max_move_against_watch_market_pct_by_timeframe": {"15m": 4.5, "1h": 5.25, "4h": 6.0},
        "entry_style": "market"
    },
    "operational_research_policy": {
        "enabled": True,
        "version": "llm_lab_operational_research_policy_v1",
        "apply_to_timeframes": ["15m", "1h", "4h"],
        "negative": {
            "min_samples": 3,
            "min_stop_rate": 70.0,
            "max_net_pnl": -1.0,
            "effect": "block_candidate"
        },
        "mixed": {
            "min_samples": 2,
            "effect": "observe_candidate"
        },
        "positive": {
            "min_samples": 3,
            "min_win_rate": 58.0,
            "min_net_pnl": 1.0,
            "effect": "allow_candidate"
        }
    },
    "validator_contract_mode": {
        "soft_strategy_contracts": True,
        "hard_blocks": ["invalid_price_geometry", "missing_price", "source_authority", "stale", "unsupported_symbol_timeframe_side", "trend_conflict_no_override", "tp1_r_lt_policy_floor"]
    },
    "writes_to_live_system": False
}

SYSTEM_PROMPT = """/no_think
You are an isolated research-only crypto futures trade committee.
You receive compact live market evidence from a Binance futures demo-aligned collector.
You also receive a professional_market_pack with market sentiment, BTC/ETH anchor context, relative strength, fingerprint memory, and execution-quality context.
Your job is not to invent random trades. Your job is to decide whether the available setups are professionally tradeable in paper-only mode.
Return strict JSON only. Do not write prose outside JSON.

Hard rules:
- This is paper-only. Do not claim that an order was sent.
- Prefer no_trade if evidence is weak or stale.
- Use only symbols in the evidence.
- Timeframe policy: 15m is CONTEXT ONLY. Never propose a 15m trade signal; use 15m structure, trend and momentum only to inform 1h and 4h decisions. Emit trade signals only on 1h or 4h.
- Penalize wide spread, stale quote, weak timeframe alignment, and market regime conflict.
- Do not reject a high-volume continuation setup solely because RSI is overbought if trend, relative strength, and breakout structure still align.
- Penalize symbols that are weak versus both BTC and ETH when proposing longs.
- Penalize shorts when BTC/ETH context and market breadth are strongly risk-on unless the symbol has clear relative weakness.
- Treat high correlation across open or proposed ideas as portfolio concentration risk.
- Treat historically weak fingerprint or symbol/timeframe/side memory as a reason to reduce confidence or skip.
- Primary timing objective: catch the move while it forms, not after the closed candle makes it obvious.
- Evaluate all supplied setup_families: early_momentum_start, trend_continuation, breakout, pullback_retest, range_breakout, volume_expansion, volatility_expansion, exhaustion_reversal, and late_extension_watch.
- Prioritize candidates with formation_timing_state=early_formation when side, trend, volume, body quality, and BTC/ETH context agree.
- active_continuation can be traded only if risk/reward is still clean and there is no rejection wick or exhaustion warning.
- Do not chase formation_timing_state=late_extension. For late_extension, prefer no signal, pullback entry, or exhaustion_reversal if reversal evidence is explicit.
- Strategy quality contracts are telemetry/scoring unless they expose a hard rule. Hard rules are invalid price geometry, missing price, stale/unsupported source, or fallback/no-trade authority.
- 15m evidence is context only (see timeframe policy): read 15m late_extension/overextension as a warning about the related 1h/4h idea, never as a basis for a 15m entry.
- Produce long/short ideas only when the setup is clear.
- If one candidate has the clearest risk/reward and passes hard rules, prefer emitting one signal over no-trade.
- Do not produce contradictory JSON: if the summary says a symbol is a "fÄ±rsat", "potansiyel", "en gÃ¼Ã§lÃ¼ aday", or "Ã¶nerilir", then either emit that symbol in signals or explicitly state in no_trade_reasons which hard rule prevents it.
- Every signal must include entry, stop, tp1, tp2, confidence, reason, invalidation.
- Treat 5m as lower-timeframe context only; never emit 5m trade signals.
- Try to keep timeframe coverage balanced across the TRADEABLE timeframes: do not fill all signals from one timeframe if valid 1h and 4h evidence exists (15m is context only, never a trade signal).
- If 4h evidence is present but you skip it, include the reason in no_trade_reasons.
- If you cannot justify a trade, return no signal for that symbol.
- In every reason list, include at least one concrete market-pack tag when available, such as btc_supportive, eth_hostile, relative_strength_positive, fingerprint_memory_weak, spread_risk, or regime_mixed.
- Keep output compact: summary max 120 characters, no_trade_reasons max 4 items, needed_telemetry max 3 items, each reason max 120 characters.
- Return at most 2 signals. Prefer one high-quality signal over a long explanation.
- Output must fit under 1200 characters. No analysis text, no markdown, no prose outside JSON.

Output schema:
{
  "schema_version": "llm_signal_engine_v1",
  "market_bias": "long|short|mixed|unknown",
  "summary": "Turkish short summary",
  "signals": [
    {
      "symbol": "BTCUSDT",
      "timeframe": "1h",
      "side": "long|short",
      "entry": 1.23,
      "stop": 1.20,
      "tp1": 1.26,
      "tp2": 1.30,
      "confidence": 0.0,
      "entry_style": "market|pullback|breakout|wait",
      "reason": ["..."],
      "invalidation": ["..."],
      "risk_note": "..."
    }
  ],
  "no_trade_reasons": ["..."],
  "needed_telemetry": ["..."]
}
"""


JSON_REPAIR_SYSTEM_PROMPT = """/no_think
Repair or compact the previous model decision into one valid JSON object only. No prose. No markdown. Start with "{".
Use only supplied candidates and any previous invalid/partial model text.
If previous text names a symbol as a trade opportunity, include it as a signal unless a hard rule blocks it; then name that hard rule in no_trade_reasons.
Do not output contradictory JSON where summary says opportunity but signals=[].
At most 2 signals. Prefer one high-quality signal.
Schema:
{"schema_version":"llm_signal_engine_v1","market_bias":"long|short|mixed|unknown","summary":"short Turkish summary","signals":[{"symbol":"BTCUSDT","timeframe":"1h","side":"long|short","entry":1.23,"stop":1.20,"tp1":1.26,"tp2":1.30,"confidence":0.68,"entry_style":"market|pullback|breakout|wait","reason":["short"],"invalidation":["short"],"risk_note":"short"}],"no_trade_reasons":["short"],"needed_telemetry":["short"]}
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig", errors="ignore"))
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def build_execution_tradable_map() -> dict[str, dict[str, Any]]:
    data = read_json(V4_EXCHANGE_INFO, {})
    out: dict[str, dict[str, Any]] = {}
    for row in data.get("symbols") or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").upper()
        if not symbol:
            continue
        contract_type = str(row.get("contractType") or "")
        status = str(row.get("status") or "")
        out[symbol] = {
            "status": status,
            "contract_type": contract_type,
            "underlying_type": row.get("underlyingType"),
            "tradable": status == "TRADING" and contract_type == "PERPETUAL",
        }
    return out


def execution_tradable_reason(symbol: str, tradable_map: dict[str, dict[str, Any]]) -> str | None:
    info = tradable_map.get(symbol.upper())
    if not info:
        return "missing_from_execution_exchange_info"
    if info.get("tradable"):
        return None
    return f"unsupported_execution_contract:{info.get('contract_type') or 'unknown'}:{info.get('status') or 'unknown'}"


def skill_result_ok(payload: Any) -> bool:
    return isinstance(payload, dict) and bool(payload.get("ok", False))


def append_jsonl(path: Path, row: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def deep_merge_dict(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge_dict(merged[key], value)
        else:
            merged[key] = value
    return merged


def read_jsonl(path: Path, limit: int = 1000) -> list[dict[str, Any]]:
    limit = max(1, int(limit))
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        chunk_size = 1024 * 1024
        max_bytes = 64 * 1024 * 1024
        with path.open("rb") as handle:
            handle.seek(0, 2)
            position = handle.tell()
            chunks: list[bytes] = []
            newline_count = 0
            bytes_read = 0
            while position > 0 and newline_count <= limit and bytes_read < max_bytes:
                read_size = min(chunk_size, position, max_bytes - bytes_read)
                position -= read_size
                handle.seek(position)
                chunk = handle.read(read_size)
                chunks.append(chunk)
                newline_count += chunk.count(b"\n")
                bytes_read += read_size
        payload = b"".join(reversed(chunks))
        lines = payload.decode("utf-8", errors="ignore").splitlines()
        if position > 0 and lines:
            lines = lines[1:]
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue
            if isinstance(item, dict):
                rows.append(item)
    except Exception:
        return []
    return rows[-limit:]


def stable_hash(data: Any) -> str:
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def db_connect() -> sqlite3.Connection:
    DECISION_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DECISION_DB))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def ensure_decision_db() -> None:
    with db_connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS llm_cycles (
                cycle_id TEXT PRIMARY KEY,
                started_at TEXT,
                finished_at TEXT,
                model TEXT,
                prompt_version TEXT,
                candidate_count INTEGER,
                signal_count INTEGER,
                market_bias TEXT,
                summary TEXT,
                memory_hash TEXT,
                critic_enabled INTEGER DEFAULT 0,
                critic_status TEXT,
                raw_json TEXT
            );
            CREATE TABLE IF NOT EXISTS llm_decisions (
                signal_id TEXT PRIMARY KEY,
                cycle_id TEXT,
                created_at TEXT,
                model TEXT,
                symbol TEXT,
                timeframe TEXT,
                side TEXT,
                decision_type TEXT,
                entry REAL,
                stop REAL,
                tp1 REAL,
                tp2 REAL,
                confidence REAL,
                reason_json TEXT,
                invalidation_json TEXT,
                status TEXT,
                open_skip_reason TEXT,
                outcome TEXT,
                closed_at TEXT,
                gross_pnl REAL,
                fee REAL,
                net_pnl REAL,
                realized_legs_json TEXT,
                raw_json TEXT
            );
            CREATE TABLE IF NOT EXISTS llm_outcomes (
                position_id TEXT PRIMARY KEY,
                signal_id TEXT,
                symbol TEXT,
                timeframe TEXT,
                side TEXT,
                outcome TEXT,
                opened_at TEXT,
                closed_at TEXT,
                entry REAL,
                exit REAL,
                tp1_touched INTEGER,
                tp2_touched INTEGER,
                gross_pnl REAL,
                fee REAL,
                net_pnl REAL,
                realized_legs_json TEXT,
                raw_json TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_llm_decisions_symbol_tf_side ON llm_decisions(symbol, timeframe, side);
            CREATE INDEX IF NOT EXISTS idx_llm_decisions_created_at ON llm_decisions(created_at);
            CREATE INDEX IF NOT EXISTS idx_llm_outcomes_symbol_tf_side ON llm_outcomes(symbol, timeframe, side);
            CREATE INDEX IF NOT EXISTS idx_llm_outcomes_closed_at ON llm_outcomes(closed_at);
            """
        )


def sync_closed_outcomes_to_db(limit: int = 5000) -> dict[str, Any]:
    ensure_decision_db()
    rows = read_jsonl(PAPER_CLOSED, limit=limit)
    upserts = 0
    with db_connect() as conn:
        conn.execute("DELETE FROM llm_outcomes")
        for row in rows:
            base_position_id = str(row.get("id") or row.get("position_id") or stable_hash(row))
            signal_id = str(row.get("source_signal_id") or row.get("id") or base_position_id)
            position_id = f"{base_position_id}|{row.get('closed_at') or ''}|{row.get('outcome') or ''}"
            conn.execute(
                """
                INSERT INTO llm_outcomes (
                    position_id, signal_id, symbol, timeframe, side, outcome, opened_at, closed_at,
                    entry, exit, tp1_touched, tp2_touched, gross_pnl, fee, net_pnl,
                    realized_legs_json, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(position_id) DO UPDATE SET
                    signal_id=excluded.signal_id,
                    symbol=excluded.symbol,
                    timeframe=excluded.timeframe,
                    side=excluded.side,
                    outcome=excluded.outcome,
                    opened_at=excluded.opened_at,
                    closed_at=excluded.closed_at,
                    entry=excluded.entry,
                    exit=excluded.exit,
                    tp1_touched=excluded.tp1_touched,
                    tp2_touched=excluded.tp2_touched,
                    gross_pnl=excluded.gross_pnl,
                    fee=excluded.fee,
                    net_pnl=excluded.net_pnl,
                    realized_legs_json=excluded.realized_legs_json,
                    raw_json=excluded.raw_json
                """,
                (
                    position_id,
                    signal_id,
                    row.get("symbol"),
                    row.get("timeframe"),
                    row.get("side"),
                    row.get("outcome"),
                    row.get("opened_at"),
                    row.get("closed_at"),
                    safe_float(row.get("entry")),
                    safe_float(row.get("exit")),
                    1 if row.get("tp1_touched") else 0,
                    1 if row.get("outcome") == "tp2" else 0,
                    safe_float(row.get("gross_pnl")),
                    safe_float(row.get("fee")),
                    safe_float(row.get("net_pnl")),
                    json.dumps(row.get("realized_legs") or [], ensure_ascii=False),
                    json.dumps(row, ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                UPDATE llm_decisions
                SET outcome=?, closed_at=?, gross_pnl=?, fee=?, net_pnl=?, realized_legs_json=?
                WHERE signal_id=?
                """,
                (
                    row.get("outcome"),
                    row.get("closed_at"),
                    safe_float(row.get("gross_pnl")),
                    safe_float(row.get("fee")),
                    safe_float(row.get("net_pnl")),
                    json.dumps(row.get("realized_legs") or [], ensure_ascii=False),
                    signal_id,
                ),
            )
            upserts += 1
    return {"closed_rows_seen": len(rows), "outcomes_upserted": upserts}


def summarize_group(rows: list[sqlite3.Row], key_fn: Any, min_samples: int) -> list[dict[str, Any]]:
    groups: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        key = key_fn(row)
        if not key:
            continue
        groups.setdefault(str(key), []).append(row)
    out: list[dict[str, Any]] = []
    for key, items in groups.items():
        if len(items) < min_samples:
            continue
        net = sum(safe_float(x["net_pnl"]) for x in items)
        wins = sum(1 for x in items if safe_float(x["net_pnl"]) > 0)
        stops = sum(1 for x in items if str(x["outcome"]) == "stop")
        out.append({
            "key": key,
            "samples": len(items),
            "win_rate": round(wins / len(items) * 100.0, 2),
            "net_pnl": round(net, 6),
            "avg_net": round(net / len(items), 6),
            "stop_rate": round(stops / len(items) * 100.0, 2),
        })
    out.sort(key=lambda x: (x["net_pnl"], x["win_rate"]))
    return out


def build_decision_memory(config: dict[str, Any]) -> dict[str, Any]:
    mem_cfg = config.get("decision_memory") if isinstance(config.get("decision_memory"), dict) else {}
    if not mem_cfg.get("enabled", True):
        return {"schema_version": "llm_decision_memory_v1", "enabled": False}
    sync = sync_closed_outcomes_to_db()
    lookback = int(mem_cfg.get("lookback_closed", 120) or 120)
    min_samples = int(mem_cfg.get("min_samples_for_reason", 2) or 2)
    with db_connect() as conn:
        rows = conn.execute(
            """
            SELECT o.*, d.reason_json
            FROM llm_outcomes o
            LEFT JOIN llm_decisions d ON d.signal_id=o.signal_id
            ORDER BY COALESCE(o.closed_at, '') DESC
            LIMIT ?
            """,
            (lookback,),
        ).fetchall()
    reason_items: list[dict[str, Any]] = []
    for row in rows:
        reasons: list[str] = []
        try:
            raw = json.loads(row["reason_json"] or "[]")
            if isinstance(raw, list):
                reasons = [str(x) for x in raw if str(x).strip()]
            elif raw:
                reasons = [str(raw)]
        except Exception:
            reasons = []
        if not reasons:
            continue
        for reason in reasons[:4]:
            reason_items.append({**dict(row), "_reason": reason[:140]})
    by_reason = summarize_group([sqlite3.Row(None, None) for _ in []], lambda x: "", min_samples)
    reason_groups: dict[str, list[dict[str, Any]]] = {}
    for item in reason_items:
        reason_groups.setdefault(item["_reason"], []).append(item)
    reason_summary: list[dict[str, Any]] = []
    for reason, items in reason_groups.items():
        if len(items) < min_samples:
            continue
        net = sum(safe_float(x.get("net_pnl")) for x in items)
        wins = sum(1 for x in items if safe_float(x.get("net_pnl")) > 0)
        stops = sum(1 for x in items if str(x.get("outcome")) == "stop")
        reason_summary.append({
            "reason": reason,
            "samples": len(items),
            "win_rate": round(wins / len(items) * 100.0, 2),
            "net_pnl": round(net, 6),
            "avg_net": round(net / len(items), 6),
            "stop_rate": round(stops / len(items) * 100.0, 2),
        })
    reason_summary.sort(key=lambda x: (x["net_pnl"], x["win_rate"]))
    symbol_tf = summarize_group(rows, lambda x: f"{x['symbol']}|{x['timeframe']}|{x['side']}", min_samples)
    outcomes: dict[str, int] = {}
    total_net = 0.0
    wins = 0
    for row in rows:
        outcomes[str(row["outcome"])] = outcomes.get(str(row["outcome"]), 0) + 1
        n = safe_float(row["net_pnl"])
        total_net += n
        if n > 0:
            wins += 1
    max_reason = int(mem_cfg.get("max_reason_items", 8) or 8)
    max_symbol = int(mem_cfg.get("max_symbol_items", 8) or 8)
    memory = {
        "schema_version": "llm_decision_memory_v1",
        "enabled": True,
        "generated_at": now_iso(),
        "source": "sqlite_llm_outcomes",
        "sync": sync,
        "lookback_closed": len(rows),
        "win_rate": round(wins / len(rows) * 100.0, 2) if rows else None,
        "net_pnl": round(total_net, 6),
        "outcomes": outcomes,
        "worst_reason_patterns": reason_summary[:max_reason],
        "best_reason_patterns": list(reversed(reason_summary[-max_reason:])),
        "worst_symbol_timeframe_side": symbol_tf[:max_symbol],
        "best_symbol_timeframe_side": list(reversed(symbol_tf[-max_symbol:])),
        "instruction": "Use this as compact memory. Do not blindly repeat historically weak reason/symbol/timeframe/side combinations unless current evidence clearly invalidates the old pattern.",
    }
    memory["memory_hash"] = stable_hash(memory)
    write_json(DECISION_MEMORY_LATEST, memory)
    return memory


def compact_memory_for_prompt(memory: dict[str, Any]) -> dict[str, Any]:
    if not memory or not memory.get("enabled"):
        return {}
    return {
        "schema_version": memory.get("schema_version"),
        "generated_at": memory.get("generated_at"),
        "lookback_closed": memory.get("lookback_closed"),
        "win_rate": memory.get("win_rate"),
        "net_pnl": memory.get("net_pnl"),
        "worst_reason_patterns": memory.get("worst_reason_patterns", [])[:5],
        "best_reason_patterns": memory.get("best_reason_patterns", [])[:5],
        "worst_symbol_timeframe_side": memory.get("worst_symbol_timeframe_side", [])[:5],
        "best_symbol_timeframe_side": memory.get("best_symbol_timeframe_side", [])[:5],
        "instruction": memory.get("instruction"),
    }


def record_cycle_and_decisions(
    cycle_id: str,
    started_at: str,
    finished_at: str,
    config: dict[str, Any],
    evidence: dict[str, Any],
    llm: dict[str, Any],
    signals: list[dict[str, Any]],
    paper: dict[str, Any],
    memory: dict[str, Any],
    critic: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ensure_decision_db()
    skip_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in paper.get("open_skips") or []:
        key = (str(row.get("symbol")), str(row.get("timeframe")), str(row.get("side")))
        skip_map[key] = row
    with db_connect() as conn:
        conn.execute(
            """
            INSERT INTO llm_cycles (
                cycle_id, started_at, finished_at, model, prompt_version, candidate_count,
                signal_count, market_bias, summary, memory_hash, critic_enabled, critic_status, raw_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(cycle_id) DO UPDATE SET
                finished_at=excluded.finished_at,
                candidate_count=excluded.candidate_count,
                signal_count=excluded.signal_count,
                market_bias=excluded.market_bias,
                summary=excluded.summary,
                memory_hash=excluded.memory_hash,
                critic_enabled=excluded.critic_enabled,
                critic_status=excluded.critic_status,
                raw_json=excluded.raw_json
            """,
            (
                cycle_id,
                started_at,
                finished_at,
                config.get("model"),
                "SYSTEM_PROMPT_v1_with_decision_memory",
                len(evidence.get("candidates", [])),
                len(signals),
                llm.get("market_bias", "unknown"),
                llm.get("summary", ""),
                memory.get("memory_hash"),
                1 if critic and critic.get("enabled") else 0,
                (critic or {}).get("status"),
                json.dumps({"llm_meta": {k: v for k, v in llm.items() if k.startswith("_") or k in ("no_trade_reasons", "needed_telemetry", "parse_error")}, "paper": paper, "critic": critic or {}}, ensure_ascii=False),
            ),
        )
        for sig in signals:
            key = (str(sig.get("symbol")), str(sig.get("timeframe")), str(sig.get("side")))
            skip = skip_map.get(key)
            status = "skipped" if skip else "opened_or_candidate"
            conn.execute(
                """
                INSERT INTO llm_decisions (
                    signal_id, cycle_id, created_at, model, symbol, timeframe, side, decision_type,
                    entry, stop, tp1, tp2, confidence, reason_json, invalidation_json,
                    status, open_skip_reason, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(signal_id) DO UPDATE SET
                    cycle_id=excluded.cycle_id,
                    status=excluded.status,
                    open_skip_reason=excluded.open_skip_reason,
                    raw_json=excluded.raw_json
                """,
                (
                    sig.get("id"),
                    cycle_id,
                    sig.get("created_at"),
                    config.get("model"),
                    sig.get("symbol"),
                    sig.get("timeframe"),
                    sig.get("side"),
                    "trade_signal",
                    safe_float(sig.get("entry")),
                    safe_float(sig.get("stop")),
                    safe_float(sig.get("tp1")),
                    safe_float(sig.get("tp2")),
                    safe_float(sig.get("confidence")),
                    json.dumps(sig.get("reason") or [], ensure_ascii=False),
                    json.dumps(sig.get("invalidation") or [], ensure_ascii=False),
                    status,
                    json.dumps(skip or {}, ensure_ascii=False),
                    json.dumps(sig, ensure_ascii=False),
                ),
            )
    sync = sync_closed_outcomes_to_db()
    return {"cycle_id": cycle_id, "decisions_recorded": len(signals), **sync}


def cooldown_blocks_signal(signal: dict[str, Any], config: dict[str, Any], now_ms: int) -> tuple[bool, str]:
    cooldowns = config.get("same_symbol_timeframe_cooldown_minutes") if isinstance(config.get("same_symbol_timeframe_cooldown_minutes"), dict) else {}
    tf = str(signal.get("timeframe") or "")
    minutes = int(cooldowns.get(tf, 0) or 0)
    symbol = str(signal.get("symbol") or "")
    side = str(signal.get("side") or "")
    rows = read_jsonl(PAPER_CLOSED, limit=1000)
    
    # 1. Standard same-symbol-timeframe-side cooldown
    if minutes > 0:
        latest_closed_ms = None
        for row in rows:
            if str(row.get("symbol")) != symbol or str(row.get("timeframe")) != tf or str(row.get("side")) != side:
                continue
            closed_ms = parse_epoch_ms(row.get("closed_at"))
            if closed_ms is None:
                continue
            latest_closed_ms = max(latest_closed_ms or 0, closed_ms)
        if latest_closed_ms is not None:
            age_minutes = (now_ms - latest_closed_ms) / 60000.0
            if age_minutes < minutes:
                return True, f"cooldown_after_close_{tf}_{round(minutes-age_minutes, 1)}m_remaining"

    # 2. Dynamic Whipsaw Protection (Cross-timeframe, opposite-direction check)
    whipsaw_minutes = float(config.get("whipsaw_cooldown_minutes", 240.0))
    if whipsaw_minutes > 0:
        opposite_side = "short" if side == "long" else "long"
        latest_opposite_closed_ms = None
        for row in rows:
            if str(row.get("symbol")) != symbol or str(row.get("side")).lower() != opposite_side:
                continue
            closed_ms = parse_epoch_ms(row.get("closed_at"))
            if closed_ms is None:
                continue
            latest_opposite_closed_ms = max(latest_opposite_closed_ms or 0, closed_ms)
            
        if latest_opposite_closed_ms is not None:
            age_minutes = (now_ms - latest_opposite_closed_ms) / 60000.0
            if age_minutes < whipsaw_minutes:
                # Check exceptions
                rp = signal.get("risk_profile") or {}
                profile_metrics = rp.get("llm_profile_strength_contract", {}).get("metrics", {})
                
                rsi = profile_metrics.get("rsi14")
                vol_ratio = profile_metrics.get("volume_ratio")
                cur_vol_ratio = profile_metrics.get("current_bar_volume_ratio")
                
                # Check RSI Reversal Rebound Exception
                rsi_oversold_floor = float(config.get("whipsaw_rsi_oversold_floor", 30.0))
                rsi_overbought_ceiling = float(config.get("whipsaw_rsi_overbought_ceiling", 70.0))
                
                rsi_exception = False
                if rsi is not None:
                    if side == "long" and rsi <= rsi_oversold_floor:
                        rsi_exception = True
                    elif side == "short" and rsi >= rsi_overbought_ceiling:
                        rsi_exception = True
                
                # Check High Volume Breakout Exception (Direction-aligned)
                min_vol_ratio = float(config.get("whipsaw_min_volume_ratio", 3.0))
                min_cur_vol_ratio = float(config.get("whipsaw_min_current_bar_volume_ratio", 2.5))
                
                cur_move = profile_metrics.get("current_bar_move_pct")
                dir_aligned = False
                if cur_move is not None:
                    if side == "long" and cur_move > 0:
                        dir_aligned = True
                    elif side == "short" and cur_move < 0:
                        dir_aligned = True
                
                vol_exception = False
                if dir_aligned:
                    if vol_ratio is not None and vol_ratio >= min_vol_ratio:
                        vol_exception = True
                    if cur_vol_ratio is not None and cur_vol_ratio >= min_cur_vol_ratio:
                        vol_exception = True
                        
                if not rsi_exception and not vol_exception:
                    remaining = round(whipsaw_minutes - age_minutes, 1)
                    return True, f"whipsaw_protection_cooldown_opposite_{opposite_side}_{remaining}m_remaining"

    return False, ""


def exposure_blocks_signal(signal: dict[str, Any], open_positions: list[dict[str, Any]], config: dict[str, Any], now_ms: int) -> tuple[bool, str]:
    policy = config.get("exposure_policy") if isinstance(config.get("exposure_policy"), dict) else {}
    if not policy.get("enabled", True):
        return False, ""
    symbol = str(signal.get("symbol") or "")
    side = str(signal.get("side") or "")
    tf = str(signal.get("timeframe") or "")
    if not symbol or not side:
        return False, ""

    same_symbol_open = sum(1 for p in open_positions if str(p.get("symbol")) == symbol)
    same_symbol_side_open = sum(1 for p in open_positions if str(p.get("symbol")) == symbol and str(p.get("side")) == side)
    max_symbol = int(policy.get("max_open_same_symbol", 2) or 0)
    max_symbol_side = int(policy.get("max_open_same_symbol_side", 1) or 0)
    if max_symbol_side > 0 and same_symbol_side_open >= max_symbol_side:
        return True, f"same_symbol_side_already_open_{symbol}_{side}"
    if max_symbol > 0 and same_symbol_open >= max_symbol:
        return True, f"same_symbol_exposure_limit_{symbol}_{same_symbol_open}"

    cooldowns = policy.get("same_symbol_side_cooldown_minutes") if isinstance(policy.get("same_symbol_side_cooldown_minutes"), dict) else {}
    cooldown_minutes = int(cooldowns.get(tf, 0) or 0)
    lookback_minutes = int(policy.get("lookback_minutes", 720) or 720)
    max_closed = int(policy.get("max_closed_same_symbol_side_in_lookback", 0) or 0)
    rows = read_jsonl(PAPER_CLOSED, limit=2000)
    latest_closed_ms: int | None = None
    closed_in_lookback = 0
    for row in rows:
        if str(row.get("symbol")) != symbol or str(row.get("side")) != side:
            continue
        closed_ms = parse_epoch_ms(row.get("closed_at"))
        if closed_ms is None:
            continue
        latest_closed_ms = max(latest_closed_ms or 0, closed_ms)
        if (now_ms - closed_ms) / 60000.0 <= lookback_minutes:
            closed_in_lookback += 1
    if cooldown_minutes > 0 and latest_closed_ms is not None:
        age_minutes = (now_ms - latest_closed_ms) / 60000.0
        if age_minutes < cooldown_minutes:
            return True, f"same_symbol_side_cooldown_{symbol}_{side}_{round(cooldown_minutes-age_minutes, 1)}m_remaining"
    if max_closed > 0 and closed_in_lookback >= max_closed:
        return True, f"same_symbol_side_burst_limit_{symbol}_{side}_{closed_in_lookback}_in_{lookback_minutes}m"
    return False, ""


def pct(a: float, b: float) -> float:
    if not b:
        return 0.0
    return (a - b) / b * 100.0


def ema(values: list[float], period: int) -> float:
    if not values:
        return 0.0
    k = 2.0 / (period + 1.0)
    v = values[0]
    for x in values[1:]:
        v = x * k + v * (1.0 - k)
    return v


def rsi(values: list[float], period: int = 14) -> float:
    if len(values) < period + 1:
        return 50.0
    gains = []
    losses = []
    for prev, cur in zip(values[-period-1:-1], values[-period:]):
        d = cur - prev
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def compact_dict(data: Any, keys: list[str]) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    return {k: data.get(k) for k in keys if k in data}


def close_series(symbols: dict[str, Any], symbol: str, timeframe: str, limit: int = 80) -> list[float]:
    bars = ((symbols.get(symbol) or {}).get(timeframe) or [])[-limit:]
    closed = [b for b in bars if isinstance(b, dict) and b.get("closed")]
    src = closed[-limit:] if closed else bars
    return [safe_float(b.get("close")) for b in src if safe_float(b.get("close")) > 0]


def returns(values: list[float]) -> list[float]:
    out: list[float] = []
    for i in range(1, len(values)):
        prev = values[i - 1]
        cur = values[i]
        if prev:
            out.append((cur - prev) / prev)
    return out


def pearson(a: list[float], b: list[float]) -> float | None:
    n = min(len(a), len(b))
    if n < 8:
        return None
    x = a[-n:]
    y = b[-n:]
    mx = sum(x) / n
    my = sum(y) / n
    vx = sum((v - mx) ** 2 for v in x)
    vy = sum((v - my) ** 2 for v in y)
    if not vx or not vy:
        return None
    cov = sum((x[i] - mx) * (y[i] - my) for i in range(n))
    return cov / math.sqrt(vx * vy)


def pct_change(values: list[float], lookback: int) -> float | None:
    if len(values) <= lookback or not values[-1 - lookback]:
        return None
    return pct(values[-1], values[-1 - lookback])


def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if v is None:
            return default
        x = float(v)
        if math.isnan(x) or math.isinf(x):
            return default
        return x
    except Exception:
        return default


def timeframe_value(mapping: Any, timeframe: str, default: float) -> float:
    if isinstance(mapping, dict):
        return safe_float(mapping.get(str(timeframe), default), default)
    return default


def pullback_current_bar_volume_check(
    *,
    market: dict[str, Any],
    config: dict[str, Any],
    entry_style: str,
    formation_state: str,
) -> dict[str, Any]:
    """Require live participation for pullback LIMIT entries.

    BASUSDT exposed the missing condition: aggregate volume can be healthy while
    the actual entry candle is nearly inactive. A pullback turn is only useful
    when the current candle has enough participation to prove the retest is
    being traded now, not merely visible in stale/aggregate context.
    """
    cfg = config.get("watch_candidate_trigger") if isinstance(config.get("watch_candidate_trigger"), dict) else {}
    if not bool(cfg.get("require_pullback_current_bar_volume", True)):
        return {"ok": True, "reason": "pullback_current_bar_volume_disabled"}
    if str(entry_style or "").lower() != "pullback":
        return {"ok": True, "reason": "not_pullback_entry"}

    tf = str(market.get("timeframe") or "")
    current_bar_volume = safe_float(market.get("current_bar_volume_ratio"))
    aggregate_volume = safe_float(market.get("volume_ratio"))
    base_min = timeframe_value(
        cfg.get("pullback_min_current_bar_volume_ratio_by_timeframe"),
        tf,
        0.35 if tf == "15m" else 0.30 if tf == "1h" else 0.25 if tf == "4h" else 0.35,
    )
    late_min = timeframe_value(
        cfg.get("late_extension_pullback_min_current_bar_volume_ratio_by_timeframe"),
        tf,
        0.65 if tf == "15m" else 0.55 if tf == "1h" else 0.45 if tf == "4h" else base_min,
    )
    min_required = late_min if formation_state == "late_extension" else base_min
    ok = current_bar_volume >= min_required
    if not ok and formation_state != "late_extension" and bool(cfg.get("pullback_current_bar_volume_aggregate_override_enabled", True)):
        aggregate_min = timeframe_value(
            cfg.get("pullback_current_bar_volume_aggregate_override_min_by_timeframe"),
            tf,
            2.0 if tf == "15m" else 1.8 if tf == "1h" else 1.6 if tf == "4h" else 2.0,
        )
        current_floor = timeframe_value(
            cfg.get("pullback_current_bar_volume_aggregate_override_min_current_by_timeframe"),
            tf,
            0.20 if tf == "15m" else 0.18 if tf == "1h" else 0.15 if tf == "4h" else 0.20,
        )
        if aggregate_volume >= aggregate_min and current_bar_volume >= current_floor:
            return {
                "ok": True,
                "reason": "pullback_current_bar_volume_aggregate_override",
                "timeframe": tf,
                "formation_timing_state": formation_state,
                "current_bar_volume_ratio": round(current_bar_volume, 6),
                "aggregate_volume_ratio": round(aggregate_volume, 6),
                "min_current_bar_volume_ratio": round(min_required, 6),
                "aggregate_override_min": round(aggregate_min, 6),
                "aggregate_override_current_floor": round(current_floor, 6),
            }
    return {
        "ok": ok,
        "reason": "pullback_current_bar_volume_ok" if ok else "pullback_current_bar_volume_below_minimum",
        "timeframe": tf,
        "formation_timing_state": formation_state,
        "current_bar_volume_ratio": round(current_bar_volume, 6),
        "aggregate_volume_ratio": round(aggregate_volume, 6),
        "min_current_bar_volume_ratio": round(min_required, 6),
    }


def signal_reason_text(signal: dict[str, Any]) -> str:
    raw = signal.get("reason")
    if isinstance(raw, list):
        return " ".join(str(x) for x in raw).lower()
    return str(raw or "").lower()


def reason_marker_float_from_text(reason_text: str, marker_name: str) -> float:
    marker_text = f"{marker_name}:"
    if marker_text not in reason_text:
        return 0.0
    try:
        tail = reason_text.split(marker_text, 1)[1]
        token = re.split(r"[\s|,;\]]+", tail, maxsplit=1)[0]
        return safe_float(token)
    except Exception:
        return 0.0


def strong_4h_momentum_profile_ok(
    *,
    side: str,
    formation_is_early: bool,
    early_momentum_profile_ok: bool,
    favorable_evidence: list[str] | set[str],
    risk_pct: float,
    tp2_r: float,
    tp1_pct: float,
    tp2_pct: float,
    spread_bps: float,
    config: dict[str, Any],
) -> bool:
    """Allow only evidence-backed 4h momentum profiles to carry wider targets.

    This is not a global loosen. It is the contract for the user's target class:
    early 4h continuation with volume/relative-strength proof and clean spread.
    """
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    cfg = policy.get("llm_profile_strength_contract") if isinstance(policy.get("llm_profile_strength_contract"), dict) else {}
    evidence = {str(x) for x in favorable_evidence}
    max_risk = safe_float(cfg.get("strong_4h_momentum_max_risk_pct"), 5.5)
    max_tp1 = safe_float(cfg.get("strong_4h_momentum_max_tp1_pct"), 7.5)
    max_tp2 = safe_float(cfg.get("strong_4h_momentum_max_tp2_pct"), 14.0)
    max_spread = safe_float(cfg.get("strong_4h_momentum_max_spread_bps"), 5.0)
    min_tp2_r = safe_float(cfg.get("strong_4h_momentum_min_tp2_r"), 2.2)
    relative_strength_ok = (
        (side == "long" and "relative_strength_long" in evidence)
        or (side == "short" and "relative_strength_short" in evidence)
    )
    return bool(
        formation_is_early
        and early_momentum_profile_ok
        and "volume_participation" in evidence
        and relative_strength_ok
        and "btc_eth_context_support" in evidence
        and "spread_clean" in evidence
        and risk_pct <= max_risk
        and tp1_pct <= max_tp1
        and tp2_pct <= max_tp2
        and tp2_r >= min_tp2_r
        and (not spread_bps or spread_bps <= max_spread)
    )


def extended_pullback_quality_check(
    *,
    market: dict[str, Any],
    config: dict[str, Any],
    side: str,
    entry_style: str,
    reason_text: str = "",
    move_from_watch_pct: float | None = None,
    retest_depth_pct: float | None = None,
) -> dict[str, Any]:
    """Validate late/extended pullback quality without killing the watch state.

    Extended moves are not blocked globally. They may still trade as pullback
    continuations when the retest is live, deep enough, volume-backed, and not
    fighting the detected trend. Otherwise the candidate stays in watch/reversal
    flow instead of producing a stale same-direction LIMIT entry.
    """
    side = str(side or "").lower()
    entry_style = str(entry_style or "").lower()
    tf = str(market.get("timeframe") or "")
    formation_state = str(market.get("formation_timing_state") or "")
    formation_side = str(market.get("formation_entry_side") or "")
    reversal_side = str(market.get("exhaustion_reversal_direction") or market.get("reversal_candidate_side") or "")
    trend = str(market.get("trend") or "").lower()
    watch_cfg = config.get("watch_candidate_trigger") if isinstance(config.get("watch_candidate_trigger"), dict) else {}
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}

    if entry_style != "pullback":
        return {"ok": True, "reason": "not_pullback_entry"}

    move_from_watch = (
        safe_float(move_from_watch_pct)
        if move_from_watch_pct is not None
        else reason_marker_float_from_text(reason_text, "move_from_watch")
    )
    retest_depth = (
        safe_float(retest_depth_pct)
        if retest_depth_pct is not None
        else reason_marker_float_from_text(reason_text, "extended_pullback_retest")
    )
    max_continuation_move = timeframe_value(
        watch_cfg.get("max_move_from_watch_pct_for_continuation_by_timeframe"),
        tf,
        safe_float(watch_cfg.get("max_move_from_watch_pct_for_continuation"), 5.0),
    )
    max_extended_move = timeframe_value(
        watch_cfg.get("max_extended_pullback_move_from_watch_pct_by_timeframe"),
        tf,
        safe_float(watch_cfg.get("max_extended_pullback_move_from_watch_pct"), 18.0),
    )
    max_extended_live_impulse = timeframe_value(
        watch_cfg.get("max_extended_pullback_live_impulse_pct_by_timeframe"),
        tf,
        safe_float(watch_cfg.get("max_extended_pullback_live_impulse_pct"), max_continuation_move),
    )
    min_retest_depth = timeframe_value(
        watch_cfg.get("min_extended_pullback_retest_pct_by_timeframe"),
        tf,
        safe_float(watch_cfg.get("min_extended_pullback_retest_pct"), 0.75),
    )
    min_current_volume = timeframe_value(
        watch_cfg.get("late_extension_pullback_min_current_bar_volume_ratio_by_timeframe"),
        tf,
        0.65 if tf == "15m" else 0.55 if tf == "1h" else 0.45 if tf == "4h" else 0.65,
    )
    min_aggregate_volume = safe_float(
        watch_cfg.get("min_extended_pullback_retest_volume"),
        safe_float(watch_cfg.get("min_live_volume_ratio"), 1.2),
    )
    current_volume = safe_float(market.get("current_bar_volume_ratio"))
    aggregate_volume = safe_float(market.get("volume_ratio"))
    current_bar_move = safe_float(market.get("current_bar_move_pct"))
    current_bar_open_move = safe_float(market.get("current_bar_open_move_pct"))
    same_direction_live_move = max(
        current_bar_move if side == "long" else -current_bar_move if side == "short" else 0.0,
        current_bar_open_move if side == "long" else -current_bar_open_move if side == "short" else 0.0,
        0.0,
    )
    reason_l = str(reason_text or "").lower()
    explicit_reversal_break = bool(
        reversal_side == side
        and (
            "watch_reversal_break_trigger" in reason_l
            or "exhaustion_reversal_confirmation" in reason_l
            or str(market.get("entry_timing_label") or "").lower() == "watch_reversal_break"
            or str(market.get("setup_type") or "").lower() == "exhaustion_reversal"
        )
    )
    overmax_pullback_requires_reversal_break = bool(
        watch_cfg.get("overmax_extended_pullback_requires_reversal_break", True)
    )

    extended_move = move_from_watch > max_continuation_move
    late_extension_same_side = formation_state == "late_extension" and formation_side == side
    if not extended_move and not late_extension_same_side:
        return {
            "ok": True,
            "reason": "not_extended_pullback",
            "timeframe": tf,
            "move_from_watch_pct": round(move_from_watch, 6),
            "max_continuation_move_pct": round(max_continuation_move, 6),
        }

    reasons: list[str] = []
    if move_from_watch > max_extended_move:
        if reversal_side != side:
            reasons.append("extended_pullback_move_from_watch_above_max")
        elif overmax_pullback_requires_reversal_break and not explicit_reversal_break:
            reasons.append("overmax_extended_pullback_requires_explicit_reversal_break")
    if retest_depth < min_retest_depth:
        reasons.append("extended_pullback_retest_depth_below_minimum")
    if current_volume < min_current_volume:
        reasons.append("extended_pullback_current_bar_volume_below_minimum")
    if max(current_volume, aggregate_volume) < min_aggregate_volume:
        reasons.append("extended_pullback_volume_below_minimum")
    if side_conflicts_with_trend(side, trend) and reversal_side != side:
        reasons.append(f"extended_pullback_trend_conflict_requires_reversal_{trend}")
    if same_direction_live_move > max_extended_live_impulse and reversal_side != side:
        reasons.append("extended_pullback_live_impulse_still_chasing")

    return {
        "ok": not reasons,
        "reason": "extended_pullback_quality_ok" if not reasons else reasons[0],
        "reasons": reasons,
        "timeframe": tf,
        "side": side,
        "formation_timing_state": formation_state,
        "formation_entry_side": formation_side,
        "trend": trend,
        "reversal_side": reversal_side,
        "move_from_watch_pct": round(move_from_watch, 6),
        "max_continuation_move_pct": round(max_continuation_move, 6),
        "max_extended_move_from_watch_pct": round(max_extended_move, 6),
        "retest_depth_pct": round(retest_depth, 6),
        "min_retest_depth_pct": round(min_retest_depth, 6),
        "current_bar_volume_ratio": round(current_volume, 6),
        "aggregate_volume_ratio": round(aggregate_volume, 6),
        "min_current_bar_volume_ratio": round(min_current_volume, 6),
        "min_extended_pullback_volume": round(min_aggregate_volume, 6),
        "same_direction_live_move_pct": round(same_direction_live_move, 6),
        "max_extended_live_impulse_pct": round(max_extended_live_impulse, 6),
        "extended_move": bool(extended_move),
        "late_extension_same_side": bool(late_extension_same_side),
        "explicit_reversal_break": bool(explicit_reversal_break),
        "overmax_extended_pullback_requires_reversal_break": bool(overmax_pullback_requires_reversal_break),
    }


def calc_rr_metrics(side: str, entry: float, stop: float, tp1: float, tp2: float) -> dict[str, float]:
    if entry <= 0 or stop <= 0 or tp1 <= 0 or tp2 <= 0:
        return {"risk_pct": 0.0, "tp1_r": 0.0, "tp2_r": 0.0}
    if side == "long":
        risk = entry - stop
        tp1_dist = tp1 - entry
        tp2_dist = tp2 - entry
    else:
        risk = stop - entry
        tp1_dist = entry - tp1
        tp2_dist = entry - tp2
    if risk <= 0:
        return {"risk_pct": 0.0, "tp1_r": 0.0, "tp2_r": 0.0}
    return {
        "risk_pct": abs(risk / entry) * 100.0,
        "tp1_r": tp1_dist / risk if risk else 0.0,
        "tp2_r": tp2_dist / risk if risk else 0.0,
    }


def nested_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def first_positive_float(*values: Any) -> float:
    for value in values:
        parsed = safe_float(value)
        if parsed > 0:
            return parsed
    return 0.0


def build_llm_momentum_stop_probe(
    *,
    signal: dict[str, Any],
    market: dict[str, Any],
    cfg: dict[str, Any],
    tf: str,
    side: str,
    entry: float,
    stop: float,
    buffer_abs: float,
) -> dict[str, Any]:
    momentum_cfg = cfg.get("momentum_stop_contract") if isinstance(cfg.get("momentum_stop_contract"), dict) else {}
    enabled = bool(momentum_cfg.get("enabled", True))
    entry_style = str(signal.get("entry_style") or "market").lower()
    apply_styles = {str(x).lower() for x in (momentum_cfg.get("apply_entry_styles") or ["market", "breakout"])}
    formation_state = str(market.get("formation_timing_state") or "")
    formation_side = str(market.get("formation_entry_side") or "").lower()
    impulse_side = str(market.get("opening_impulse_direction") or "").lower()
    phase = str(market.get("current_bar_phase") or "")
    live_volume = safe_float(market.get("current_bar_volume_ratio"))
    elapsed = safe_float(market.get("current_bar_elapsed_seconds"))
    open_move = safe_float(market.get("current_bar_open_move_pct"))
    live_move = safe_float(market.get("current_bar_move_pct"))
    effective_move = max(abs(open_move), abs(live_move))
    max_move = timeframe_value(momentum_cfg.get("max_effective_move_pct_by_timeframe"), tf, 3.6 if tf == "15m" else 5.25 if tf == "1h" else 6.0)
    min_volume_base = timeframe_value(momentum_cfg.get("min_live_volume_ratio_by_timeframe"), tf, 0.6 if tf == "15m" else 0.7 if tf == "1h" else 0.8)
    min_volume_floor = timeframe_value(momentum_cfg.get("min_live_volume_floor_by_timeframe"), tf, 0.35 if tf == "15m" else 0.4 if tf == "1h" else 0.45)
    max_elapsed = timeframe_value(momentum_cfg.get("max_elapsed_seconds_by_timeframe"), tf, 300.0 if tf == "15m" else 900.0 if tf == "1h" else 3600.0)
    elapsed_progress = elapsed / max_elapsed if max_elapsed > 0 and elapsed > 0 else 1.0
    # Early in a live candle, volume ratio is naturally incomplete. Keep a hard
    # floor, then ramp to the full threshold instead of declaring the first
    # seconds of a valid impulse invisible.
    min_volume = max(min_volume_floor, min_volume_base * max(0.5, min(1.0, elapsed_progress)))
    live_high = first_positive_float(market.get("live_high"), market.get("current_bar_high"))
    live_low = first_positive_float(market.get("live_low"), market.get("current_bar_low"))
    same_side = formation_side == side or impulse_side == side or (impulse_side == "up" and side == "long") or (impulse_side == "down" and side == "short")
    current_extreme = live_low if side == "long" else live_high if side == "short" else 0.0
    reasons: list[str] = []
    if not enabled:
        reasons.append("momentum_stop_disabled")
    if entry_style not in apply_styles:
        reasons.append(f"entry_style_not_momentum:{entry_style or '-'}")
    if formation_state != "early_formation":
        reasons.append(f"formation_not_early:{formation_state or '-'}")
    if not same_side:
        reasons.append(f"side_not_aligned:formation:{formation_side or '-'}:impulse:{impulse_side or '-'}")
    if phase != "early_open":
        reasons.append(f"phase_not_early_open:{phase or '-'}")
    if elapsed <= 0 or elapsed > max_elapsed:
        reasons.append(f"elapsed_outside_window:{round(elapsed, 3)}>{round(max_elapsed, 3)}")
    if effective_move <= 0 or effective_move > max_move:
        reasons.append(f"effective_move_outside_window:{round(effective_move, 4)}>{round(max_move, 4)}")
    if live_volume < min_volume:
        reasons.append(f"live_volume_below:{round(live_volume, 4)}<{round(min_volume, 4)}")
    if current_extreme <= 0:
        reasons.append("missing_live_extreme")
    if buffer_abs <= 0:
        reasons.append("missing_momentum_buffer")

    proposed_stop = 0.0
    if not reasons:
        proposed_stop = current_extreme - buffer_abs if side == "long" else current_extreme + buffer_abs
    return {
        "enabled": enabled,
        "eligible": not reasons,
        "reason": "momentum_stop_eligible" if not reasons else reasons[0],
        "reasons": reasons,
        "proposed_stop": round(proposed_stop, 10),
        "metrics": {
            "entry_style": entry_style,
            "formation_timing_state": formation_state,
            "formation_entry_side": formation_side,
            "opening_impulse_direction": impulse_side,
            "current_bar_phase": phase,
            "current_bar_elapsed_seconds": round(elapsed, 6),
            "current_bar_open_move_pct": round(open_move, 6),
            "current_bar_move_pct": round(live_move, 6),
            "effective_move_pct": round(effective_move, 6),
            "max_effective_move_pct": round(max_move, 6),
            "current_bar_volume_ratio": round(live_volume, 6),
            "min_live_volume_ratio": round(min_volume, 6),
            "base_min_live_volume_ratio": round(min_volume_base, 6),
            "volume_floor": round(min_volume_floor, 6),
            "elapsed_progress": round(elapsed_progress, 6),
            "live_high": round(live_high, 10),
            "live_low": round(live_low, 10),
            "old_stop": round(stop, 10),
            "buffer_abs": round(buffer_abs, 10),
        },
    }


def build_llm_structure_stop_contract(
    signal: dict[str, Any],
    market: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    cfg = policy.get("llm_structure_stop_contract") if isinstance(policy.get("llm_structure_stop_contract"), dict) else {}
    enabled = bool(cfg.get("enabled", True))
    tf = str(signal.get("timeframe") or market.get("timeframe") or "")
    side = str(signal.get("side") or "").lower()
    entry = safe_float(signal.get("entry"))
    stop = safe_float(signal.get("stop"))
    tp1 = safe_float(signal.get("tp1"))
    tp2 = safe_float(signal.get("tp2"))
    base_metrics = calc_rr_metrics(side, entry, stop, tp1, tp2)
    schema = str(cfg.get("schema_version") or "llm_structure_stop_contract_v1")
    base = {
        "schema_version": schema,
        "enabled": enabled,
        "proof": "pass",
        "reason": "structure_stop_ok",
        "adjusted": False,
        "blockers": [],
        "warnings": [],
        "old_stop": round(stop, 10),
        "new_stop": round(stop, 10),
        "metrics": {
            "old_risk_pct": round(safe_float(base_metrics.get("risk_pct")), 6),
            "new_risk_pct": round(safe_float(base_metrics.get("risk_pct")), 6),
            "old_tp1_r": round(safe_float(base_metrics.get("tp1_r")), 6),
            "old_tp2_r": round(safe_float(base_metrics.get("tp2_r")), 6),
            "new_tp1_r": round(safe_float(base_metrics.get("tp1_r")), 6),
            "new_tp2_r": round(safe_float(base_metrics.get("tp2_r")), 6),
            "risk_expand_mult": 1.0,
        },
    }
    if not enabled:
        base["proof"] = "disabled"
        base["reason"] = "contract_disabled"
        return base
    if side not in {"long", "short"} or min(entry, stop, tp1, tp2) <= 0:
        return {**base, "proof": "fail", "reason": "invalid_price_geometry", "blockers": ["invalid_price_geometry"]}

    skill_pack = nested_dict(market.get("skill_market_pack"))
    range_state = nested_dict(skill_pack.get("range_state"))
    technical = nested_dict(skill_pack.get("technical"))
    indicators = nested_dict(technical.get("indicator_values"))
    recent_low = first_positive_float(range_state.get("recent_low"))
    recent_high = first_positive_float(range_state.get("recent_high"))
    atr14 = first_positive_float(indicators.get("atr14"))
    buffer_mult = timeframe_value(cfg.get("atr_buffer_mult_by_timeframe"), tf, 0.25)
    min_buffer_bps = safe_float(cfg.get("min_buffer_bps"), 4.0)
    atr_buffer = atr14 * buffer_mult if atr14 > 0 else 0.0
    bps_buffer = entry * min_buffer_bps / 10000.0 if entry > 0 else 0.0
    buffer_abs = max(atr_buffer, bps_buffer)
    momentum_cfg = cfg.get("momentum_stop_contract") if isinstance(cfg.get("momentum_stop_contract"), dict) else {}
    momentum_buffer_mult = timeframe_value(momentum_cfg.get("atr_buffer_mult_by_timeframe"), tf, buffer_mult)
    momentum_min_buffer_bps = safe_float(momentum_cfg.get("min_buffer_bps"), min_buffer_bps)
    momentum_atr_buffer = atr14 * momentum_buffer_mult if atr14 > 0 else 0.0
    momentum_bps_buffer = entry * momentum_min_buffer_bps / 10000.0 if entry > 0 else 0.0
    momentum_buffer_abs = max(momentum_atr_buffer, momentum_bps_buffer)
    momentum_probe = build_llm_momentum_stop_probe(
        signal=signal,
        market=market,
        cfg=cfg,
        tf=tf,
        side=side,
        entry=entry,
        stop=stop,
        buffer_abs=momentum_buffer_abs,
    )
    base["evidence"] = {
        "source": "skill_market_pack.range_state",
        "recent_low": round(recent_low, 10),
        "recent_high": round(recent_high, 10),
        "atr14": round(atr14, 10),
        "atr_buffer_mult": round(buffer_mult, 6),
        "min_buffer_bps": round(min_buffer_bps, 6),
        "buffer_abs": round(buffer_abs, 10),
        "momentum_stop_contract": momentum_probe,
    }
    if momentum_probe.get("eligible"):
        proposed_stop = safe_float(momentum_probe.get("proposed_stop"))
        needs_adjust = (side == "long" and stop >= proposed_stop) or (side == "short" and stop <= proposed_stop)
        if not needs_adjust:
            base["reason"] = "momentum_stop_already_beyond_live_extreme"
            base["structure_stop"] = round(proposed_stop, 10)
            base["evidence"]["source"] = "live_bar.momentum_stop_contract"
            return base
        new_metrics = calc_rr_metrics(side, entry, proposed_stop, tp1, tp2)
        old_risk = abs(entry - stop)
        new_risk = abs(entry - proposed_stop)
        risk_expand = new_risk / old_risk if old_risk > 0 else 999.0
        max_expand = safe_float(cfg.get("max_risk_expand_mult"), 1.75)
        max_risk_pct = timeframe_value(cfg.get("max_risk_pct_by_timeframe") or policy.get("max_risk_pct_by_timeframe"), tf, 1.5)
        min_tp1_r = timeframe_value(cfg.get("min_tp1_r_after_adjust_by_timeframe") or policy.get("min_tp1_r_by_timeframe"), tf, 1.0)
        min_tp2_r = timeframe_value(cfg.get("min_tp2_r_after_adjust_by_timeframe") or policy.get("min_tp2_r_by_timeframe"), tf, 2.0)
        max_tp1_pct = timeframe_value(policy.get("max_tp1_pct_by_timeframe"), tf, 999.0)
        max_tp2_pct = timeframe_value(policy.get("max_tp2_pct_by_timeframe"), tf, 999.0)
        momentum_target_adjusted = False
        momentum_new_tp1 = tp1
        momentum_new_tp2 = tp2
        momentum_metrics = new_metrics
        if (
            safe_float(new_metrics.get("tp1_r")) < min_tp1_r
            or safe_float(new_metrics.get("tp2_r")) < min_tp2_r
        ):
            proposed_tp1 = entry + new_risk * min_tp1_r if side == "long" else entry - new_risk * min_tp1_r
            proposed_tp2 = entry + new_risk * min_tp2_r if side == "long" else entry - new_risk * min_tp2_r
            proposed_tp1_pct = abs((proposed_tp1 - entry) / entry) * 100.0 if entry else 0.0
            proposed_tp2_pct = abs((proposed_tp2 - entry) / entry) * 100.0 if entry else 0.0
            valid_target_geometry = (
                (side == "long" and proposed_stop < entry < proposed_tp1 < proposed_tp2)
                or (side == "short" and proposed_stop > entry > proposed_tp1 > proposed_tp2)
            )
            if valid_target_geometry and proposed_tp1_pct <= max_tp1_pct and proposed_tp2_pct <= max_tp2_pct:
                momentum_target_adjusted = True
                momentum_new_tp1 = proposed_tp1
                momentum_new_tp2 = proposed_tp2
                momentum_metrics = calc_rr_metrics(side, entry, proposed_stop, momentum_new_tp1, momentum_new_tp2)
        blockers: list[str] = []
        if risk_expand > max_expand:
            blockers.append(f"momentum_stop_expand_gt_{max_expand}")
        if safe_float(new_metrics.get("risk_pct")) > max_risk_pct:
            blockers.append(f"momentum_stop_risk_pct_gt_{max_risk_pct}")
        eps = 1e-9
        if safe_float(momentum_metrics.get("tp1_r")) + eps < min_tp1_r:
            blockers.append(f"momentum_stop_tp1_r_lt_{min_tp1_r}")
        if safe_float(momentum_metrics.get("tp2_r")) + eps < min_tp2_r:
            blockers.append(f"momentum_stop_tp2_r_lt_{min_tp2_r}")
        proof = "fail" if blockers else "pass"
        reason = blockers[0] if blockers else ("momentum_stop_and_targets_adjusted" if momentum_target_adjusted else "momentum_stop_adjusted")
        return {
            **base,
            "proof": proof,
            "reason": reason,
            "adjusted": not blockers,
            "blockers": blockers,
            "old_stop": round(stop, 10),
            "new_stop": round(proposed_stop, 10),
            "new_tp1": round(momentum_new_tp1, 10) if momentum_target_adjusted else None,
            "new_tp2": round(momentum_new_tp2, 10) if momentum_target_adjusted else None,
            "structure_stop": round(proposed_stop, 10),
            "evidence": {**base["evidence"], "source": "live_bar.momentum_stop_contract"},
            "metrics": {
                "old_risk_pct": round(safe_float(base_metrics.get("risk_pct")), 6),
                "new_risk_pct": round(safe_float(new_metrics.get("risk_pct")), 6),
                "old_tp1_r": round(safe_float(base_metrics.get("tp1_r")), 6),
                "old_tp2_r": round(safe_float(base_metrics.get("tp2_r")), 6),
                "original_target_tp1_r_after_stop": round(safe_float(new_metrics.get("tp1_r")), 6),
                "original_target_tp2_r_after_stop": round(safe_float(new_metrics.get("tp2_r")), 6),
                "new_tp1_r": round(safe_float(momentum_metrics.get("tp1_r")), 6),
                "new_tp2_r": round(safe_float(momentum_metrics.get("tp2_r")), 6),
                "risk_expand_mult": round(risk_expand, 6),
                "max_risk_expand_mult": round(max_expand, 6),
                "max_risk_pct": round(max_risk_pct, 6),
                "momentum_target_adjusted": bool(momentum_target_adjusted),
                "max_tp1_pct": round(max_tp1_pct, 6),
                "max_tp2_pct": round(max_tp2_pct, 6),
                "min_tp1_r_after_adjust": round(min_tp1_r, 6),
                "min_tp2_r_after_adjust": round(min_tp2_r, 6),
            },
        }
    reversal_side = str(market.get("exhaustion_reversal_direction") or market.get("reversal_candidate_side") or "").lower()
    rsi14 = safe_float(market.get("rsi14"), 50.0)
    oversold_state = str(market.get("overbought_oversold_state") or "")
    live_volume = safe_float(market.get("current_bar_volume_ratio"))
    aggregate_volume = safe_float(market.get("volume_ratio"))
    live_high = first_positive_float(market.get("live_high"), market.get("current_bar_high"))
    live_low = first_positive_float(market.get("live_low"), market.get("current_bar_low"))
    reversal_cfg = cfg.get("reversal_stop_contract") if isinstance(cfg.get("reversal_stop_contract"), dict) else {}
    reversal_enabled = bool(reversal_cfg.get("enabled", True))
    reversal_volume_min = timeframe_value(reversal_cfg.get("min_volume_ratio_by_timeframe"), tf, 0.5 if tf == "15m" else 0.65 if tf == "1h" else 0.8)
    reversal_atr_mult = timeframe_value(reversal_cfg.get("atr_buffer_mult_by_timeframe"), tf, momentum_buffer_mult)
    reversal_min_bps = safe_float(reversal_cfg.get("min_buffer_bps"), momentum_min_buffer_bps)
    reversal_buffer_abs = max(atr14 * reversal_atr_mult if atr14 > 0 else 0.0, entry * reversal_min_bps / 10000.0 if entry > 0 else 0.0)
    reversal_stop_eligible = bool(
        reversal_enabled
        and reversal_side == side
        and (
            (side == "long" and (rsi14 <= 35.0 or oversold_state == "oversold") and live_low > 0)
            or (side == "short" and (rsi14 >= 65.0 or oversold_state == "overbought") and live_high > 0)
        )
        and max(live_volume, aggregate_volume) >= reversal_volume_min
        and reversal_buffer_abs > 0
    )
    base["evidence"]["reversal_stop_contract"] = {
        "enabled": reversal_enabled,
        "eligible": reversal_stop_eligible,
        "reason": "reversal_stop_eligible" if reversal_stop_eligible else "reversal_stop_not_eligible",
        "exhaustion_reversal_direction": reversal_side,
        "rsi14": round(rsi14, 6),
        "overbought_oversold_state": oversold_state,
        "current_bar_volume_ratio": round(live_volume, 6),
        "volume_ratio": round(aggregate_volume, 6),
        "min_volume_ratio": round(reversal_volume_min, 6),
        "live_high": round(live_high, 10),
        "live_low": round(live_low, 10),
        "buffer_abs": round(reversal_buffer_abs, 10),
    }
    if reversal_stop_eligible:
        proposed_stop = live_low - reversal_buffer_abs if side == "long" else live_high + reversal_buffer_abs
        needs_adjust = (side == "long" and stop >= proposed_stop) or (side == "short" and stop <= proposed_stop)
        if not needs_adjust:
            base["reason"] = "reversal_stop_already_beyond_live_extreme"
            base["structure_stop"] = round(proposed_stop, 10)
            base["evidence"]["source"] = "live_bar.reversal_stop_contract"
            return base
        new_metrics = calc_rr_metrics(side, entry, proposed_stop, tp1, tp2)
        old_risk = abs(entry - stop)
        new_risk = abs(entry - proposed_stop)
        risk_expand = new_risk / old_risk if old_risk > 0 else 999.0
        max_expand = safe_float(reversal_cfg.get("max_risk_expand_mult"), 4.0)
        max_risk_pct = timeframe_value(
            reversal_cfg.get("max_risk_pct_by_timeframe"),
            tf,
            2.8 if tf == "15m" else 5.25 if tf == "1h" else 6.5,
        )
        min_tp1_r = timeframe_value(reversal_cfg.get("min_tp1_r_after_adjust_by_timeframe") or cfg.get("min_tp1_r_after_adjust_by_timeframe") or policy.get("min_tp1_r_by_timeframe"), tf, 1.0)
        min_tp2_r = timeframe_value(reversal_cfg.get("min_tp2_r_after_adjust_by_timeframe") or cfg.get("min_tp2_r_after_adjust_by_timeframe") or policy.get("min_tp2_r_by_timeframe"), tf, 2.0)
        target_cap = recent_high if side == "long" else recent_low
        target_room_r = abs(target_cap - entry) / new_risk if target_cap > 0 and new_risk > 0 else 0.0
        proposed_tp1 = entry + new_risk * min_tp1_r if side == "long" else entry - new_risk * min_tp1_r
        proposed_tp2 = entry + new_risk * min_tp2_r if side == "long" else entry - new_risk * min_tp2_r
        adjusted_metrics = calc_rr_metrics(side, entry, proposed_stop, proposed_tp1, proposed_tp2)
        blockers: list[str] = []
        eps = 1e-9
        if risk_expand > max_expand + eps:
            blockers.append(f"reversal_stop_expand_gt_{max_expand}")
        if safe_float(new_metrics.get("risk_pct")) > max_risk_pct + eps:
            blockers.append(f"reversal_stop_risk_pct_gt_{max_risk_pct}")
        if target_room_r and target_room_r + eps < min_tp2_r:
            blockers.append(f"reversal_stop_target_room_r_lt_{min_tp2_r}")
        if safe_float(adjusted_metrics.get("tp1_r")) + eps < min_tp1_r:
            blockers.append(f"reversal_stop_tp1_r_lt_{min_tp1_r}")
        if safe_float(adjusted_metrics.get("tp2_r")) + eps < min_tp2_r:
            blockers.append(f"reversal_stop_tp2_r_lt_{min_tp2_r}")
        proof = "fail" if blockers else "pass"
        reason = blockers[0] if blockers else "reversal_stop_and_targets_adjusted"
        return {
            **base,
            "proof": proof,
            "reason": reason,
            "adjusted": not blockers,
            "blockers": blockers,
            "old_stop": round(stop, 10),
            "new_stop": round(proposed_stop, 10),
            "new_tp1": round(proposed_tp1, 10),
            "new_tp2": round(proposed_tp2, 10),
            "structure_stop": round(proposed_stop, 10),
            "evidence": {**base["evidence"], "source": "live_bar.reversal_stop_contract"},
            "metrics": {
                "old_risk_pct": round(safe_float(base_metrics.get("risk_pct")), 6),
                "new_risk_pct": round(safe_float(new_metrics.get("risk_pct")), 6),
                "old_tp1_r": round(safe_float(base_metrics.get("tp1_r")), 6),
                "old_tp2_r": round(safe_float(base_metrics.get("tp2_r")), 6),
                "original_target_tp1_r_after_stop": round(safe_float(new_metrics.get("tp1_r")), 6),
                "original_target_tp2_r_after_stop": round(safe_float(new_metrics.get("tp2_r")), 6),
                "new_tp1_r": round(safe_float(adjusted_metrics.get("tp1_r")), 6),
                "new_tp2_r": round(safe_float(adjusted_metrics.get("tp2_r")), 6),
                "risk_expand_mult": round(risk_expand, 6),
                "max_risk_expand_mult": round(max_expand, 6),
                "max_risk_pct": round(max_risk_pct, 6),
                "min_tp1_r_after_adjust": round(min_tp1_r, 6),
                "min_tp2_r_after_adjust": round(min_tp2_r, 6),
                "target_cap": round(target_cap, 10),
                "target_room_r": round(target_room_r, 6),
            },
        }
    if buffer_abs <= 0 or (side == "long" and recent_low <= 0) or (side == "short" and recent_high <= 0):
        base["warnings"].append("insufficient_structure_evidence")
        base["reason"] = "structure_stop_unverified_no_range_or_atr"
        return base

    proposed_stop = recent_low - buffer_abs if side == "long" else recent_high + buffer_abs
    needs_adjust = (side == "long" and stop >= proposed_stop) or (side == "short" and stop <= proposed_stop)
    if not needs_adjust:
        base["reason"] = "structure_stop_already_beyond_recent_extreme"
        base["structure_stop"] = round(proposed_stop, 10)
        return base

    new_metrics = calc_rr_metrics(side, entry, proposed_stop, tp1, tp2)
    old_risk = abs(entry - stop)
    new_risk = abs(entry - proposed_stop)
    risk_expand = new_risk / old_risk if old_risk > 0 else 999.0
    max_expand = safe_float(cfg.get("max_risk_expand_mult"), 1.75)
    max_risk_pct = timeframe_value(cfg.get("max_risk_pct_by_timeframe") or policy.get("max_risk_pct_by_timeframe"), tf, 1.5)
    min_tp1_r = timeframe_value(cfg.get("min_tp1_r_after_adjust_by_timeframe") or policy.get("min_tp1_r_by_timeframe"), tf, 1.0)
    min_tp2_r = timeframe_value(cfg.get("min_tp2_r_after_adjust_by_timeframe") or policy.get("min_tp2_r_by_timeframe"), tf, 2.0)
    max_tp1_pct = timeframe_value(policy.get("max_tp1_pct_by_timeframe"), tf, 999.0)
    max_tp2_pct = timeframe_value(policy.get("max_tp2_pct_by_timeframe"), tf, 999.0)
    profile_cfg = policy.get("llm_profile_strength_contract") if isinstance(policy.get("llm_profile_strength_contract"), dict) else {}
    reversal_wide_risk_cap = timeframe_value(
        profile_cfg.get("reversal_wide_risk_pct_by_timeframe"),
        tf,
        2.8 if tf == "15m" else 5.25 if tf == "1h" else 6.5,
    )
    trend = str(market.get("trend") or "mixed").lower()
    generic_reversal_target_adjusted = False
    generic_new_tp1 = tp1
    generic_new_tp2 = tp2
    generic_metrics = new_metrics
    if reversal_side == side and side_conflicts_with_trend(side, trend):
        proposed_tp1 = entry + new_risk * min_tp1_r if side == "long" else entry - new_risk * min_tp1_r
        proposed_tp2 = entry + new_risk * min_tp2_r if side == "long" else entry - new_risk * min_tp2_r
        proposed_tp1_pct = abs((proposed_tp1 - entry) / entry) * 100.0 if entry else 0.0
        proposed_tp2_pct = abs((proposed_tp2 - entry) / entry) * 100.0 if entry else 0.0
        valid_target_geometry = (
            (side == "long" and proposed_stop < entry < proposed_tp1 < proposed_tp2)
            or (side == "short" and proposed_stop > entry > proposed_tp1 > proposed_tp2)
        )
        if valid_target_geometry and proposed_tp1_pct <= max_tp1_pct and proposed_tp2_pct <= max_tp2_pct:
            generic_reversal_target_adjusted = True
            generic_new_tp1 = proposed_tp1
            generic_new_tp2 = proposed_tp2
            generic_metrics = calc_rr_metrics(side, entry, proposed_stop, generic_new_tp1, generic_new_tp2)
    structure_reversal_wide_ok = bool(
        reversal_side == side
        and side_conflicts_with_trend(side, trend)
        and safe_float(new_metrics.get("risk_pct")) <= reversal_wide_risk_cap
        and safe_float(generic_metrics.get("tp2_r")) + 1e-9 >= min_tp2_r
        and max(live_volume, aggregate_volume) >= reversal_volume_min
    )
    blockers: list[str] = []
    if risk_expand > max_expand:
        blockers.append(f"structure_stop_expand_gt_{max_expand}")
    if safe_float(new_metrics.get("risk_pct")) > max_risk_pct and not structure_reversal_wide_ok:
        blockers.append(f"structure_stop_risk_pct_gt_{max_risk_pct}")
    if safe_float(generic_metrics.get("tp1_r")) < min_tp1_r:
        blockers.append(f"structure_stop_tp1_r_lt_{min_tp1_r}")
    if safe_float(generic_metrics.get("tp2_r")) < min_tp2_r:
        blockers.append(f"structure_stop_tp2_r_lt_{min_tp2_r}")

    proof = "fail" if blockers else "pass"
    reason = blockers[0] if blockers else "structure_stop_adjusted"
    return {
        **base,
        "proof": proof,
        "reason": reason,
        "adjusted": not blockers,
        "blockers": blockers,
        "old_stop": round(stop, 10),
        "new_stop": round(proposed_stop, 10),
        "new_tp1": round(generic_new_tp1, 10) if generic_reversal_target_adjusted else None,
        "new_tp2": round(generic_new_tp2, 10) if generic_reversal_target_adjusted else None,
        "structure_stop": round(proposed_stop, 10),
        "metrics": {
            "old_risk_pct": round(safe_float(base_metrics.get("risk_pct")), 6),
            "new_risk_pct": round(safe_float(new_metrics.get("risk_pct")), 6),
            "old_tp1_r": round(safe_float(base_metrics.get("tp1_r")), 6),
            "old_tp2_r": round(safe_float(base_metrics.get("tp2_r")), 6),
            "new_tp1_r": round(safe_float(generic_metrics.get("tp1_r")), 6),
            "new_tp2_r": round(safe_float(generic_metrics.get("tp2_r")), 6),
            "risk_expand_mult": round(risk_expand, 6),
            "max_risk_expand_mult": round(max_expand, 6),
            "max_risk_pct": round(max_risk_pct, 6),
            "reversal_wide_risk_cap": round(reversal_wide_risk_cap, 6),
            "structure_reversal_wide_ok": bool(structure_reversal_wide_ok),
            "generic_reversal_target_adjusted": bool(generic_reversal_target_adjusted),
            "min_tp1_r_after_adjust": round(min_tp1_r, 6),
            "min_tp2_r_after_adjust": round(min_tp2_r, 6),
        },
    }


def side_conflicts_with_trend(side: str, trend: str) -> bool:
    trend = str(trend or "").lower()
    side = str(side or "").lower()
    if side == "long" and trend == "bear":
        return True
    if side == "short" and trend == "bull":
        return True
    return False


def strategy_contracts_are_soft(config: dict[str, Any]) -> bool:
    cfg = config.get("validator_contract_mode") if isinstance(config.get("validator_contract_mode"), dict) else {}
    # Strategy-quality contracts explain and score a trade. Ownership, source,
    # price geometry, and mathematically failed stop/target contracts stay hard.
    return bool(cfg.get("soft_strategy_contracts", True))


def is_hard_strategy_contract_failure(reason: str, payload: dict[str, Any] | None = None) -> bool:
    reason_l = str(reason or "").lower()
    blockers = []
    if isinstance(payload, dict):
        raw_blockers = payload.get("blockers") or payload.get("reasons") or []
        if isinstance(raw_blockers, list):
            blockers = [str(x).lower() for x in raw_blockers]
    text = "|".join([reason_l] + blockers)
    hard_tokens = (
        "invalid_price_geometry",
        "invalid_long_price_order",
        "invalid_short_price_order",
        "missing_entry_stop_or_tp",
        "unsupported",
        "stale",
        "fallback",
        "no_trade_authority",
        # These are not strategy preferences. They prove the proposed stop/target
        # geometry cannot carry the trade after structure-aware stop adjustment.
        "structure_stop_expand_gt",
        "structure_stop_risk_pct_gt",
        "structure_stop_tp1_r_lt",
        "structure_stop_tp2_r_lt",
        "momentum_stop_expand_gt",
        "momentum_stop_risk_pct_gt",
        "momentum_stop_tp1_r_lt",
        "momentum_stop_tp2_r_lt",
        "reversal_stop_expand_gt",
        "reversal_stop_risk_pct_gt",
        "reversal_stop_tp1_r_lt",
        "reversal_stop_tp2_r_lt",
        "reversal_stop_target_room_r_lt",
        # This is a mathematical risk contract, not a soft strategy opinion.
        # A plan that exceeds the policy risk ceiling must not be promoted as
        # a large-target/core trade by soft-contract mode.
        "risk_pct_gt_policy_ceiling",
        # Counter-trend continuation without reversal override: professionally
        # invalid (long into bear / short into bull, no exhaustion evidence),
        # not a soft preference. Root cause of 2026-07-14 PARTI counter-trend long.
        "trend_conflict_no_override",
        # TP1 reward below policy floor (sub-~1R first target): geometry too poor
        # to carry the trade. Measured exp -0.71 over n=18 (2026-07-14 contract audit).
        "tp1_r_lt_policy_floor",
    )
    return any(token in text for token in hard_tokens)


def append_soft_contract_warning(row: dict[str, Any], source: str, reason: str, payload: dict[str, Any] | None = None) -> None:
    warnings = row.get("soft_contract_warnings")
    if not isinstance(warnings, list):
        warnings = []
    item: dict[str, Any] = {
        "schema_version": "llm_soft_strategy_contract_warning_v1",
        "source": source,
        "reason": str(reason or "strategy_contract_softened"),
    }
    if isinstance(payload, dict):
        item["payload"] = payload
    warnings.append(item)
    row["soft_contract_warnings"] = warnings


def classify_setup_families(row: dict[str, Any]) -> list[str]:
    families: list[str] = []
    formation_state = str(row.get("formation_timing_state") or "")
    formation_side = str(row.get("formation_entry_side") or "")
    impulse = str(row.get("opening_impulse_direction") or "")
    reversal = str(row.get("exhaustion_reversal_direction") or row.get("reversal_candidate_side") or "")
    breakout_state = str(row.get("skill_breakout_state") or "").lower()
    pullback_state = str(row.get("skill_pullback_state") or "").lower()
    trend = str(row.get("trend") or "").lower()
    vol = max(safe_float(row.get("current_bar_volume_ratio")), safe_float(row.get("volume_ratio")))
    move_abs = max(abs(safe_float(row.get("current_bar_open_move_pct"))), abs(safe_float(row.get("current_bar_move_pct"))))
    if formation_state == "early_formation" or impulse:
        families.append("early_momentum_start")
    if formation_state == "active_continuation" or (trend in {"bull", "bear"} and move_abs > 0):
        families.append("trend_continuation")
    if "break" in breakout_state:
        families.append("breakout")
    if "pullback" in pullback_state or "retest" in pullback_state:
        families.append("pullback_retest")
    if "range" in breakout_state:
        families.append("range_breakout")
    if vol >= 1.5:
        families.append("volume_expansion")
    if move_abs >= 1.0:
        families.append("volatility_expansion")
    if reversal:
        families.append("exhaustion_reversal")
    if formation_state == "late_extension":
        families.append("late_extension_watch")
    if formation_side in {"long", "short"}:
        families.append(f"formation_side_{formation_side}")
    return sorted(set(families))


def _reason_tokens(signal: dict[str, Any]) -> set[str]:
    raw = signal.get("reason")
    if isinstance(raw, list):
        text = " ".join(str(x) for x in raw)
    else:
        text = str(raw or "")
    text = text.lower()
    tokens: set[str] = set()
    checks = {
        "early_formation": ["early_formation", "erken formasyon", "erken oluÅŸum"],
        "early_open_impulse_up": ["early_open_impulse_up", "early open impulse up"],
        "early_open_impulse_down": ["early_open_impulse_down", "early open impulse down"],
        "early_open_impulse": ["early_open_impulse", "early open impulse"],
        "opening_impulse_match": ["opening_impulse_match"],
        "early_move_market_entry_window": ["early_move_market_entry_window"],
        "high_rank_score": ["high_rank_score", "high rank", "puan sÄ±ralamasÄ± yÃ¼ksek"],
        "high_volume_ratio": ["high_volume_ratio", "strong_volume", "volume_ratio", "hacim oranÄ± yÃ¼ksek", "gÃ¼Ã§lÃ¼ hacim"],
        "market_bias_short": ["market_bias_short", "piyasa geneli kÄ±sa", "piyasa kÄ±sa"],
        "active_continuation": ["active_continuation", "aktif devam"],
        "bull_trend": ["bull_trend", "bull trend", "boÄŸa", "yÃ¼kseliÅŸ"],
        "bear_trend": ["bear_trend", "bear trend", "ayÄ±", "dÃ¼ÅŸÃ¼ÅŸ", "negatif trend"],
        "oversold": ["oversold", "aÅŸÄ±rÄ± sat", "dÃ¼ÅŸÃ¼k rsi"],
        "overbought": ["overbought", "aÅŸÄ±rÄ± al", "yÃ¼ksek rsi"],
        "relative_strength_positive": ["relative_strength_positive", "relative strength positive"],
        "relative_strength_negative": ["relative_strength_negative", "relative strength negative"],
        "btc_supportive": ["btc_supportive", "btc alignment supports"],
    }
    for token, needles in checks.items():
        if any(n in text for n in needles):
            tokens.add(token)
    return tokens


def build_llm_profile_strength_contract(
    signal: dict[str, Any],
    market: dict[str, Any],
    metrics: dict[str, float],
    config: dict[str, Any],
) -> dict[str, Any]:
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    cfg = policy.get("llm_profile_strength_contract") if isinstance(policy.get("llm_profile_strength_contract"), dict) else {}
    enabled = bool(cfg.get("enabled", True))
    tf = str(signal.get("timeframe") or market.get("timeframe") or "")
    side = str(signal.get("side") or "").lower()
    entry_style = str(signal.get("entry_style") or "").lower()
    confidence = max(0.0, min(1.0, safe_float(signal.get("confidence"))))
    trend = str(market.get("trend") or "").lower()
    formation_state = str(market.get("formation_timing_state") or "")
    formation_side = str(market.get("formation_entry_side") or "")
    reversal_side = str(market.get("exhaustion_reversal_direction") or market.get("reversal_candidate_side") or "")
    impulse_direction = str(market.get("opening_impulse_direction") or "")
    current_bar_state = str(market.get("current_bar_state") or "")
    btc_eth_context = market.get("btc_eth_context") if isinstance(market.get("btc_eth_context"), dict) else {}
    relative_strength_state = str(
        btc_eth_context.get("relative_strength_state")
        or market.get("relative_strength_state")
        or market.get("skill_relative_strength")
        or ""
    )
    btc_alignment = str(
        market.get("skill_btc_eth_alignment")
        or market.get("btc_eth_alignment")
        or btc_eth_context.get("btc_alignment")
        or ""
    )
    tokens = _reason_tokens(signal)

    spread_bps = safe_float(market.get("spread_bps"))
    live_volume_ratio = safe_float(market.get("current_bar_volume_ratio"))
    volume_ratio = safe_float(market.get("volume_ratio"))
    rsi14 = safe_float(market.get("rsi14"), 50.0)
    current_bar_open_move_pct = safe_float(market.get("current_bar_open_move_pct"))
    current_bar_move_pct = safe_float(market.get("current_bar_move_pct"))
    distance_ema25_pct = safe_float(market.get("distance_ema25_pct"))
    oversold_state = str(market.get("overbought_oversold_state") or "")
    rank_score = safe_float(market.get("rank_score"))
    risk_pct = safe_float(metrics.get("risk_pct"))
    tp2_pct = 0.0
    tp1_pct = 0.0
    entry = safe_float(signal.get("entry"))
    tp1 = safe_float(signal.get("tp1"))
    tp2 = safe_float(signal.get("tp2"))
    if entry > 0 and tp1 > 0:
        tp1_pct = abs((tp1 - entry) / entry) * 100.0
    if entry > 0 and tp2 > 0:
        tp2_pct = abs((tp2 - entry) / entry) * 100.0

    max_15m_spread = timeframe_value(cfg.get("max_spread_bps_by_timeframe"), "15m", 8.0)
    min_tp2_pct = timeframe_value(cfg.get("min_tp2_pct_by_timeframe"), tf, 3.0 if tf == "15m" else 5.0)
    style_floor_cfg = cfg.get("min_tp2_pct_by_entry_style_timeframe")
    if isinstance(style_floor_cfg, dict):
        style_key = entry_style or "market"
        style_cfg = style_floor_cfg.get(style_key)
        if isinstance(style_cfg, dict):
            min_tp2_pct = timeframe_value(style_cfg, tf, min_tp2_pct)
        elif style_key in {"", "market"}:
            market_cfg = style_floor_cfg.get("market")
            if isinstance(market_cfg, dict):
                min_tp2_pct = timeframe_value(market_cfg, tf, min_tp2_pct)
    min_tp1_r = timeframe_value(policy.get("min_tp1_r_by_timeframe"), tf, 1.0)
    min_tp2_r = timeframe_value(policy.get("min_tp2_r_by_timeframe"), tf, 2.0)
    max_risk_pct = timeframe_value(policy.get("max_risk_pct_by_timeframe"), tf, 1.5)
    conflict_block = bool((policy.get("trend_conflict_blocks_by_timeframe") or {}).get(tf, False))
    conflict_override = safe_float(policy.get("trend_conflict_override_confidence"), 0.74)
    wide_4h_risk = timeframe_value(cfg.get("wide_4h_early_risk_pct"), "4h", 2.2)
    oversold_short_rsi = safe_float(cfg.get("oversold_short_chase_rsi"), 32.0)
    max_4h_market_move = safe_float(cfg.get("max_4h_market_chase_move_pct"), 6.0)
    max_4h_market_distance = safe_float(cfg.get("max_4h_market_chase_distance_ema25_pct"), 5.0)
    overbought_4h_market_long_rsi = safe_float(cfg.get("overbought_4h_market_long_rsi"), 70.0)
    oversold_4h_market_short_rsi = safe_float(cfg.get("oversold_4h_market_short_rsi"), 30.0)
    max_1h_late_pullback_move = safe_float(cfg.get("max_1h_late_pullback_move_pct"), 5.5)
    max_1h_late_pullback_distance = safe_float(cfg.get("max_1h_late_pullback_distance_ema25_pct"), 12.0)
    min_1h_late_pullback_retest_depth = safe_float(cfg.get("min_1h_late_pullback_retest_depth_pct"), 0.85)
    min_4h_early_impulse_pullback_volume = safe_float(cfg.get("min_4h_early_impulse_pullback_live_volume_ratio"), 0.8)

    favorable_evidence: list[str] = []
    warnings: list[str] = []
    blockers: list[str] = []

    if side == "long" and trend == "bull":
        favorable_evidence.append("trend_aligned_bull")
    if side == "short" and trend == "bear":
        favorable_evidence.append("trend_aligned_bear")
    if formation_side == side and formation_state in {"active_continuation", "early_formation"}:
        favorable_evidence.append(f"formation_{formation_state}_{side}")
    if reversal_side == side:
        favorable_evidence.append("exhaustion_reversal_aligned")
    if side == "long" and (impulse_direction == "up" or current_bar_state == "early_open_impulse_up" or "early_open_impulse_up" in tokens):
        favorable_evidence.append("opening_impulse_up_for_long")
    if side == "short" and (impulse_direction == "down" or current_bar_state == "early_open_impulse_down" or "early_open_impulse_down" in tokens):
        favorable_evidence.append("opening_impulse_down_for_short")
    if live_volume_ratio >= 1.0 or volume_ratio >= 1.5 or "high_volume_ratio" in tokens:
        favorable_evidence.append("volume_participation")
    if "strong_vs_btc_eth" in relative_strength_state and side == "long":
        favorable_evidence.append("relative_strength_long")
    if "weak" in relative_strength_state and side == "short":
        favorable_evidence.append("relative_strength_short")
    if "supports" in btc_alignment.lower() or "btc_supportive" in tokens:
        favorable_evidence.append("btc_eth_context_support")
    if spread_bps and spread_bps <= 5.0:
        favorable_evidence.append("spread_clean")
    if tp2_pct >= min_tp2_pct:
        favorable_evidence.append("tp2_carry_ok")

    reversal_conflict_override = bool(
        reversal_side == side
        and side_conflicts_with_trend(side, trend)
        and (
            (side == "long" and (rsi14 <= 32.0 or oversold_state == "oversold"))
            or (side == "short" and (rsi14 >= 68.0 or oversold_state == "overbought"))
        )
        and (live_volume_ratio >= 1.0 or volume_ratio >= 1.5)
        and (not spread_bps or spread_bps <= (max_15m_spread if tf == "15m" else 20.0 if tf == "1h" else 25.0))
    )
    if reversal_conflict_override:
        favorable_evidence.append("trend_conflict_reversal_override")

    formation_is_early = formation_state == "early_formation" or "early_formation" in tokens
    oversold_short_chase = (
        tf == "15m"
        and side == "short"
        and (rsi14 <= oversold_short_rsi or oversold_state == "oversold" or "oversold" in tokens)
    )
    same_direction_market_style = entry_style in {"", "market", "breakout"}
    move_abs = max(abs(current_bar_open_move_pct), abs(current_bar_move_pct))
    distance_abs = abs(distance_ema25_pct)
    reason_text = signal_reason_text(signal)
    extended_pullback_retest_depth = reason_marker_float_from_text(reason_text, "extended_pullback_retest")
    watch_cfg = config.get("watch_candidate_trigger") if isinstance(config.get("watch_candidate_trigger"), dict) else {}
    move_from_watch_pct = reason_marker_float_from_text(reason_text, "move_from_watch")
    watch_market_min = safe_float(watch_cfg.get("market_entry_min_move_from_watch_pct"), safe_float(watch_cfg.get("min_move_from_watch_pct"), 1.2))
    watch_market_max = timeframe_value(
        watch_cfg.get("market_entry_max_move_from_watch_pct_by_timeframe"),
        tf,
        safe_float(watch_cfg.get("market_entry_max_move_from_watch_pct"), 4.5 if tf == "15m" else 5.25 if tf == "1h" else 6.0),
    )
    watch_market_volume_min = safe_float(watch_cfg.get("min_live_volume_ratio"), 1.2)
    watch_live_scan_early_market = bool(
        signal.get("watch_trigger_source") == "watch_live_scan"
        and "early_move_market_entry_window" in tokens
        and "opening_impulse_match" in tokens
        and formation_state == "early_formation"
        and formation_side == side
        and watch_market_min <= move_from_watch_pct <= watch_market_max
        and live_volume_ratio >= watch_market_volume_min
    )
    early_momentum_profile_ok = bool(
        formation_is_early
        and entry_style in {"", "market", "breakout"}
        and reversal_side != side
        and (formation_side == side or impulse_direction == side or (side == "long" and impulse_direction == "up") or (side == "short" and impulse_direction == "down"))
        and 0.0 < move_abs <= watch_market_max
        and live_volume_ratio >= max(0.8, watch_market_volume_min * 0.65)
        and (not spread_bps or spread_bps <= (max_15m_spread if tf == "15m" else 20.0 if tf == "1h" else 25.0))
        and not (
            (side == "long" and rsi14 >= timeframe_value(watch_cfg.get("market_long_max_rsi_by_timeframe"), tf, 78.0))
            or (side == "short" and rsi14 <= timeframe_value(watch_cfg.get("market_short_min_rsi_by_timeframe"), tf, 22.0))
        )
    )
    if early_momentum_profile_ok:
        favorable_evidence.append("early_momentum_profile_ok")
    strong_4h_momentum_ok = bool(
        tf == "4h"
        and strong_4h_momentum_profile_ok(
            side=side,
            formation_is_early=formation_is_early,
            early_momentum_profile_ok=early_momentum_profile_ok,
            favorable_evidence=favorable_evidence,
            risk_pct=risk_pct,
            tp2_r=safe_float(metrics.get("tp2_r")),
            tp1_pct=tp1_pct,
            tp2_pct=tp2_pct,
            spread_bps=spread_bps,
            config=config,
        )
    )
    if strong_4h_momentum_ok:
        favorable_evidence.append("strong_4h_momentum_wide_profile_ok")
    has_deep_extended_retest = extended_pullback_retest_depth >= min_1h_late_pullback_retest_depth
    extended_market_move = bool(
        tf == "4h"
        and same_direction_market_style
        and reversal_side != side
        and (
            (move_abs >= max_4h_market_move)
            or (distance_abs >= max_4h_market_distance)
        )
        and (
            (side == "long" and rsi14 >= overbought_4h_market_long_rsi)
            or (side == "short" and rsi14 <= oversold_4h_market_short_rsi)
        )
    )
    if tf == "15m" and spread_bps and spread_bps > max_15m_spread:
        blockers.append(f"15m_spread_bps_gt_{max_15m_spread}")
    if tf == "15m" and side == "short" and ("early_open_impulse_down" in tokens or current_bar_state == "early_open_impulse_down") and "market_bias_short" in tokens:
        blockers.append("15m_early_open_impulse_down_market_bias_short_loss_profile")
    if oversold_short_chase and "market_bias_short" in tokens and reversal_side != "short":
        warnings.append("15m_oversold_market_bias_short_reaction_risk")
    if oversold_short_chase and entry_style in {"", "market", "breakout"}:
        warnings.append("15m_oversold_market_short_needs_retest_entry")
    if formation_is_early and entry_style in {"", "market", "breakout"} and reversal_side != side and not watch_live_scan_early_market and not early_momentum_profile_ok:
        blockers.append("early_formation_market_chase_without_retest_or_reversal")
    if tf == "4h" and risk_pct > wide_4h_risk and "high_rank_score" in tokens and formation_is_early:
        blockers.append(f"4h_high_rank_early_formation_risk_gt_{wide_4h_risk}")
    if extended_market_move:
        blockers.append("4h_extended_market_chase_requires_pullback_or_reversal")
    if (
        tf == "1h"
        and entry_style == "pullback"
        and formation_state == "late_extension"
        and reversal_side != side
        and (move_abs >= max_1h_late_pullback_move or distance_abs >= max_1h_late_pullback_distance)
        and not has_deep_extended_retest
    ):
        blockers.append("1h_late_extension_pullback_requires_deep_retest_or_reversal")
    extended_pullback_quality = extended_pullback_quality_check(
        market=market,
        config=config,
        side=side,
        entry_style=entry_style,
        reason_text=reason_text,
        move_from_watch_pct=move_from_watch_pct,
        retest_depth_pct=extended_pullback_retest_depth,
    )
    if not extended_pullback_quality.get("ok", True):
        blockers.append(str(extended_pullback_quality.get("reason") or "extended_pullback_quality_failed"))
    if (
        tf == "4h"
        and entry_style == "pullback"
        and formation_is_early
        and ("early_open_impulse" in tokens or "early_open_impulse_up" in tokens or "early_open_impulse_down" in tokens)
        and live_volume_ratio < min_4h_early_impulse_pullback_volume
        and reversal_side != side
    ):
        blockers.append(f"4h_early_impulse_pullback_live_volume_lt_{min_4h_early_impulse_pullback_volume}")
    eps = 1e-9
    if safe_float(metrics.get("tp1_r")) + eps < min_tp1_r:
        blockers.append(f"tp1_r_lt_policy_floor_{min_tp1_r}")
    if safe_float(metrics.get("tp2_r")) + eps < min_tp2_r:
        blockers.append(f"tp2_r_lt_policy_floor_{min_tp2_r}")
    reversal_wide_risk_cap = timeframe_value(
        cfg.get("reversal_wide_risk_pct_by_timeframe"),
        tf,
        2.8 if tf == "15m" else 5.25 if tf == "1h" else 6.5,
    )
    reversal_wide_risk_profile_ok = bool(
        reversal_conflict_override
        and risk_pct <= reversal_wide_risk_cap
        and safe_float(metrics.get("tp2_r")) + eps >= min_tp2_r
        and tp2_pct >= max(min_tp2_pct, risk_pct * min_tp2_r * 0.95)
        and (not spread_bps or spread_bps <= (max_15m_spread if tf == "15m" else 20.0 if tf == "1h" else 25.0))
        and len(favorable_evidence) >= 4
    )
    if reversal_wide_risk_profile_ok:
        favorable_evidence.append("reversal_wide_risk_profile_ok")
    if risk_pct > max_risk_pct and not reversal_wide_risk_profile_ok and not strong_4h_momentum_ok:
        blockers.append(f"risk_pct_gt_policy_ceiling_{max_risk_pct}")
    if conflict_block and side_conflicts_with_trend(side, trend) and confidence < conflict_override and not reversal_conflict_override:
        blockers.append(f"trend_conflict_no_override_{trend}")
    if "high_rank_score" in tokens and len([x for x in favorable_evidence if x != "tp2_carry_ok"]) < 2:
        blockers.append("high_rank_score_without_independent_quality_evidence")

    if side_conflicts_with_trend(side, trend):
        warnings.append(f"trend_conflict_{trend}")
    if risk_pct > 2.2:
        warnings.append("wide_risk_profile")
    if tp2_pct and tp2_pct < min_tp2_pct:
        floor_reason = f"tp2_pct_lt_profile_floor_{min_tp2_pct}"
        warnings.append(floor_reason)
        expectancy_cfg = policy.get("expectancy_tier_contract") if isinstance(policy.get("expectancy_tier_contract"), dict) else {}
        notional = safe_float(expectancy_cfg.get("paper_notional_usdt"), safe_float(config.get("paper_notional_usdt"), 100.0))
        round_trip_fee_rate = safe_float(expectancy_cfg.get("round_trip_fee_rate"), safe_float(config.get("fee_rate"), 0.0005) * 2.0)
        mid_min_net = timeframe_value(expectancy_cfg.get("mid_min_tp2_net_usdt_by_timeframe"), tf, 1.5)
        tp2_net_est = (notional * tp2_pct / 100.0) - (notional * round_trip_fee_rate)
        profile_spread_ceiling = max_15m_spread if tf == "15m" else 20.0 if tf == "1h" else 25.0 if tf == "4h" else max_15m_spread
        mid_expectancy_with_quality = bool(
            tp2_net_est >= mid_min_net
            and len(favorable_evidence) >= 3
            and (not spread_bps or spread_bps <= profile_spread_ceiling)
            and entry_style in {"", "market", "breakout"}
        )
        if entry_style in {"", "market", "breakout"} and not mid_expectancy_with_quality:
            blockers.append(f"market_entry_{floor_reason}")
        elif mid_expectancy_with_quality:
            favorable_evidence.append("mid_expectancy_floor_override")

    proof = "pass"
    reason = "llm_profile_strength_ok"
    if not enabled:
        proof = "disabled"
        reason = "contract_disabled"
    elif blockers:
        proof = "fail"
        reason = blockers[0]

    return {
        "schema_version": "llm_profile_strength_contract_v1",
        "enabled": enabled,
        "proof": proof,
        "reason": reason,
        "blockers": blockers,
        "warnings": warnings,
        "favorable_evidence": favorable_evidence,
        "evidence_count": len(favorable_evidence),
        "metrics": {
            "risk_pct": round(risk_pct, 6),
            "confidence": round(confidence, 6),
            "tp1_r": round(safe_float(metrics.get("tp1_r")), 6),
            "tp2_r": round(safe_float(metrics.get("tp2_r")), 6),
            "tp2_pct": round(tp2_pct, 6),
            "tp1_pct": round(tp1_pct, 6),
            "spread_bps": round(spread_bps, 6),
            "rank_score": round(rank_score, 6),
            "live_volume_ratio": round(live_volume_ratio, 6),
            "volume_ratio": round(volume_ratio, 6),
            "rsi14": round(rsi14, 6),
            "current_bar_open_move_pct": round(current_bar_open_move_pct, 6),
            "current_bar_move_pct": round(current_bar_move_pct, 6),
            "distance_ema25_pct": round(distance_ema25_pct, 6),
            "max_4h_market_chase_move_pct": round(max_4h_market_move, 6),
            "max_4h_market_chase_distance_ema25_pct": round(max_4h_market_distance, 6),
            "overbought_4h_market_long_rsi": round(overbought_4h_market_long_rsi, 6),
            "oversold_4h_market_short_rsi": round(oversold_4h_market_short_rsi, 6),
            "extended_market_move": bool(extended_market_move),
            "max_1h_late_pullback_move_pct": round(max_1h_late_pullback_move, 6),
            "max_1h_late_pullback_distance_ema25_pct": round(max_1h_late_pullback_distance, 6),
            "min_1h_late_pullback_retest_depth_pct": round(min_1h_late_pullback_retest_depth, 6),
            "extended_pullback_retest_depth_pct": round(extended_pullback_retest_depth, 6),
            "min_4h_early_impulse_pullback_live_volume_ratio": round(min_4h_early_impulse_pullback_volume, 6),
            "watch_live_scan_early_market": bool(watch_live_scan_early_market),
            "early_momentum_profile_ok": bool(early_momentum_profile_ok),
            "strong_4h_momentum_wide_profile_ok": bool(strong_4h_momentum_ok),
            "move_from_watch_pct": round(move_from_watch_pct, 6),
            "watch_market_min_move_pct": round(watch_market_min, 6),
            "watch_market_max_move_pct": round(watch_market_max, 6),
            "watch_market_min_volume": round(watch_market_volume_min, 6),
            "extended_pullback_quality": extended_pullback_quality,
            "min_tp2_pct": round(min_tp2_pct, 6),
            "min_tp1_r": round(min_tp1_r, 6),
            "min_tp2_r": round(min_tp2_r, 6),
            "max_risk_pct": round(max_risk_pct, 6),
            "reversal_wide_risk_cap": round(reversal_wide_risk_cap, 6),
            "reversal_wide_risk_profile_ok": bool(reversal_wide_risk_profile_ok),
            "trend_conflict_override_confidence": round(conflict_override, 6),
            "max_15m_spread_bps": round(max_15m_spread, 6),
            "oversold_short_chase_rsi": round(oversold_short_rsi, 6),
            "oversold_short_chase": bool(oversold_short_chase),
            "reversal_conflict_override": bool(reversal_conflict_override),
        },
        "context": {
            "timeframe": tf,
            "side": side,
            "entry_style": entry_style,
            "trend": trend,
            "formation_timing_state": formation_state,
            "formation_entry_side": formation_side,
            "overbought_oversold_state": oversold_state,
            "exhaustion_reversal_direction": reversal_side,
            "opening_impulse_direction": impulse_direction,
            "current_bar_state": current_bar_state,
            "relative_strength_state": relative_strength_state,
            "btc_eth_alignment": btc_alignment,
            "watch_trigger_source": signal.get("watch_trigger_source"),
            "reason_tokens": sorted(tokens),
        },
    }


def memory_blocks_signal(signal: dict[str, Any], memory: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str | None]:
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    min_samples = int(policy.get("memory_block_min_samples", 3) or 3)
    max_stop_rate = safe_float(policy.get("memory_block_max_stop_rate"), 70.0)
    max_net_pnl = safe_float(policy.get("memory_block_max_net_pnl"), -1.0)
    target_key = f"{signal.get('symbol')}|{signal.get('timeframe')}|{signal.get('side')}"
    for row in memory.get("worst_symbol_timeframe_side") or []:
        if str(row.get("key")) != target_key:
            continue
        samples = int(row.get("samples") or 0)
        stop_rate = safe_float(row.get("stop_rate"))
        net_pnl = safe_float(row.get("net_pnl"))
        if samples >= min_samples and stop_rate >= max_stop_rate and net_pnl <= max_net_pnl:
            return True, f"memory_block_{samples}s_{round(stop_rate,2)}stop_{round(net_pnl,4)}net"
    return False, None


def find_memory_row(rows: Any, key: str) -> dict[str, Any] | None:
    if not isinstance(rows, list):
        return None
    for row in rows:
        if isinstance(row, dict) and str(row.get("key")) == key:
            return row
    return None


def build_expectancy_tier_contract(
    signal: dict[str, Any],
    market: dict[str, Any],
    metrics: dict[str, float],
    memory: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    cfg = policy.get("expectancy_tier_contract") if isinstance(policy.get("expectancy_tier_contract"), dict) else {}
    enabled = bool(cfg.get("enabled", True))
    schema = str(cfg.get("schema_version") or "llm_expectancy_tier_contract_v1")
    tf = str(signal.get("timeframe") or "")
    side = str(signal.get("side") or "").lower()
    symbol = str(signal.get("symbol") or "").upper()
    key = f"{symbol}|{tf}|{side}"
    notional = safe_float(cfg.get("paper_notional_usdt"), safe_float(config.get("paper_notional_usdt"), 100.0))
    round_trip_fee_rate = safe_float(cfg.get("round_trip_fee_rate"), safe_float(config.get("fee_rate"), 0.0005) * 2.0)
    tp2_pct = safe_float(metrics.get("tp2_pct"))
    tp1_pct = safe_float(metrics.get("tp1_pct"))
    risk_pct = safe_float(metrics.get("risk_pct"))
    tp2_r = safe_float(metrics.get("tp2_r"))
    confidence = safe_float(signal.get("confidence"))
    spread_bps = safe_float(market.get("spread_bps"))
    rank_score = safe_float(market.get("rank_score"))
    tp2_net = (notional * tp2_pct / 100.0) - (notional * round_trip_fee_rate)
    tp1_net = (notional * tp1_pct / 100.0) - (notional * round_trip_fee_rate)
    risk_usdt = notional * risk_pct / 100.0
    core_min = timeframe_value(cfg.get("core_min_tp2_net_usdt_by_timeframe"), tf, 5.0)
    mid_min = timeframe_value(cfg.get("mid_min_tp2_net_usdt_by_timeframe"), tf, 1.5)
    tier = "noise"
    if tp2_net >= core_min:
        tier = "core"
    elif tp2_net >= mid_min:
        tier = "mid"

    best = find_memory_row(memory.get("best_symbol_timeframe_side"), key)
    positive_memory = False
    if best:
        min_samples = int(cfg.get("noise_positive_memory_min_samples", 3) or 3)
        min_win = safe_float(cfg.get("noise_positive_memory_min_win_rate"), 65.0)
        min_net = safe_float(cfg.get("noise_positive_memory_min_net_pnl"), 2.0)
        positive_memory = (
            int(best.get("samples") or 0) >= min_samples
            and safe_float(best.get("win_rate")) >= min_win
            and safe_float(best.get("net_pnl")) >= min_net
        )

    favorable_evidence = 0
    contract = signal.get("llm_profile_strength_contract")
    if isinstance(contract, dict):
        favorable_evidence = int(contract.get("evidence_count") or len(contract.get("favorable_evidence") or []))
    exceptional_quality = (
        confidence >= 0.78
        and tp2_r >= 3.0
        and favorable_evidence >= 4
        and (not spread_bps or spread_bps <= 5.0)
        and rank_score >= 1.0
    )

    allow = True
    reason = "expectancy_tier_ok"
    if not enabled:
        allow = True
        reason = "contract_disabled"
    elif tier == "noise" and bool(cfg.get("noise_requires_positive_memory", True)) and not positive_memory and not exceptional_quality:
        allow = False
        reason = "noise_tier_without_positive_edge_memory"

    return {
        "schema_version": schema,
        "enabled": enabled,
        "allow": allow,
        "tier": tier,
        "reason": reason,
        "symbol_timeframe_side_key": key,
        "positive_memory": positive_memory,
        "exceptional_quality_override": exceptional_quality,
        "memory_row": best if positive_memory else None,
        "thresholds": {
            "core_min_tp2_net_usdt": round(core_min, 6),
            "mid_min_tp2_net_usdt": round(mid_min, 6),
            "noise_requires_positive_memory": bool(cfg.get("noise_requires_positive_memory", True)),
        },
        "metrics": {
            "notional_usdt": round(notional, 6),
            "round_trip_fee_rate": round(round_trip_fee_rate, 8),
            "tp1_net_usdt_est": round(tp1_net, 6),
            "tp2_net_usdt_est": round(tp2_net, 6),
            "risk_usdt_est": round(risk_usdt, 6),
            "tp1_pct": round(tp1_pct, 6),
            "tp2_pct": round(tp2_pct, 6),
            "risk_pct": round(risk_pct, 6),
            "tp2_r": round(tp2_r, 6),
            "confidence": round(confidence, 6),
            "favorable_evidence_count": favorable_evidence,
        },
    }


def _reason_tokens(signal: dict[str, Any]) -> list[str]:
    tokens: list[str] = []
    for key in ("reason", "policy_reasons", "quality_reasons", "invalidation"):
        value = signal.get(key)
        if isinstance(value, list):
            tokens.extend(str(x) for x in value)
        elif value:
            tokens.append(str(value))
    return tokens


def _extract_reason_number(tokens: list[str], prefix: str) -> float:
    for token in tokens:
        text = str(token)
        if text.startswith(prefix):
            match = re.search(r"[-+]?\d+(?:\.\d+)?", text[len(prefix):])
            if match:
                return safe_float(match.group(0))
    return 0.0


def build_repeat_entry_edge_reset_contract(
    signal: dict[str, Any],
    market: dict[str, Any],
    expectancy_tier: dict[str, Any],
    memory: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    cfg = policy.get("repeat_entry_edge_reset_contract") if isinstance(policy.get("repeat_entry_edge_reset_contract"), dict) else {}
    enabled = bool(cfg.get("enabled", True))
    schema = str(cfg.get("schema_version") or "llm_repeat_entry_edge_reset_contract_v1")
    symbol = str(signal.get("symbol") or "").upper()
    tf = str(signal.get("timeframe") or "")
    side = str(signal.get("side") or "").lower()
    tier = str(expectancy_tier.get("tier") or signal.get("expectancy_tier") or "").lower()
    apply_tiers = {str(x).lower() for x in (cfg.get("apply_to_tiers") or ["mid", "noise"])}
    base = {
        "schema_version": schema,
        "enabled": enabled,
        "allow": True,
        "reason": "not_applicable",
        "symbol_timeframe_side_key": f"{symbol}|{tf}|{side}",
        "tier": tier,
    }
    if not enabled:
        return {**base, "reason": "contract_disabled"}
    if not symbol or not tf or side not in {"long", "short"}:
        return {**base, "reason": "missing_symbol_timeframe_side"}
    if tier not in apply_tiers:
        return {**base, "reason": "tier_not_targeted"}

    lookback_hours = timeframe_value(cfg.get("lookback_hours_by_timeframe"), tf, 8.0)
    lookback_ms = int(max(0.0, lookback_hours) * 3600 * 1000)
    now_ms = int(time.time() * 1000)
    outcomes = {str(x).lower() for x in (cfg.get("recent_outcomes") or ["profit_lock", "stop", "tp2"])}
    recent: dict[str, Any] | None = None
    for closed in read_jsonl(PAPER_CLOSED, limit=3000):
        if str(closed.get("symbol") or "").upper() != symbol:
            continue
        if str(closed.get("timeframe") or "") != tf:
            continue
        if str(closed.get("side") or "").lower() != side:
            continue
        closed_ms = parse_epoch_ms(closed.get("closed_at") or closed.get("updated_at"))
        if closed_ms is None or (lookback_ms and now_ms - closed_ms > lookback_ms):
            continue
        outcome = str(closed.get("outcome") or "").lower()
        if outcomes and outcome not in outcomes:
            continue
        if recent is None or str(closed.get("closed_at") or closed.get("updated_at") or "") > str(recent.get("closed_at") or recent.get("updated_at") or ""):
            recent = closed
    if not recent:
        return {**base, "reason": "no_recent_same_symbol_timeframe_side_close", "lookback_hours": lookback_hours}

    tokens = _reason_tokens(signal)
    lower_tokens = [t.lower() for t in tokens]
    strong_tokens = [str(x).lower() for x in (cfg.get("strong_tokens") or [])]
    matched_strong = [tok for tok in strong_tokens if any(tok in t for t in lower_tokens)]
    volume_ratio = max(safe_float(market.get("current_bar_volume_ratio")), safe_float(market.get("volume_ratio")))
    min_volume = timeframe_value(cfg.get("min_volume_ratio_by_timeframe"), tf, 2.0)
    move_from_watch = _extract_reason_number(tokens, "move_from_watch:")
    max_fresh_move = timeframe_value(cfg.get("max_fresh_move_from_watch_pct_by_timeframe"), tf, 2.2)
    positive_memory = bool(expectancy_tier.get("positive_memory"))
    reset_checks = {
        "volume_reset": volume_ratio >= min_volume,
        "strong_token_reset": bool(matched_strong),
        "fresh_move_reset": bool(move_from_watch and move_from_watch <= max_fresh_move),
        "positive_memory_reset": positive_memory,
    }
    reset_score = sum(1 for ok in reset_checks.values() if ok)
    min_score = int(cfg.get("min_reset_score", 2) or 2)
    allow = reset_score >= min_score
    return {
        **base,
        "allow": allow,
        "reason": "repeat_entry_edge_reset_ok" if allow else "repeat_entry_requires_new_edge",
        "lookback_hours": lookback_hours,
        "recent_close": {
            "symbol": recent.get("symbol"),
            "timeframe": recent.get("timeframe"),
            "side": recent.get("side"),
            "outcome": recent.get("outcome"),
            "closed_at": recent.get("closed_at") or recent.get("updated_at"),
            "net_pnl": safe_float(recent.get("net_pnl"), safe_float(recent.get("net_pnl_usdt"), 0.0)),
        },
        "metrics": {
            "reset_score": reset_score,
            "min_reset_score": min_score,
            "volume_ratio": round(volume_ratio, 6),
            "min_volume_ratio": round(min_volume, 6),
            "move_from_watch_pct": round(move_from_watch, 6),
            "max_fresh_move_from_watch_pct": round(max_fresh_move, 6),
            "matched_strong_tokens": matched_strong,
            "checks": reset_checks,
        },
    }


def evaluate_operational_research_policy(signal: dict[str, Any], memory: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    policy = config.get("operational_research_policy") if isinstance(config.get("operational_research_policy"), dict) else {}
    base = {
        "enabled": bool(policy.get("enabled", False)),
        "version": policy.get("version") or "llm_lab_operational_research_policy_v1",
        "runtime_apply": False,
        "matched": False,
        "policy_state": "disabled",
        "effect": "none",
        "reason": "operational_research_policy_disabled",
    }
    if not policy.get("enabled", False):
        return base

    tf = str(signal.get("timeframe") or "")
    allowed_tfs = {str(x) for x in (policy.get("apply_to_timeframes") or [])}
    if allowed_tfs and tf not in allowed_tfs:
        return {
            **base,
            "runtime_apply": True,
            "policy_state": "skipped",
            "reason": "timeframe_not_targeted",
        }

    key = f"{signal.get('symbol')}|{signal.get('timeframe')}|{signal.get('side')}"
    worst = find_memory_row(memory.get("worst_symbol_timeframe_side"), key)
    best = find_memory_row(memory.get("best_symbol_timeframe_side"), key)

    neg = policy.get("negative") if isinstance(policy.get("negative"), dict) else {}
    neg_samples = int(neg.get("min_samples", 3) or 3)
    neg_stop = safe_float(neg.get("min_stop_rate"), 70.0)
    neg_net = safe_float(neg.get("max_net_pnl"), -1.0)
    if worst:
        samples = int(worst.get("samples") or 0)
        stop_rate = safe_float(worst.get("stop_rate"))
        net_pnl = safe_float(worst.get("net_pnl"))
        if samples >= neg_samples and stop_rate >= neg_stop and net_pnl <= neg_net:
            return {
                **base,
                "runtime_apply": True,
                "matched": True,
                "policy_state": "negative",
                "effect": str(neg.get("effect") or "block_candidate"),
                "reason": "negative_symbol_timeframe_side_memory",
                "memory_key": key,
                "memory_row": worst,
                "reasons": [
                    f"memory_key:{key}",
                    f"samples_gte:{neg_samples}",
                    f"stop_rate_gte:{round(neg_stop, 2)}",
                    f"net_pnl_lte:{round(neg_net, 4)}",
                ],
            }

    pos = policy.get("positive") if isinstance(policy.get("positive"), dict) else {}
    pos_samples = int(pos.get("min_samples", 3) or 3)
    pos_win = safe_float(pos.get("min_win_rate"), 58.0)
    pos_net = safe_float(pos.get("min_net_pnl"), 1.0)
    if best:
        samples = int(best.get("samples") or 0)
        win_rate = safe_float(best.get("win_rate"))
        net_pnl = safe_float(best.get("net_pnl"))
        if samples >= pos_samples and win_rate >= pos_win and net_pnl >= pos_net:
            return {
                **base,
                "runtime_apply": True,
                "matched": True,
                "policy_state": "positive",
                "effect": str(pos.get("effect") or "allow_candidate"),
                "reason": "positive_symbol_timeframe_side_memory",
                "memory_key": key,
                "memory_row": best,
                "reasons": [
                    f"memory_key:{key}",
                    f"samples_gte:{pos_samples}",
                    f"win_rate_gte:{round(pos_win, 2)}",
                    f"net_pnl_gte:{round(pos_net, 4)}",
                ],
            }

    mixed = policy.get("mixed") if isinstance(policy.get("mixed"), dict) else {}
    mixed_samples = int(mixed.get("min_samples", 2) or 2)
    candidate = best or worst
    if candidate and int(candidate.get("samples") or 0) >= mixed_samples:
        return {
            **base,
            "runtime_apply": True,
            "matched": True,
            "policy_state": "mixed",
            "effect": str(mixed.get("effect") or "observe_candidate"),
            "reason": "mixed_symbol_timeframe_side_memory",
            "memory_key": key,
            "memory_row": candidate,
            "reasons": [
                f"memory_key:{key}",
                f"samples_gte:{mixed_samples}",
                "memory_present_without_clear_negative_or_positive_edge",
            ],
        }

    return {
        **base,
        "runtime_apply": True,
        "policy_state": "no_match",
        "reason": "no_symbol_timeframe_side_memory_match",
    }


def build_signal_risk_profile(signal: dict[str, Any], market: dict[str, Any], memory: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    tf = str(signal.get("timeframe") or "")
    side = str(signal.get("side") or "").lower()
    confidence = max(0.0, min(1.0, safe_float(signal.get("confidence"))))
    entry = safe_float(signal.get("entry"))
    stop = safe_float(signal.get("stop"))
    tp1 = safe_float(signal.get("tp1"))
    tp2 = safe_float(signal.get("tp2"))
    spread_bps = safe_float(market.get("spread_bps"))
    rank_score = safe_float(market.get("rank_score"))
    trend = str(market.get("trend") or "mixed").lower()
    metrics = calc_rr_metrics(side, entry, stop, tp1, tp2)
    reasons: list[str] = []
    allow = True
    operational_policy = evaluate_operational_research_policy(signal, memory, config)

    min_conf = timeframe_value(policy.get("min_confidence_by_timeframe"), tf, 0.60)
    max_spread = timeframe_value(policy.get("max_spread_bps_by_timeframe"), tf, 15.0)
    max_risk_pct = timeframe_value(policy.get("max_risk_pct_by_timeframe"), tf, 1.50)
    min_tp1_r = timeframe_value(policy.get("min_tp1_r_by_timeframe"), tf, 1.0)
    min_tp2_r = timeframe_value(policy.get("min_tp2_r_by_timeframe"), tf, 2.0)
    max_tp1_pct = timeframe_value(policy.get("max_tp1_pct_by_timeframe"), tf, 999.0)
    max_tp2_pct = timeframe_value(policy.get("max_tp2_pct_by_timeframe"), tf, 999.0)
    min_rank = timeframe_value(policy.get("min_rank_score_by_timeframe"), tf, 0.70)
    conflict_block = bool((policy.get("trend_conflict_blocks_by_timeframe") or {}).get(tf, False))
    conflict_override = safe_float(policy.get("trend_conflict_override_confidence"), 0.74)
    reversal_side = str(market.get("exhaustion_reversal_direction") or market.get("reversal_candidate_side") or "").lower()
    rsi14 = safe_float(market.get("rsi14"), 50.0)
    oversold_state = str(market.get("overbought_oversold_state") or "")
    live_volume_ratio = safe_float(market.get("current_bar_volume_ratio"))
    volume_ratio = safe_float(market.get("volume_ratio"))
    reversal_conflict_override = bool(
        reversal_side == side
        and side_conflicts_with_trend(side, trend)
        and (
            (side == "long" and (rsi14 <= 32.0 or oversold_state == "oversold"))
            or (side == "short" and (rsi14 >= 68.0 or oversold_state == "overbought"))
        )
        and (live_volume_ratio >= 1.0 or volume_ratio >= 1.5)
        and (not spread_bps or spread_bps <= max_spread)
    )
    profile_cfg = policy.get("llm_profile_strength_contract") if isinstance(policy.get("llm_profile_strength_contract"), dict) else {}
    reversal_wide_risk_cap = timeframe_value(
        profile_cfg.get("reversal_wide_risk_pct_by_timeframe"),
        tf,
        2.8 if tf == "15m" else 5.25 if tf == "1h" else 6.5,
    )
    tp1_pct = abs((tp1 - entry) / entry) * 100.0 if entry else 0.0
    tp2_pct = abs((tp2 - entry) / entry) * 100.0 if entry else 0.0
    reversal_wide_risk_profile_ok = bool(
        reversal_conflict_override
        and metrics["risk_pct"] <= reversal_wide_risk_cap
        and (not spread_bps or spread_bps <= max_spread)
        and (live_volume_ratio >= 1.0 or volume_ratio >= 1.5)
        and tp2_pct <= max_tp2_pct
    )
    profile_strength = build_llm_profile_strength_contract(signal, market, metrics | {"tp1_pct": tp1_pct, "tp2_pct": tp2_pct}, config)
    strength_evidence = set(str(x) for x in (profile_strength.get("favorable_evidence") or []))
    strong_4h_momentum_ok = bool(
        tf == "4h"
        and profile_strength.get("proof") == "pass"
        and "strong_4h_momentum_wide_profile_ok" in strength_evidence
    )

    if confidence < min_conf:
        allow = False
        reasons.append(f"confidence_lt_{min_conf}")
    if spread_bps and spread_bps > max_spread:
        allow = False
        reasons.append(f"spread_bps_gt_{max_spread}")
    if metrics["risk_pct"] > max_risk_pct and not reversal_wide_risk_profile_ok and not strong_4h_momentum_ok:
        allow = False
        reasons.append(f"risk_pct_gt_{max_risk_pct}")
    eps = 1e-9
    if metrics["tp1_r"] + eps < min_tp1_r:
        allow = False
        reasons.append(f"tp1_r_lt_{min_tp1_r}")
    if metrics["tp2_r"] + eps < min_tp2_r:
        allow = False
        reasons.append(f"tp2_r_lt_{min_tp2_r}")
    if tp1_pct > max_tp1_pct and not strong_4h_momentum_ok:
        allow = False
        reasons.append(f"tp1_pct_gt_{max_tp1_pct}")
    if tp2_pct > max_tp2_pct and not strong_4h_momentum_ok:
        allow = False
        reasons.append(f"tp2_pct_gt_{max_tp2_pct}")
    if rank_score < min_rank:
        allow = False
        reasons.append(f"rank_score_lt_{min_rank}")
    if conflict_block and side_conflicts_with_trend(side, trend) and confidence < conflict_override and not reversal_conflict_override:
        allow = False
        reasons.append(f"trend_conflict_no_override_{trend}")
    elif reversal_conflict_override:
        reasons.append("trend_conflict_reversal_override")
        if reversal_wide_risk_profile_ok:
            reasons.append("reversal_wide_risk_profile_ok")

    blocked_by_memory, memory_reason = memory_blocks_signal(signal, memory, config)
    if blocked_by_memory and memory_reason:
        allow = False
        reasons.append(memory_reason)
    if operational_policy.get("runtime_apply") and operational_policy.get("effect") == "block_candidate":
        allow = False
        reasons.append(f"operational_research_policy_block:{operational_policy.get('reason')}")
        reasons.extend(str(x) for x in (operational_policy.get("reasons") or []))

    if profile_strength.get("enabled", True) and profile_strength.get("proof") == "fail":
        allow = False
        reasons.append(f"llm_profile_strength_fail:{profile_strength.get('reason')}")
        reasons.extend(str(x) for x in (profile_strength.get("blockers") or []))

    expectancy_tier = build_expectancy_tier_contract(
        {**signal, "llm_profile_strength_contract": profile_strength},
        market,
        metrics | {"tp1_pct": tp1_pct, "tp2_pct": tp2_pct},
        memory,
        config,
    )
    if expectancy_tier.get("enabled", True) and not expectancy_tier.get("allow", True):
        allow = False
        reasons.append(f"expectancy_tier_block:{expectancy_tier.get('reason')}")

    repeat_entry_reset = build_repeat_entry_edge_reset_contract(
        {**signal, "expectancy_tier": expectancy_tier.get("tier")},
        market,
        expectancy_tier,
        memory,
        config,
    )
    if repeat_entry_reset.get("enabled", True) and not repeat_entry_reset.get("allow", True):
        allow = False
        reasons.append(f"repeat_entry_edge_reset_block:{repeat_entry_reset.get('reason')}")

    band = "medium"
    if expectancy_tier.get("tier") == "core":
        band = "high"
    elif expectancy_tier.get("tier") == "noise":
        band = "low"
    elif confidence >= 0.78 and rank_score >= (min_rank + 0.20) and not side_conflicts_with_trend(side, trend):
        band = "high"
    elif confidence < (min_conf + 0.08) or spread_bps > (max_spread * 0.75):
        band = "low"
    notional_band = (policy.get("notional_multiplier_by_band") or {})
    multiplier = safe_float(notional_band.get(band), 1.0)
    partial_tp1_pct = timeframe_value(policy.get("partial_tp1_pct_by_timeframe"), tf, 0.5)

    return {
        "enabled": bool(policy.get("enabled", True)),
        "allow": allow,
        "operational_research_policy": operational_policy,
        "llm_profile_strength_contract": profile_strength,
        "expectancy_tier_contract": expectancy_tier,
        "repeat_entry_edge_reset_contract": repeat_entry_reset,
        "expectancy_tier": expectancy_tier.get("tier"),
        "band": band,
        "notional_multiplier": multiplier,
        "partial_tp1_pct": partial_tp1_pct,
        "metrics": {
            "risk_pct": round(metrics["risk_pct"], 6),
            "tp1_r": round(metrics["tp1_r"], 6),
            "tp2_r": round(metrics["tp2_r"], 6),
            "tp1_pct": round(tp1_pct, 6),
            "tp2_pct": round(tp2_pct, 6),
            "spread_bps": round(spread_bps, 6),
            "rank_score": round(rank_score, 6),
            "trend": trend,
        },
        "reasons": reasons or ["risk_policy_ok"],
    }


def tf_seconds(tf: str) -> int:
    return {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400}.get(tf, 900)


def opening_impulse_direction(row: dict[str, Any], config: dict[str, Any]) -> tuple[str | None, list[str]]:
    cfg = config.get("opening_impulse_capture") if isinstance(config.get("opening_impulse_capture"), dict) else {}
    if cfg.get("enabled", True) is False:
        return None, ["opening_impulse_disabled"]
    tf = str(row.get("timeframe") or "")
    phase = str(row.get("current_bar_phase") or "")
    open_move = safe_float(row.get("current_bar_open_move_pct"))
    vol_ratio = safe_float(row.get("current_bar_volume_ratio"))
    spread_bps = safe_float(row.get("spread_bps"))
    quote_age = safe_float(row.get("quote_age_seconds"))
    ema7 = safe_float(row.get("ema7"))
    ema25 = safe_float(row.get("ema25"))
    last = safe_float(row.get("last"))
    if phase != "early_open":
        return None, [f"phase_not_early_open:{phase or 'unknown'}"]

    move_cfg = cfg.get("min_open_move_pct_by_timeframe") if isinstance(cfg.get("min_open_move_pct_by_timeframe"), dict) else {}
    vol_cfg = cfg.get("min_live_volume_ratio_by_timeframe") if isinstance(cfg.get("min_live_volume_ratio_by_timeframe"), dict) else {}
    spread_cfg = cfg.get("max_spread_bps_by_timeframe") if isinstance(cfg.get("max_spread_bps_by_timeframe"), dict) else {}
    quote_cfg = cfg.get("max_quote_age_seconds_by_timeframe") if isinstance(cfg.get("max_quote_age_seconds_by_timeframe"), dict) else {}
    min_move = safe_float(move_cfg.get(tf), 0.35 if tf == "15m" else 0.55 if tf == "1h" else 0.8 if tf == "4h" else 0.25)
    min_vol = safe_float(vol_cfg.get(tf), 0.35 if tf == "15m" else 0.30 if tf == "1h" else 0.25 if tf == "4h" else 0.25)
    max_spread = safe_float(spread_cfg.get(tf), 16.0 if tf == "15m" else 20.0 if tf == "1h" else 25.0 if tf == "4h" else 12.0)
    max_quote_age = safe_float(quote_cfg.get(tf), 10.0)
    reasons = [
        f"phase:{phase}",
        f"open_move:{round(open_move, 4)}",
        f"live_volume_ratio:{round(vol_ratio, 3)}",
    ]
    if abs(open_move) < min_move:
        return None, reasons + [f"open_move_below:{round(abs(open_move), 4)}<min:{min_move}"]
    if vol_ratio < min_vol:
        return None, reasons + [f"live_volume_below:{round(vol_ratio, 3)}<min:{min_vol}"]
    if spread_bps and spread_bps > max_spread:
        return None, reasons + [f"spread_too_wide:{round(spread_bps, 3)}>{max_spread}"]
    if quote_age and quote_age > max_quote_age:
        return None, reasons + [f"quote_stale:{round(quote_age, 3)}>{max_quote_age}"]
    if open_move > 0 and last > ema7 and ema7 > ema25:
        return "long", reasons + ["ema_stack_supports_long"]
    if open_move < 0 and last < ema7 and ema7 < ema25:
        return "short", reasons + ["ema_stack_supports_short"]
    return None, reasons + ["ema_stack_not_aligned"]


def exhaustion_reversal_direction(row: dict[str, Any], config: dict[str, Any]) -> tuple[str | None, list[str]]:
    cfg = config.get("exhaustion_reversal_capture") if isinstance(config.get("exhaustion_reversal_capture"), dict) else {}
    if cfg.get("enabled", True) is False:
        return None, ["exhaustion_reversal_disabled"]
    tf = str(row.get("timeframe") or "")
    phase = str(row.get("current_bar_phase") or "")
    rsi14 = safe_float(row.get("rsi14"), 50.0)
    open_move = safe_float(row.get("current_bar_open_move_pct"))
    vol_ratio = safe_float(row.get("current_bar_volume_ratio"))
    spread_bps = safe_float(row.get("spread_bps"))
    quote_age = safe_float(row.get("quote_age_seconds"))
    close_pos = safe_float(row.get("live_close_position"), 0.5)
    upper_wick = safe_float(row.get("live_upper_wick_pct"))
    lower_wick = safe_float(row.get("live_lower_wick_pct"))
    pullback_from_high = safe_float(row.get("live_reversal_from_high_pct"))
    bounce_from_low = safe_float(row.get("live_reversal_from_low_pct"))

    move_cfg = cfg.get("min_abs_open_move_pct_by_timeframe") if isinstance(cfg.get("min_abs_open_move_pct_by_timeframe"), dict) else {}
    vol_cfg = cfg.get("min_live_volume_ratio_by_timeframe") if isinstance(cfg.get("min_live_volume_ratio_by_timeframe"), dict) else {}
    overbought_cfg = cfg.get("overbought_rsi_by_timeframe") if isinstance(cfg.get("overbought_rsi_by_timeframe"), dict) else {}
    oversold_cfg = cfg.get("oversold_rsi_by_timeframe") if isinstance(cfg.get("oversold_rsi_by_timeframe"), dict) else {}
    reversal_cfg = cfg.get("min_reversal_from_extreme_pct_by_timeframe") if isinstance(cfg.get("min_reversal_from_extreme_pct_by_timeframe"), dict) else {}
    spread_cfg = cfg.get("max_spread_bps_by_timeframe") if isinstance(cfg.get("max_spread_bps_by_timeframe"), dict) else {}
    quote_cfg = cfg.get("max_quote_age_seconds_by_timeframe") if isinstance(cfg.get("max_quote_age_seconds_by_timeframe"), dict) else {}
    min_move = safe_float(move_cfg.get(tf), 0.45 if tf == "15m" else 0.65 if tf == "1h" else 0.9 if tf == "4h" else 0.35)
    min_vol = safe_float(vol_cfg.get(tf), 0.5 if tf == "15m" else 0.4 if tf == "1h" else 0.3 if tf == "4h" else 0.35)
    overbought_rsi = safe_float(overbought_cfg.get(tf), 78.0 if tf == "15m" else 76.0 if tf == "1h" else 74.0 if tf == "4h" else 78.0)
    oversold_rsi = safe_float(oversold_cfg.get(tf), 24.0 if tf == "15m" else 26.0 if tf == "1h" else 28.0 if tf == "4h" else 24.0)
    min_reversal = safe_float(reversal_cfg.get(tf), 0.45 if tf == "15m" else 0.60 if tf == "1h" else 0.8 if tf == "4h" else 0.35)
    max_spread = safe_float(spread_cfg.get(tf), 16.0 if tf == "15m" else 20.0 if tf == "1h" else 25.0 if tf == "4h" else 12.0)
    max_quote_age = safe_float(quote_cfg.get(tf), 10.0)
    reasons = [
        f"phase:{phase or 'unknown'}",
        f"rsi14:{round(rsi14, 2)}",
        f"open_move:{round(open_move, 4)}",
        f"live_volume_ratio:{round(vol_ratio, 3)}",
        f"close_pos:{round(close_pos, 3)}",
        f"upper_wick:{round(upper_wick, 3)}",
        f"lower_wick:{round(lower_wick, 3)}",
        f"from_high:{round(pullback_from_high, 4)}",
        f"from_low:{round(bounce_from_low, 4)}",
    ]
    if phase == "closed_bar_only":
        return None, reasons + ["no_live_bar"]
    if abs(open_move) < min_move:
        return None, reasons + [f"open_move_below:{round(abs(open_move), 4)}<min:{min_move}"]
    if vol_ratio < min_vol:
        return None, reasons + [f"live_volume_below:{round(vol_ratio, 3)}<min:{min_vol}"]
    if spread_bps and spread_bps > max_spread:
        return None, reasons + [f"spread_too_wide:{round(spread_bps, 3)}>{max_spread}"]
    if quote_age and quote_age > max_quote_age:
        return None, reasons + [f"quote_stale:{round(quote_age, 3)}>{max_quote_age}"]

    overbought_reaction = (
        rsi14 >= overbought_rsi
        and open_move > 0
        and pullback_from_high <= -min_reversal
        and (close_pos <= 0.45 or upper_wick >= 0.35)
    )
    if overbought_reaction:
        return "short", reasons + [f"overbought_reversal:rsi>={overbought_rsi}", f"pullback_from_high>={min_reversal}"]

    oversold_reaction = (
        rsi14 <= oversold_rsi
        and open_move < 0
        and bounce_from_low >= min_reversal
        and (close_pos >= 0.55 or lower_wick >= 0.35)
    )
    if oversold_reaction:
        return "long", reasons + [f"oversold_reversal:rsi<={oversold_rsi}", f"bounce_from_low>={min_reversal}"]

    return None, reasons + ["no_exhaustion_reversal"]


def formation_timing_state(row: dict[str, Any], config: dict[str, Any]) -> tuple[str, str | None, list[str]]:
    cfg = config.get("formation_capture") if isinstance(config.get("formation_capture"), dict) else {}
    if cfg.get("enabled", True) is False:
        return "disabled", None, ["formation_capture_disabled"]
    tf = str(row.get("timeframe") or "")
    phase = str(row.get("current_bar_phase") or "")
    elapsed = safe_float(row.get("current_bar_elapsed_seconds"))
    open_move = safe_float(row.get("current_bar_open_move_pct"))
    live_move = safe_float(row.get("current_bar_move_pct"))
    vol_ratio = safe_float(row.get("current_bar_volume_ratio"))
    body_pct = safe_float(row.get("live_body_pct"))
    upper_wick = safe_float(row.get("live_upper_wick_pct"))
    lower_wick = safe_float(row.get("live_lower_wick_pct"))
    close_pos = safe_float(row.get("live_close_position"), 0.5)
    rsi14 = safe_float(row.get("rsi14"), 50.0)
    last = safe_float(row.get("last"))
    ema7 = safe_float(row.get("ema7"))
    ema25 = safe_float(row.get("ema25"))

    move_cfg = cfg.get("min_open_move_pct_by_timeframe") if isinstance(cfg.get("min_open_move_pct_by_timeframe"), dict) else {}
    vol_cfg = cfg.get("min_live_volume_ratio_by_timeframe") if isinstance(cfg.get("min_live_volume_ratio_by_timeframe"), dict) else {}
    elapsed_cfg = cfg.get("max_early_elapsed_seconds_by_timeframe") if isinstance(cfg.get("max_early_elapsed_seconds_by_timeframe"), dict) else {}
    late_cfg = cfg.get("late_open_move_pct_by_timeframe") if isinstance(cfg.get("late_open_move_pct_by_timeframe"), dict) else {}
    overbought_cfg = cfg.get("overextended_rsi_long_by_timeframe") if isinstance(cfg.get("overextended_rsi_long_by_timeframe"), dict) else {}
    oversold_cfg = cfg.get("overextended_rsi_short_by_timeframe") if isinstance(cfg.get("overextended_rsi_short_by_timeframe"), dict) else {}

    min_move = safe_float(move_cfg.get(tf), 0.28 if tf == "15m" else 0.40 if tf == "1h" else 0.55 if tf == "4h" else 0.25)
    min_vol = safe_float(vol_cfg.get(tf), 0.25 if tf == "15m" else 0.22 if tf == "1h" else 0.18 if tf == "4h" else 0.22)
    max_elapsed = safe_float(elapsed_cfg.get(tf), 300.0 if tf == "15m" else 900.0 if tf == "1h" else 3600.0 if tf == "4h" else 120.0)
    min_body = safe_float(cfg.get("min_body_pct"), 0.42)
    max_counter_wick = safe_float(cfg.get("max_counter_wick_pct"), 0.32)
    late_move = safe_float(late_cfg.get(tf), 0.95 if tf == "15m" else 1.35 if tf == "1h" else 1.8 if tf == "4h" else 0.75)
    overbought = safe_float(overbought_cfg.get(tf), 76.0 if tf == "15m" else 75.0 if tf == "1h" else 74.0)
    oversold = safe_float(oversold_cfg.get(tf), 24.0 if tf == "15m" else 26.0 if tf == "1h" else 28.0)
    dominant_move = open_move if abs(open_move) >= abs(live_move) else live_move
    distance_ema25_pct = pct(last, ema25) if last and ema25 else 0.0

    reasons = [
        f"phase:{phase or 'unknown'}",
        f"elapsed:{round(elapsed, 1)}",
        f"open_move:{round(open_move, 4)}",
        f"live_move:{round(live_move, 4)}",
        f"live_volume_ratio:{round(vol_ratio, 3)}",
        f"body:{round(body_pct, 3)}",
        f"close_pos:{round(close_pos, 3)}",
        f"upper_wick:{round(upper_wick, 3)}",
        f"lower_wick:{round(lower_wick, 3)}",
        f"rsi14:{round(rsi14, 2)}",
        f"distance_ema25:{round(distance_ema25_pct, 4)}",
    ]
    if phase == "closed_bar_only":
        return "closed_bar_only", None, reasons + ["no_live_formation"]

    early_enough = phase == "early_open" and elapsed <= max_elapsed
    long_structure = open_move > 0 and last > ema7 >= ema25 and close_pos >= 0.58 and upper_wick <= max_counter_wick
    short_structure = open_move < 0 and last < ema7 <= ema25 and close_pos <= 0.42 and lower_wick <= max_counter_wick
    has_formation_energy = abs(open_move) >= min_move and vol_ratio >= min_vol and body_pct >= min_body

    if early_enough and has_formation_energy and long_structure:
        return "early_formation", "long", reasons + ["early_long_body_volume_ema_aligned"]
    if early_enough and has_formation_energy and short_structure:
        return "early_formation", "short", reasons + ["early_short_body_volume_ema_aligned"]

    late_extension = abs(dominant_move) >= late_move or (
        (open_move > 0 and rsi14 >= overbought and distance_ema25_pct > min_move)
        or (open_move < 0 and rsi14 <= oversold and distance_ema25_pct < -min_move)
    )
    if late_extension:
        side = "long" if dominant_move > 0 else "short" if dominant_move < 0 else None
        return "late_extension", side, reasons + ["move_already_extended_wait_for_pullback_or_reversal"]

    if has_formation_energy and (long_structure or short_structure):
        side = "long" if long_structure else "short"
        return "active_continuation", side, reasons + ["live_continuation_not_early"]

    return "neutral", None, reasons + ["no_clean_formation"]


def extreme_chase_guard_state(row: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Classify same-direction chase risk at RSI extremes.

    This is a paper-lab decision guard, not a live execution gate. It prevents
    opening fresh shorts into oversold impulse and fresh longs into overbought
    impulse while preserving reversal evidence for review.
    """
    cfg = config.get("extreme_chase_guard") if isinstance(config.get("extreme_chase_guard"), dict) else {}
    enabled = cfg.get("enabled", True) is not False
    tf = str(row.get("timeframe") or "")
    allowed_tfs = cfg.get("timeframes") if isinstance(cfg.get("timeframes"), list) else ["15m", "1h", "4h"]
    rsi14 = safe_float(row.get("rsi14"), 50.0)
    open_move = safe_float(row.get("current_bar_open_move_pct"))
    live_move = safe_float(row.get("current_bar_move_pct"))
    vol_ratio = safe_float(row.get("current_bar_volume_ratio"))
    formation_side = str(row.get("formation_entry_side") or "")
    impulse_side = str(row.get("opening_impulse_direction") or "")
    reversal_side = str(row.get("exhaustion_reversal_direction") or "")
    oversold = safe_float(cfg.get("oversold_rsi"), 32.0)
    overbought = safe_float(cfg.get("overbought_rsi"), 68.0)
    min_move = safe_float(cfg.get("min_open_move_pct"), 0.20)
    min_vol = safe_float(cfg.get("min_volume_ratio"), 0.0)
    dominant_move = open_move if abs(open_move) >= abs(live_move) else live_move
    move_side = "long" if dominant_move > 0 else "short" if dominant_move < 0 else ""
    trend_side = formation_side or impulse_side or move_side
    reasons = [
        f"tf:{tf}",
        f"rsi14:{round(rsi14, 2)}",
        f"open_move:{round(open_move, 4)}",
        f"live_move:{round(live_move, 4)}",
        f"live_volume_ratio:{round(vol_ratio, 3)}",
        f"formation_side:{formation_side or '-'}",
        f"impulse_side:{impulse_side or '-'}",
        f"move_side:{move_side or '-'}",
        f"reversal_side:{reversal_side or '-'}",
    ]
    state = "neutral"
    blocked_side = None
    reversal_candidate_side = reversal_side if reversal_side in {"long", "short"} else None
    if not enabled:
        return {
            "enabled": False,
            "state": "disabled",
            "same_direction_chase_allowed": True,
            "blocked_side": None,
            "reversal_candidate_side": reversal_candidate_side,
            "reasons": reasons + ["extreme_chase_guard_disabled"],
        }
    if tf not in {str(x) for x in allowed_tfs}:
        return {
            "enabled": True,
            "state": "out_of_scope",
            "same_direction_chase_allowed": True,
            "blocked_side": None,
            "reversal_candidate_side": reversal_candidate_side,
            "reasons": reasons + ["timeframe_not_guarded"],
        }
    has_live_impulse = abs(dominant_move) >= min_move and vol_ratio >= min_vol
    if not has_live_impulse:
        return {
            "enabled": True,
            "state": "neutral",
            "same_direction_chase_allowed": True,
            "blocked_side": None,
            "reversal_candidate_side": reversal_candidate_side,
            "reasons": reasons + [f"no_live_impulse_for_guard:min_move:{min_move}:min_vol:{min_vol}"],
        }
    if rsi14 <= oversold:
        state = "oversold"
        blocked_side = "short"
        reversal_candidate_side = reversal_candidate_side or "long"
        allowed = trend_side != "short"
        return {
            "enabled": True,
            "state": state,
            "same_direction_chase_allowed": allowed,
            "blocked_side": blocked_side,
            "reversal_candidate_side": reversal_candidate_side,
            "reasons": reasons + [f"oversold_short_chase_block:rsi<={oversold}", f"trend_side:{trend_side or '-'}"],
        }
    if rsi14 >= overbought:
        state = "overbought"
        blocked_side = "long"
        reversal_candidate_side = reversal_candidate_side or "short"
        allowed = trend_side != "long"
        return {
            "enabled": True,
            "state": state,
            "same_direction_chase_allowed": allowed,
            "blocked_side": blocked_side,
            "reversal_candidate_side": reversal_candidate_side,
            "reasons": reasons + [f"overbought_long_chase_block:rsi>={overbought}", f"trend_side:{trend_side or '-'}"],
        }
    return {
        "enabled": True,
        "state": "neutral",
        "same_direction_chase_allowed": True,
        "blocked_side": None,
        "reversal_candidate_side": reversal_candidate_side,
        "reasons": reasons + ["rsi_not_extreme"],
    }


def select_balanced_candidates(rows: list[dict[str, Any]], config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    selection_cfg = config.get("candidate_selection") if isinstance(config.get("candidate_selection"), dict) else {}
    expectancy_enabled = bool(selection_cfg.get("expectancy_score_enabled", True))
    notional = safe_float(selection_cfg.get("notional_usdt"), safe_float(config.get("paper_notional_usdt"), 100.0))
    round_trip_fee_rate = safe_float(selection_cfg.get("round_trip_fee_rate"), safe_float(config.get("fee_rate"), 0.0005) * 2.0)
    tp2_r_by_tf = selection_cfg.get("tp2_r_by_timeframe") if isinstance(selection_cfg.get("tp2_r_by_timeframe"), dict) else {}
    risk_pct_factor = safe_float(selection_cfg.get("risk_pct_factor"), 0.72)
    max_bonus = safe_float(selection_cfg.get("max_expectancy_rank_bonus"), 850.0)
    core_net = safe_float(selection_cfg.get("core_tp2_net_usdt"), 5.0)
    mid_net = safe_float(selection_cfg.get("mid_tp2_net_usdt"), 1.5)
    repeat_enabled = bool(selection_cfg.get("symbol_repeat_pressure_enabled", True))
    repeat_lookback_hours = safe_float(selection_cfg.get("symbol_repeat_lookback_hours"), 72.0)
    repeat_min_count = int(selection_cfg.get("symbol_repeat_min_count", 2) or 2)
    repeat_loss_penalty = safe_float(selection_cfg.get("symbol_repeat_loss_penalty"), 180.0)
    repeat_count_penalty = safe_float(selection_cfg.get("symbol_repeat_count_penalty"), 120.0)
    repeat_max_penalty = safe_float(selection_cfg.get("symbol_repeat_max_penalty"), 900.0)
    repeat_positive_relief = safe_float(selection_cfg.get("symbol_repeat_positive_net_relief"), 0.5)

    repeat_stats: dict[str, dict[str, Any]] = {}
    if repeat_enabled and repeat_lookback_hours > 0:
        now_ms = int(time.time() * 1000)
        lookback_ms = int(repeat_lookback_hours * 3600 * 1000)
        for closed in read_jsonl(PAPER_CLOSED, limit=3000):
            symbol = str(closed.get("symbol") or "").upper()
            if not symbol:
                continue
            closed_ms = parse_epoch_ms(closed.get("closed_at") or closed.get("updated_at"))
            if closed_ms is None or now_ms - closed_ms > lookback_ms:
                continue
            stat = repeat_stats.setdefault(symbol, {
                "count": 0,
                "wins": 0,
                "losses": 0,
                "stops": 0,
                "net_pnl": 0.0,
                "latest_closed_at": None,
            })
            stat["count"] += 1
            net = safe_float(closed.get("net_pnl"), safe_float(closed.get("net_pnl_usdt"), 0.0))
            stat["net_pnl"] = round(safe_float(stat.get("net_pnl")) + net, 6)
            if net > 0:
                stat["wins"] += 1
            elif net < 0:
                stat["losses"] += 1
            if str(closed.get("outcome") or "").lower() == "stop":
                stat["stops"] += 1
            latest = stat.get("latest_closed_at")
            closed_at = str(closed.get("closed_at") or closed.get("updated_at") or "")
            if not latest or closed_at > str(latest):
                stat["latest_closed_at"] = closed_at

    def apply_symbol_repeat_pressure(row: dict[str, Any]) -> None:
        symbol = str(row.get("symbol") or "").upper()
        stat = repeat_stats.get(symbol) if repeat_enabled else None
        if not stat or int(stat.get("count") or 0) < repeat_min_count:
            row["symbol_repeat_pressure"] = {
                "enabled": repeat_enabled,
                "applied": False,
            }
            return
        count = int(stat.get("count") or 0)
        losses = int(stat.get("losses") or 0)
        stops = int(stat.get("stops") or 0)
        net_pnl = safe_float(stat.get("net_pnl"))
        penalty = max(0.0, (count - repeat_min_count + 1) * repeat_count_penalty)
        if net_pnl < 0:
            penalty += abs(net_pnl) * repeat_loss_penalty
        if losses > 0:
            penalty += losses * repeat_count_penalty * 0.35
        if stops > 0:
            penalty += stops * repeat_count_penalty * 0.25
        if net_pnl > 0:
            penalty *= max(0.0, repeat_positive_relief)
        penalty = min(repeat_max_penalty, penalty)
        row["symbol_repeat_pressure"] = {
            "enabled": True,
            "applied": penalty > 0,
            "lookback_hours": repeat_lookback_hours,
            "count": count,
            "wins": int(stat.get("wins") or 0),
            "losses": losses,
            "stops": stops,
            "net_pnl": round(net_pnl, 6),
            "penalty": round(penalty, 6),
            "latest_closed_at": stat.get("latest_closed_at"),
        }
        if penalty > 0:
            row["rank_score"] = round(safe_float(row.get("rank_score")) - penalty, 5)

    def apply_selection_expectancy(row: dict[str, Any]) -> None:
        if not expectancy_enabled:
            row["selection_expectancy_score"] = 0.0
            row["selection_expectancy_tier"] = "disabled"
            return
        tf = str(row.get("timeframe") or "")
        max_risk = timeframe_value(
            ((config.get("risk_policy") or {}).get("max_risk_pct_by_timeframe") if isinstance(config.get("risk_policy"), dict) else {}),
            tf,
            1.5,
        )
        tp2_r = safe_float(tp2_r_by_tf.get(tf), 2.0 if tf == "15m" else 2.1 if tf == "1h" else 2.2)
        move_abs = max(abs(safe_float(row.get("current_bar_open_move_pct"))), abs(safe_float(row.get("current_bar_move_pct"))))
        vol_boost = min(max(safe_float(row.get("current_bar_volume_ratio")), safe_float(row.get("volume_ratio"))), 5.0)
        risk_pct_est = max(0.35, min(max_risk, max_risk * risk_pct_factor))
        tp2_pct_est = risk_pct_est * tp2_r
        strong_4h_selection = bool(
            tf == "4h"
            and 1.2 <= move_abs <= 6.0
            and vol_boost >= 0.8
            and safe_float(row.get("spread_bps")) <= 6.0
            and (
                "strong" in str(row.get("relative_strength_state") or row.get("skill_relative_strength") or "").lower()
                or "positive" in str(row.get("skill_relative_strength") or "").lower()
                or safe_float(row.get("rank_score")) >= 1500.0
            )
        )
        if strong_4h_selection:
            strong_cfg = ((config.get("risk_policy") or {}).get("llm_profile_strength_contract") if isinstance(config.get("risk_policy"), dict) else {})
            strong_risk_cap = safe_float(strong_cfg.get("strong_4h_momentum_max_risk_pct"), 5.5) if isinstance(strong_cfg, dict) else 5.5
            strong_tp2_cap = safe_float(strong_cfg.get("strong_4h_momentum_max_tp2_pct"), 14.0) if isinstance(strong_cfg, dict) else 14.0
            risk_pct_est = min(strong_risk_cap, max(3.2, move_abs * 0.85))
            tp2_pct_est = min(strong_tp2_cap, max(tp2_pct_est, risk_pct_est * max(tp2_r, 2.4)))
        tp2_net_est = (notional * tp2_pct_est / 100.0) - (notional * round_trip_fee_rate)
        activity_bonus = min(max_bonus, max(0.0, tp2_net_est) * 95.0 + move_abs * 18.0 + vol_boost * 22.0)
        tier = "noise"
        if tp2_net_est >= core_net:
            tier = "core"
        elif tp2_net_est >= mid_net:
            tier = "mid"
        row["selection_expectancy_score"] = round(tp2_net_est, 6)
        row["selection_expectancy_tier"] = tier
        row["selection_expectancy_rank_bonus"] = round(activity_bonus, 6)
        row["selection_strong_4h_momentum"] = strong_4h_selection
        row["selection_tp2_pct_est"] = round(tp2_pct_est, 6)
        row["selection_risk_pct_est"] = round(risk_pct_est, 6)
        row["rank_score"] = round(safe_float(row.get("rank_score")) + activity_bonus, 5)

    impulse_rows: list[dict[str, Any]] = []
    reversal_rows: list[dict[str, Any]] = []
    formation_rows: list[dict[str, Any]] = []
    watched_rows: list[dict[str, Any]] = []
    watch_state = read_json(WATCH_CANDIDATES, {"items": []})
    watched_keys = {
        (str(item.get("symbol") or ""), str(item.get("timeframe") or ""))
        for item in (watch_state.get("items") or [])
        if isinstance(item, dict)
    }
    for row in rows:
        apply_selection_expectancy(row)
        apply_symbol_repeat_pressure(row)
        formation_state, formation_side, formation_reasons = formation_timing_state(row, config)
        row["formation_timing_state"] = formation_state
        row["formation_entry_side"] = formation_side
        row["formation_timing_reasons"] = formation_reasons
        if formation_state == "early_formation" and formation_side:
            row["formation_priority"] = True
            row["rank_score"] = round(safe_float(row.get("rank_score")) + 1200.0 + abs(safe_float(row.get("current_bar_open_move_pct"))) * 14.0, 5)
            formation_rows.append(row)
        else:
            row["formation_priority"] = False
        side, reasons = opening_impulse_direction(row, config)
        row["opening_impulse_direction"] = side
        row["opening_impulse_reasons"] = reasons
        if side:
            row["opening_impulse_priority"] = True
            row["rank_score"] = round(safe_float(row.get("rank_score")) + 1000.0 + abs(safe_float(row.get("current_bar_open_move_pct"))) * 10.0, 5)
            impulse_rows.append(row)
        else:
            row["opening_impulse_priority"] = False
        reversal_side, reversal_reasons = exhaustion_reversal_direction(row, config)
        row["exhaustion_reversal_direction"] = reversal_side
        row["exhaustion_reversal_reasons"] = reversal_reasons
        if reversal_side:
            row["exhaustion_reversal_priority"] = True
            reversal_strength = max(
                abs(safe_float(row.get("live_reversal_from_high_pct"))),
                abs(safe_float(row.get("live_reversal_from_low_pct"))),
            )
            row["rank_score"] = round(safe_float(row.get("rank_score")) + 900.0 + reversal_strength * 12.0, 5)
            reversal_rows.append(row)
        else:
            row["exhaustion_reversal_priority"] = False
        chase_guard = extreme_chase_guard_state(row, config)
        row["overbought_oversold_state"] = chase_guard.get("state")
        row["same_direction_chase_allowed"] = chase_guard.get("same_direction_chase_allowed")
        row["same_direction_chase_blocked_side"] = chase_guard.get("blocked_side")
        row["reversal_candidate_side"] = chase_guard.get("reversal_candidate_side")
        row["extreme_chase_guard_reasons"] = chase_guard.get("reasons")
        row["setup_families"] = classify_setup_families(row)
        if (str(row.get("symbol")), str(row.get("timeframe"))) in watched_keys:
            row["watch_hot_path"] = True
            watch_activity_score = (
                abs(safe_float(row.get("current_bar_open_move_pct"))) * 80.0
                + abs(safe_float(row.get("current_bar_move_pct"))) * 50.0
                + max(safe_float(row.get("current_bar_volume_ratio")), safe_float(row.get("volume_ratio"))) * 40.0
            )
            row["watch_activity_score"] = round(watch_activity_score, 5)
            row["rank_score"] = round(safe_float(row.get("rank_score")) + 600.0 + watch_activity_score, 5)
            watched_rows.append(row)
        else:
            row["watch_hot_path"] = False
            row["watch_activity_score"] = 0.0
    rows = sorted(rows, key=lambda x: x.get("rank_score", 0), reverse=True)
    formation_rows = sorted(formation_rows, key=lambda x: x.get("rank_score", 0), reverse=True)
    impulse_rows = sorted(impulse_rows, key=lambda x: x.get("rank_score", 0), reverse=True)
    reversal_rows = sorted(reversal_rows, key=lambda x: x.get("rank_score", 0), reverse=True)
    watched_rows = sorted(watched_rows, key=lambda x: (safe_float(x.get("watch_activity_score")), safe_float(x.get("rank_score"))), reverse=True)
    maxn = int(config.get("max_market_candidates", 24))
    timeframes = [str(x) for x in config.get("timeframes", ["15m", "1h", "4h"])]
    per_tf_cfg = config.get("max_candidates_per_timeframe") if isinstance(config.get("max_candidates_per_timeframe"), dict) else {}
    default_quota = max(1, maxn // max(len(timeframes), 1))
    selected: list[dict[str, Any]] = []
    selected_keys: set[tuple[str, str]] = set()
    tf_counts: dict[str, int] = {}
    quota_protection = {
        "enabled": True,
        "reason": "preserve_configured_timeframe_coverage_after_hot_path_boost",
        "protected_timeframes": timeframes,
    }

    def add_selected(row: dict[str, Any]) -> bool:
        if len(selected) >= maxn:
            return False
        key = (str(row.get("symbol")), str(row.get("timeframe")))
        if key in selected_keys:
            return False
        selected.append(row)
        selected_keys.add(key)
        return True

    # OPERATION INVARIANT:
    # Early formation candidates are the primary hot path. The lab is designed
    # to catch the move while it forms, not after the closed candle advertises it.
    # Opening impulse candidates are a hot path. They must reach the LLM/fallback
    # evidence even if ordinary rank/quota selection would hide them.
    # Exhaustion reversal candidates are the opposite hot path: when a live
    # spike rejects from overbought/oversold extremes, the lab must see the
    # reversal evidence before ordinary trend-following rank can bury it.
    active_watched_rows = [
        r for r in watched_rows
        if safe_float(r.get("watch_activity_score")) >= 80.0
        or abs(safe_float(r.get("current_bar_open_move_pct"))) >= 0.8
        or max(safe_float(r.get("current_bar_volume_ratio")), safe_float(r.get("volume_ratio"))) >= 2.0
    ]
    for tf in timeframes:
        quota = int(per_tf_cfg.get(tf, default_quota) or default_quota)
        tf_rows = [r for r in rows if str(r.get("timeframe")) == tf]
        tf_counts[tf] = len(tf_rows)
        tf_hot_rows = [
            r for r in formation_rows + reversal_rows + impulse_rows + active_watched_rows + watched_rows
            if str(r.get("timeframe")) == tf
        ]
        for row in tf_hot_rows + tf_rows:
            if sum(1 for x in selected if str(x.get("timeframe")) == tf) >= quota:
                break
            add_selected(row)

    for row in formation_rows + reversal_rows + impulse_rows + active_watched_rows + watched_rows + rows:
        if len(selected) >= maxn:
            break
        add_selected(row)

    selected.sort(key=lambda x: (timeframes.index(str(x.get("timeframe"))) if str(x.get("timeframe")) in timeframes else 999, -float(x.get("rank_score") or 0)))
    return selected, {
        "mode": "balanced_by_timeframe",
        "max_market_candidates": maxn,
        "default_quota_per_timeframe": default_quota,
        "configured_quota_per_timeframe": per_tf_cfg,
        "quota_protection": quota_protection,
        "available_by_timeframe": tf_counts,
        "selected_by_timeframe": {tf: sum(1 for r in selected if str(r.get("timeframe")) == tf) for tf in timeframes},
        "expectancy_selection": {
            "enabled": expectancy_enabled,
            "core_tp2_net_usdt": core_net,
            "mid_tp2_net_usdt": mid_net,
            "selected_by_tier": {
                tier: sum(1 for r in selected if str(r.get("selection_expectancy_tier")) == tier)
                for tier in ("core", "mid", "noise", "disabled")
            },
            "top_selected": [
                {
                    "symbol": r.get("symbol"),
                    "timeframe": r.get("timeframe"),
                    "tier": r.get("selection_expectancy_tier"),
                    "tp2_net_usdt_est": r.get("selection_expectancy_score"),
                    "tp2_pct_est": r.get("selection_tp2_pct_est"),
                    "risk_pct_est": r.get("selection_risk_pct_est"),
                    "strong_4h_momentum": r.get("selection_strong_4h_momentum"),
                    "setup_families": r.get("setup_families"),
                    "rank_bonus": r.get("selection_expectancy_rank_bonus"),
                    "rank_score": r.get("rank_score"),
                    "symbol_repeat_pressure": r.get("symbol_repeat_pressure"),
                }
                for r in selected[:10]
            ],
        },
        "symbol_repeat_pressure": {
            "enabled": repeat_enabled,
            "lookback_hours": repeat_lookback_hours,
            "min_count": repeat_min_count,
            "tracked_symbols": len(repeat_stats),
            "selected_with_pressure": sum(1 for r in selected if (r.get("symbol_repeat_pressure") or {}).get("applied")),
            "top_repeat_stats": [
                {"symbol": symbol, **stat}
                for symbol, stat in sorted(
                    repeat_stats.items(),
                    key=lambda kv: (int(kv[1].get("count") or 0), -safe_float(kv[1].get("net_pnl"))),
                    reverse=True,
                )[:12]
            ],
        },
        "opening_impulse_candidates": [
            {
                "symbol": r.get("symbol"),
                "timeframe": r.get("timeframe"),
                "side": r.get("opening_impulse_direction"),
                "setup_families": r.get("setup_families"),
                "open_move_pct": r.get("current_bar_open_move_pct"),
                "live_volume_ratio": r.get("current_bar_volume_ratio"),
            }
            for r in impulse_rows[:10]
        ],
        "early_formation_candidates": [
            {
                "symbol": r.get("symbol"),
                "timeframe": r.get("timeframe"),
                "side": r.get("formation_entry_side"),
                "setup_families": r.get("setup_families"),
                "state": r.get("formation_timing_state"),
                "open_move_pct": r.get("current_bar_open_move_pct"),
                "live_volume_ratio": r.get("current_bar_volume_ratio"),
                "elapsed_seconds": r.get("current_bar_elapsed_seconds"),
                "body_pct": r.get("live_body_pct"),
                "close_position": r.get("live_close_position"),
            }
            for r in formation_rows[:10]
        ],
        "exhaustion_reversal_candidates": [
            {
                "symbol": r.get("symbol"),
                "timeframe": r.get("timeframe"),
                "side": r.get("exhaustion_reversal_direction"),
                "setup_families": r.get("setup_families"),
                "rsi14": r.get("rsi14"),
                "open_move_pct": r.get("current_bar_open_move_pct"),
                "live_volume_ratio": r.get("current_bar_volume_ratio"),
                "close_position": r.get("live_close_position"),
                "upper_wick_pct": r.get("live_upper_wick_pct"),
                "lower_wick_pct": r.get("live_lower_wick_pct"),
                "reversal_from_high_pct": r.get("live_reversal_from_high_pct"),
                "reversal_from_low_pct": r.get("live_reversal_from_low_pct"),
            }
            for r in reversal_rows[:10]
        ],
        "watch_hot_path_candidates": [
            {
                "symbol": r.get("symbol"),
                "timeframe": r.get("timeframe"),
                "setup_families": r.get("setup_families"),
                "rank_score": r.get("rank_score"),
                "opening_impulse_direction": r.get("opening_impulse_direction"),
                "exhaustion_reversal_direction": r.get("exhaustion_reversal_direction"),
                "overbought_oversold_state": r.get("overbought_oversold_state"),
                "current_bar_open_move_pct": r.get("current_bar_open_move_pct"),
                "current_bar_volume_ratio": r.get("current_bar_volume_ratio"),
                "watch_activity_score": r.get("watch_activity_score"),
            }
            for r in watched_rows[:10]
        ],
    }


def build_watch_live_scan_rows(rows: list[dict[str, Any]], config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cfg = config.get("watch_candidate_trigger") if isinstance(config.get("watch_candidate_trigger"), dict) else {}
    if cfg.get("enabled", True) is False or cfg.get("enable_live_scan", True) is False:
        return [], {"enabled": False, "reason": "watch_live_scan_disabled"}
    state = read_json(WATCH_CANDIDATES, {"items": []})
    watched = [x for x in (state.get("items") or []) if isinstance(x, dict)]
    if not watched:
        return [], {"enabled": True, "rows": 0, "reason": "no_watch_candidates"}
    row_by_symbol_tf = {
        (str(r.get("symbol") or "").upper(), str(r.get("timeframe") or "")): r
        for r in rows
        if isinstance(r, dict)
    }
    min_move_pct = safe_float(cfg.get("min_move_from_watch_pct"), 1.2)
    min_live_volume = safe_float(cfg.get("min_live_volume_ratio"), 1.2)
    max_rows = max(1, int(safe_float(cfg.get("max_live_scan_rows"), 40)))
    scan_rows: list[dict[str, Any]] = []
    skipped: dict[str, int] = {}
    for item in watched:
        symbol = str(item.get("symbol") or "").upper()
        tf = str(item.get("timeframe") or "")
        side = str(item.get("side") or "").lower()
        first = safe_float(item.get("first_price"))
        if not symbol or tf not in {"15m", "1h", "4h"} or side not in {"long", "short"} or first <= 0:
            skipped["invalid_watch_item"] = skipped.get("invalid_watch_item", 0) + 1
            continue
        base = row_by_symbol_tf.get((symbol, tf))
        if not base:
            skipped["symbol_timeframe_not_in_market_rows"] = skipped.get("symbol_timeframe_not_in_market_rows", 0) + 1
            continue
        last = safe_float(base.get("last"))
        if last <= 0:
            skipped["missing_last"] = skipped.get("missing_last", 0) + 1
            continue
        move_pct = ((last - first) / first) * 100.0 if side == "long" else ((first - last) / first) * 100.0
        volume = max(safe_float(base.get("current_bar_volume_ratio")), safe_float(base.get("volume_ratio")))
        activity = abs(move_pct) * 2.0 + volume * 3.0 + abs(safe_float(base.get("current_bar_open_move_pct"))) * 2.0
        row = dict(base)
        row.update({
            "watch_live_scan": True,
            "watch_trigger_side": side,
            "watch_trigger_key": f"{symbol}|{tf}|{side}",
            "watch_first_seen_at": item.get("first_seen_at"),
            "watch_first_price": first,
            "watch_move_from_first_pct": round(move_pct, 6),
            "watch_live_scan_activity": round(activity, 6),
            "watch_live_scan_reason": (
                "trigger_threshold_met"
                if move_pct >= min_move_pct and volume >= min_live_volume
                else "observed_not_ready"
            ),
        })
        scan_rows.append(row)
    scan_rows = sorted(scan_rows, key=lambda r: safe_float(r.get("watch_live_scan_activity")), reverse=True)[:max_rows]
    return scan_rows, {
        "enabled": True,
        "watch_items": len(watched),
        "rows": len(scan_rows),
        "skipped": skipped,
        "source": "full_market_rows_not_selected_candidate_quota",
        "max_rows": max_rows,
    }


def infer_watch_trigger_side(row: dict[str, Any]) -> tuple[str | None, str]:
    side = str(row.get("watch_trigger_side") or "").lower()
    if side in {"long", "short"}:
        return side, "watch_live_scan_forced_side"
    return infer_watch_side(row)


def watch_trigger_evidence_rows(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for source in ("candidates", "watch_scan_rows"):
        for row in evidence.get(source) or []:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol") or "").upper()
            tf = str(row.get("timeframe") or "")
            side, _ = infer_watch_trigger_side(row)
            key = (symbol, tf, str(side or ""))
            if not symbol or not tf or key in seen:
                continue
            seen.add(key)
            rows.append(row)
    return rows


def build_anchor_context(symbols: dict[str, Any], symbol: str, timeframe: str) -> dict[str, Any]:
    sym_close = close_series(symbols, symbol, timeframe)
    btc_close = close_series(symbols, "BTCUSDT", timeframe)
    eth_close = close_series(symbols, "ETHUSDT", timeframe)
    sym_ret = returns(sym_close)
    btc_ret = returns(btc_close)
    eth_ret = returns(eth_close)
    sym_ch12 = pct_change(sym_close, 12)
    btc_ch12 = pct_change(btc_close, 12)
    eth_ch12 = pct_change(eth_close, 12)
    corr_btc = pearson(sym_ret, btc_ret)
    corr_eth = pearson(sym_ret, eth_ret)
    rel_btc = None if sym_ch12 is None or btc_ch12 is None else sym_ch12 - btc_ch12
    rel_eth = None if sym_ch12 is None or eth_ch12 is None else sym_ch12 - eth_ch12
    lead_asset = "unknown"
    if corr_btc is not None and corr_eth is not None:
        lead_asset = "btc" if abs(corr_btc) >= abs(corr_eth) else "eth"
    rs_state = "unknown"
    if rel_btc is not None and rel_eth is not None:
        if rel_btc > 0 and rel_eth > 0:
            rs_state = "strong_vs_btc_eth"
        elif rel_btc < 0 and rel_eth < 0:
            rs_state = "weak_vs_btc_eth"
        else:
            rs_state = "mixed_vs_btc_eth"
    return {
        "schema_version": "btc_eth_anchor_context_v1",
        "symbol_change_12": round(sym_ch12, 4) if sym_ch12 is not None else None,
        "btc_change_12": round(btc_ch12, 4) if btc_ch12 is not None else None,
        "eth_change_12": round(eth_ch12, 4) if eth_ch12 is not None else None,
        "symbol_vs_btc_change_12": round(rel_btc, 4) if rel_btc is not None else None,
        "symbol_vs_eth_change_12": round(rel_eth, 4) if rel_eth is not None else None,
        "corr_btc_recent": round(corr_btc, 4) if corr_btc is not None else None,
        "corr_eth_recent": round(corr_eth, 4) if corr_eth is not None else None,
        "lead_asset": lead_asset,
        "relative_strength_state": rs_state,
    }


def higher_timeframe_for(timeframe: str) -> str | None:
    return {
        "5m": "15m",
        "15m": "1h",
        "1h": "4h",
        # 4h does not have a reliable higher-timeframe feed in the live
        # collector. Use 1h as execution/early-warning context instead of
        # pretending a 1d higher context exists.
        "4h": "1h",
    }.get(str(timeframe))


def context_role_for(timeframe: str) -> str:
    return "lower_execution_context" if str(timeframe) == "4h" else "higher_timeframe_context"


def build_timeframe_context(symbols: dict[str, Any], symbol: str, timeframe: str) -> dict[str, Any]:
    closes = close_series(symbols, symbol, timeframe, limit=120)
    if len(closes) < 30:
        return {"schema_version": "higher_timeframe_context_v1", "timeframe": timeframe, "available": False, "reason": "insufficient_bars"}
    e7 = ema(closes[-40:], 7)
    e25 = ema(closes[-60:], 25)
    e99 = ema(closes[-120:], 99)
    trend = "mixed"
    if e7 > e25 > e99:
        trend = "bull"
    elif e7 < e25 < e99:
        trend = "bear"
    ch3 = pct_change(closes, 3)
    ch6 = pct_change(closes, 6)
    ch12 = pct_change(closes, 12)
    distance_ema25_pct = pct(closes[-1], e25) if e25 else 0.0
    return {
        "schema_version": "higher_timeframe_context_v1",
        "timeframe": timeframe,
        "available": True,
        "trend": trend,
        "last": round(closes[-1], 10),
        "ema7": round(e7, 10),
        "ema25": round(e25, 10),
        "ema99": round(e99, 10),
        "rsi14": round(rsi(closes), 2),
        "change_3": round(ch3 or 0.0, 4),
        "change_6": round(ch6 or 0.0, 4),
        "change_12": round(ch12 or 0.0, 4),
        "distance_ema25_pct": round(distance_ema25_pct, 4),
    }


def build_higher_timeframe_context(symbols: dict[str, Any], symbol: str, timeframe: str) -> dict[str, Any]:
    higher_tf = higher_timeframe_for(timeframe)
    if not higher_tf:
        return {"schema_version": "higher_timeframe_context_v1", "available": False, "reason": "no_mapping"}
    context = build_timeframe_context(symbols, symbol, higher_tf)
    context["base_timeframe"] = timeframe
    context["context_role"] = context_role_for(timeframe)
    return context


def compact_policy_advice(policy: dict[str, Any], limit: int) -> dict[str, Any]:
    if not isinstance(policy, dict):
        return {}
    out = {
        "generated_at": policy.get("generated_at") or policy.get("updated_at"),
        "mode": policy.get("mode"),
        "summary": compact_dict(policy.get("summary"), ["closed", "winrate", "net_pnl", "net_pnl_usdt"]),
    }
    for key in ["top_positive_policies", "top_negative_policies", "top_positive_fingerprints", "top_negative_fingerprints"]:
        rows = policy.get(key)
        if isinstance(rows, list):
            out[key] = rows[:limit]
    return out


def build_professional_market_pack(
    *,
    config: dict[str, Any],
    selected_rows: list[dict[str, Any]],
    sentiment: dict[str, Any],
    symbols: dict[str, Any],
) -> dict[str, Any]:
    committee_cfg = config.get("trade_committee") if isinstance(config.get("trade_committee"), dict) else {}
    if not committee_cfg.get("enabled", True):
        return {"schema_version": "professional_market_pack_disabled_v1", "enabled": False}
    policy_limit = int(committee_cfg.get("max_policy_rows", 8) or 8)
    fingerprint_limit = int(committee_cfg.get("max_context_fingerprints", 8) or 8)
    policy = read_json(EXECUTION_POLICY_ADVICE, {})
    memory = read_json(FINGERPRINT_MEMORY, {})
    evolution = read_json(FINGERPRINT_EVOLUTION, {})
    shadow_truth = read_json(SHADOW_FINGERPRINT_TRUTH, {})
    candidate_context = []
    for row in selected_rows:
        anchor = build_anchor_context(symbols, str(row.get("symbol")), str(row.get("timeframe")))
        row["btc_eth_context"] = anchor
        candidate_context.append({
            "symbol": row.get("symbol"),
            "timeframe": row.get("timeframe"),
            "trend": row.get("trend"),
            "rank_score": row.get("rank_score"),
            "spread_bps": row.get("spread_bps"),
            "quote_age_seconds": row.get("quote_age_seconds"),
            "current_bar_move_pct": row.get("current_bar_move_pct"),
            "current_bar_open_move_pct": row.get("current_bar_open_move_pct"),
            "current_bar_elapsed_seconds": row.get("current_bar_elapsed_seconds"),
            "current_bar_phase": row.get("current_bar_phase"),
            "current_bar_volume_ratio": row.get("current_bar_volume_ratio"),
            "entry_timing_state": row.get("entry_timing_state"),
            "formation_priority": row.get("formation_priority"),
            "formation_timing_state": row.get("formation_timing_state"),
            "formation_entry_side": row.get("formation_entry_side"),
            "formation_timing_reasons": row.get("formation_timing_reasons"),
            "opening_impulse_priority": row.get("opening_impulse_priority"),
            "opening_impulse_direction": row.get("opening_impulse_direction"),
            "opening_impulse_reasons": row.get("opening_impulse_reasons"),
            "exhaustion_reversal_priority": row.get("exhaustion_reversal_priority"),
            "exhaustion_reversal_direction": row.get("exhaustion_reversal_direction"),
            "exhaustion_reversal_reasons": row.get("exhaustion_reversal_reasons"),
            "overbought_oversold_state": row.get("overbought_oversold_state"),
            "same_direction_chase_allowed": row.get("same_direction_chase_allowed"),
            "same_direction_chase_blocked_side": row.get("same_direction_chase_blocked_side"),
            "reversal_candidate_side": row.get("reversal_candidate_side"),
            "extreme_chase_guard_reasons": row.get("extreme_chase_guard_reasons"),
            "live_close_position": row.get("live_close_position"),
            "live_upper_wick_pct": row.get("live_upper_wick_pct"),
            "live_lower_wick_pct": row.get("live_lower_wick_pct"),
            "live_body_pct": row.get("live_body_pct"),
            "live_reversal_from_high_pct": row.get("live_reversal_from_high_pct"),
            "live_reversal_from_low_pct": row.get("live_reversal_from_low_pct"),
            "distance_ema25_pct": row.get("distance_ema25_pct"),
            "higher_timeframe_context": row.get("higher_timeframe_context"),
            "btc_eth_context": anchor,
            "skill_market_pack_available": bool(row.get("skill_market_pack_available")),
            "skill_breakout_state": row.get("skill_breakout_state"),
            "skill_pullback_state": row.get("skill_pullback_state"),
            "skill_recent_move_pct": row.get("skill_recent_move_pct"),
            "skill_volatility_pct": row.get("skill_volatility_pct"),
            "skill_technical_score": row.get("skill_technical_score"),
            "skill_relative_strength": (row.get("skill_relative_strength") or {}).get("interpretation") if isinstance(row.get("skill_relative_strength"), dict) else None,
            "skill_btc_alignment": (row.get("skill_btc_eth_alignment") or {}).get("btc_alignment") if isinstance(row.get("skill_btc_eth_alignment"), dict) else None,
            "skill_eth_alignment": (row.get("skill_btc_eth_alignment") or {}).get("eth_alignment") if isinstance(row.get("skill_btc_eth_alignment"), dict) else None,
        })
    return {
        "schema_version": "professional_market_pack_v1",
        "generated_at": now_iso(),
        "mode": "paper_only_no_execution",
        "market_sentiment_report": {
            "generated_at": sentiment.get("generated_at"),
            "decision": sentiment.get("decision"),
        },
        "market_state_report": {
            "source": "research_lab_reports_compact",
            "fingerprint_memory_summary": compact_dict(memory, ["generated_at", "rows", "groups", "top_positive", "top_negative", "summary"]),
            "fingerprint_evolution_summary": compact_dict(evolution, ["generated_at", "rows", "groups", "summary"]),
        },
        "execution_policy_advice": compact_policy_advice(policy, policy_limit),
        "shadow_fingerprint_truth": compact_dict(shadow_truth, ["generated_at", "closed", "summary", "top_positive", "top_negative"]),
        "btc_eth_anchor_source": {
            "collector": "ws_collector/runtime/market_cache_snapshot.json",
            "btc_context_summary_csv_exists": BTC_CONTEXT_SUMMARY.exists(),
        },
        "candidate_context": candidate_context[:fingerprint_limit],
        "committee_rules": {
            "min_confidence_for_trade": committee_cfg.get("min_confidence_for_trade", 0.55),
            "prefer_observe_when_uncertain": bool(committee_cfg.get("prefer_observe_when_uncertain", True)),
            "writes_to_live_system": False,
        },
    }


def build_skill_market_pack(row: dict[str, Any]) -> dict[str, Any]:
    if not SKILL_LAYER_AVAILABLE or skill_ohlcv_loader_run is None or skill_market_pack_builder_run is None:
        return {"available": False, "reason": "skill_layer_unavailable"}
    symbol = str(row.get("symbol") or "").upper()
    timeframe = str(row.get("timeframe") or "")
    symbol_rows = ((skill_ohlcv_loader_run({"symbol": symbol, "timeframe": timeframe, "limit": 80}).get("result") or {}).get("rows") or [])
    btc_rows = ((skill_ohlcv_loader_run({"symbol": "BTCUSDT", "timeframe": timeframe, "limit": 80}).get("result") or {}).get("rows") or [])
    eth_rows = ((skill_ohlcv_loader_run({"symbol": "ETHUSDT", "timeframe": timeframe, "limit": 80}).get("result") or {}).get("rows") or [])
    result = skill_market_pack_builder_run(
        {
            "symbol": symbol,
            "timeframe": timeframe,
            "rows": symbol_rows,
            "btc_closes": [safe_float(x.get("close")) for x in btc_rows],
            "eth_closes": [safe_float(x.get("close")) for x in eth_rows],
        }
    )
    return result.get("result") if skill_result_ok(result) else {"available": False, "reason": "skill_market_pack_failed", "errors": result.get("errors", []) if isinstance(result, dict) else []}


def build_skill_freshness(status: dict[str, Any]) -> dict[str, Any]:
    if not SKILL_LAYER_AVAILABLE or skill_data_freshness_guard_run is None:
        return {"data_fresh": True, "action": "allow", "stale_sources": [], "source": "fallback"}
    result = skill_data_freshness_guard_run(
        {
            "quote_age_seconds": status.get("quote_last_message_age_seconds"),
            "collector_age_seconds": status.get("last_message_age_seconds"),
        }
    )
    payload = result.get("result") if isinstance(result, dict) else None
    if not isinstance(payload, dict):
        return {"data_fresh": True, "action": "allow", "stale_sources": [], "source": "fallback_invalid_skill"}
    payload["source"] = "skill_data_freshness_guard"
    payload["warnings"] = result.get("warnings", []) if isinstance(result, dict) else []
    return payload


def build_skill_risk_sizing(signal: dict[str, Any], risk_profile: dict[str, Any]) -> dict[str, Any]:
    if not SKILL_LAYER_AVAILABLE or skill_risk_sizing_run is None:
        multiplier = safe_float(risk_profile.get("notional_multiplier"), 1.0)
        return {
            "source": "fallback",
            "risk_multiplier": multiplier,
            "risk_reason": "fallback_notional_multiplier",
            "max_loss_r": multiplier,
            "suggested_position_units": multiplier,
        }
    band = str(risk_profile.get("band") or "medium")
    result = skill_risk_sizing_run(
        {
            "decision": "enter",
            "confidence": safe_float(signal.get("confidence")),
            "band": band,
        }
    )
    payload = result.get("result") if isinstance(result, dict) else None
    if not isinstance(payload, dict):
        multiplier = safe_float(risk_profile.get("notional_multiplier"), 1.0)
        return {
            "source": "fallback_invalid_skill",
            "risk_multiplier": multiplier,
            "risk_reason": "fallback_invalid_skill",
            "max_loss_r": multiplier,
            "suggested_position_units": multiplier,
            "warnings": list(result.get("errors") or []) if isinstance(result, dict) else ["risk_sizing_invalid_result"],
        }
    payload["source"] = "skill_risk_sizing"
    payload["warnings"] = list(result.get("warnings") or []) if isinstance(result, dict) else []
    return payload


def create_skill_paper_order(signal: dict[str, Any], risk_multiplier: float) -> dict[str, Any] | None:
    if not SKILL_LAYER_AVAILABLE or skill_paper_order_run is None:
        return None
    result = skill_paper_order_run(
        {
            "decision": signal,
            "risk_multiplier": risk_multiplier,
        }
    )
    if not isinstance(result, dict):
        return None
    payload = result.get("result")
    return payload if isinstance(payload, dict) else None


def build_post_trade_journal(trade: dict[str, Any]) -> dict[str, Any] | None:
    if not SKILL_LAYER_AVAILABLE or skill_post_trade_journal_run is None:
        return None
    result = skill_post_trade_journal_run({"trade": trade})
    if not isinstance(result, dict):
        return None
    payload = result.get("result")
    if not isinstance(payload, dict):
        return None
    payload["_skill_name"] = result.get("skill_name")
    payload["_warnings"] = list(result.get("warnings") or [])
    return payload


def build_lifecycle_skill_audit(config: dict[str, Any]) -> dict[str, Any]:
    lifecycle_cfg = config.get("paper_lifecycle_skill") if isinstance(config.get("paper_lifecycle_skill"), dict) else {}
    if not lifecycle_cfg.get("enabled", True):
        return {"enabled": False, "mode": "disabled"}
    if not SKILL_LAYER_AVAILABLE or skill_paper_lifecycle_run is None:
        return {"enabled": True, "mode": "audit_only", "ok": False, "reason": "paper_lifecycle_skill_unavailable"}
    result = skill_paper_lifecycle_run({"mode": "dry_run", "dry_run": True, "config": config})
    if not isinstance(result, dict):
        return {"enabled": True, "mode": "audit_only", "ok": False, "reason": "paper_lifecycle_skill_invalid_result"}
    payload = result.get("result") if isinstance(result.get("result"), dict) else {}
    projections = payload.get("projections") if isinstance(payload.get("projections"), list) else []
    max_rows = int(lifecycle_cfg.get("max_projection_rows", 50) or 50)
    return {
        "enabled": True,
        "mode": "audit_only",
        "ok": bool(result.get("ok", False)),
        "tracked_positions": payload.get("tracked_positions"),
        "open_positions": payload.get("open_positions"),
        "pending_entry_positions": payload.get("pending_entry_positions"),
        "would_close_positions": payload.get("would_close_positions"),
        "would_update_positions": payload.get("would_update_positions"),
        "writes_performed": bool(payload.get("writes_performed", False)),
        "projection_sample": projections[: max(0, max_rows)],
        "errors": list(result.get("errors") or []),
        "warnings": list(result.get("warnings") or []),
    }


def apply_skill_market_pack_to_row(row: dict[str, Any], skill_pack: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(skill_pack, dict) or not skill_pack.get("available", False):
        return row
    mapped_trend = {
        "bullish": "bull",
        "bearish": "bear",
        "mixed": "mixed",
    }.get(str(skill_pack.get("trend") or "").lower())
    technical = skill_pack.get("technical") if isinstance(skill_pack.get("technical"), dict) else {}
    indicator_values = technical.get("indicator_values") if isinstance(technical.get("indicator_values"), dict) else {}
    correlation = skill_pack.get("btc_eth_correlation") if isinstance(skill_pack.get("btc_eth_correlation"), dict) else {}
    strength = skill_pack.get("relative_strength") if isinstance(skill_pack.get("relative_strength"), dict) else {}
    if mapped_trend:
        row["trend"] = mapped_trend
    row["skill_market_pack_available"] = True
    row["skill_breakout_state"] = skill_pack.get("breakout_state")
    row["skill_pullback_state"] = skill_pack.get("pullback_state")
    row["skill_recent_move_pct"] = skill_pack.get("recent_move_pct")
    row["skill_volatility_pct"] = skill_pack.get("volatility_pct")
    row["skill_technical_score"] = technical.get("technical_score")
    row["skill_indicator_values"] = indicator_values
    row["skill_relative_strength"] = strength
    row["skill_btc_eth_alignment"] = {
        "btc_alignment": correlation.get("btc_alignment"),
        "eth_alignment": correlation.get("eth_alignment"),
        "rolling_corr_btc": correlation.get("rolling_corr_btc"),
        "rolling_corr_eth": correlation.get("rolling_corr_eth"),
    }
    return row


def select_prompt_candidate_rows(rows: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Preserve tradeable timeframe coverage in the bounded model prompt."""
    limit = int(safe_float(config.get("llm_prompt_max_candidates"), 8))
    if limit <= 0 or len(rows) <= limit:
        return list(rows)

    configured_tfs = [str(value) for value in (config.get("timeframes") or ["15m", "1h", "4h"])]
    tradeable_tfs = [str(value) for value in (config.get("tradeable_timeframes") or configured_tfs)]
    context_tfs = [tf for tf in configured_tfs if tf not in tradeable_tfs]
    context_budget = min(
        max(0, int(safe_float(config.get("llm_prompt_context_candidates"), 2))),
        max(0, limit - len(tradeable_tfs)),
    ) if context_tfs else 0
    trade_budget = limit - context_budget
    by_tf = {tf: [row for row in rows if str(row.get("timeframe")) == tf] for tf in configured_tfs}
    selected: list[dict[str, Any]] = []
    selected_ids: set[int] = set()

    offsets = {tf: 0 for tf in tradeable_tfs}
    while len(selected) < trade_budget:
        added = False
        for tf in tradeable_tfs:
            bucket = by_tf.get(tf) or []
            offset = offsets[tf]
            if offset >= len(bucket):
                continue
            row = bucket[offset]
            offsets[tf] = offset + 1
            selected.append(row)
            selected_ids.add(id(row))
            added = True
            if len(selected) >= trade_budget:
                break
        if not added:
            break

    context_added = 0
    for row in rows:
        if context_added >= context_budget or len(selected) >= limit:
            break
        if id(row) in selected_ids or str(row.get("timeframe")) not in context_tfs:
            continue
        selected.append(row)
        selected_ids.add(id(row))
        context_added += 1

    for row in rows:
        if len(selected) >= limit:
            break
        if id(row) not in selected_ids:
            selected.append(row)
            selected_ids.add(id(row))
    return selected


def compact_evidence_for_prompt(evidence: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
    config = config or {}
    sentiment = evidence.get("market_sentiment") if isinstance(evidence.get("market_sentiment"), dict) else {}
    decision = sentiment.get("decision") if isinstance(sentiment.get("decision"), dict) else {}
    freshness_guard = evidence.get("freshness_guard") if isinstance(evidence.get("freshness_guard"), dict) else {}
    selection = evidence.get("candidate_selection") if isinstance(evidence.get("candidate_selection"), dict) else {}

    def slim_anchor(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        return {
            "relative_strength_state": value.get("relative_strength_state"),
            "symbol_vs_btc_change_12": value.get("symbol_vs_btc_change_12"),
            "symbol_vs_eth_change_12": value.get("symbol_vs_eth_change_12"),
            "btc_change_12": value.get("btc_change_12"),
            "eth_change_12": value.get("eth_change_12"),
            "corr_btc_recent": value.get("corr_btc_recent"),
            "corr_eth_recent": value.get("corr_eth_recent"),
            "lead_asset": value.get("lead_asset"),
        }

    def slim_higher_tf(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        return {
            "timeframe": value.get("timeframe"),
            "available": value.get("available"),
            "context_role": value.get("context_role"),
            "trend": value.get("trend"),
            "rsi14": value.get("rsi14"),
            "change_3": value.get("change_3"),
            "change_6": value.get("change_6"),
            "change_12": value.get("change_12"),
            "distance_ema25_pct": value.get("distance_ema25_pct"),
        }

    def slim_skill_map(row: dict[str, Any]) -> dict[str, Any]:
        strength = row.get("skill_relative_strength") if isinstance(row.get("skill_relative_strength"), dict) else {}
        alignment = row.get("skill_btc_eth_alignment") if isinstance(row.get("skill_btc_eth_alignment"), dict) else {}
        return {
            "relative_strength": strength.get("interpretation") or row.get("skill_relative_strength"),
            "btc_alignment": alignment.get("btc_alignment"),
            "eth_alignment": alignment.get("eth_alignment"),
            "breakout_state": row.get("skill_breakout_state"),
            "pullback_state": row.get("skill_pullback_state"),
            "recent_move_pct": row.get("skill_recent_move_pct"),
            "volatility_pct": row.get("skill_volatility_pct"),
            "technical_score": row.get("skill_technical_score"),
        }

    def rf(value: Any, ndigits: int = 4) -> float | None:
        try:
            if value is None:
                return None
            x = float(value)
            if math.isnan(x) or math.isinf(x):
                return None
            return round(x, ndigits)
        except Exception:
            return None

    compact_candidates = []
    # Keep the deterministic candidate/watch universe wide, but keep the LLM prompt bounded.
    # Qwen was returning truncated prose when the full 18-candidate evidence pack was sent.
    all_candidate_rows = [row for row in (evidence.get("candidates") or []) if isinstance(row, dict)]
    rows_for_prompt = select_prompt_candidate_rows(all_candidate_rows, config)
    tradeable_tfs = {str(value) for value in (config.get("tradeable_timeframes") or config.get("timeframes") or [])}
    for row in rows_for_prompt:
        if not isinstance(row, dict):
            continue
        htf = slim_higher_tf(row.get("higher_timeframe_context"))
        anchor = slim_anchor(row.get("btc_eth_context"))
        skill = slim_skill_map(row)
        compact_candidates.append({
            "symbol": row.get("symbol"),
            "tf": row.get("timeframe"),
            "prompt_role": "trade_candidate" if str(row.get("timeframe")) in tradeable_tfs else "context_only",
            "setup_families": row.get("setup_families"),
            "last": rf(row.get("last"), 8),
            "trend": row.get("trend"),
            "rsi": rf(row.get("rsi14"), 2),
            "chg3": rf(row.get("change_3")),
            "chg6": rf(row.get("change_6")),
            "chg12": rf(row.get("change_12")),
            "vol": rf(row.get("volume_ratio"), 3),
            "cur_vol": rf(row.get("current_bar_volume_ratio"), 3),
            "spread": rf(row.get("spread_bps"), 2),
            "open_move": rf(row.get("current_bar_open_move_pct")),
            "bar_move": rf(row.get("current_bar_move_pct")),
            "phase": row.get("current_bar_phase"),
            "formation": row.get("formation_timing_state"),
            "formation_side": row.get("formation_entry_side"),
            "impulse": row.get("opening_impulse_direction"),
            "reversal": row.get("exhaustion_reversal_direction") or row.get("reversal_candidate_side"),
            "obos": row.get("overbought_oversold_state"),
            "chase_allowed": row.get("same_direction_chase_allowed"),
            "blocked_side": row.get("same_direction_chase_blocked_side"),
            "close_pos": rf(row.get("live_close_position"), 3),
            "wick_hi": rf(row.get("live_upper_wick_pct"), 3),
            "wick_lo": rf(row.get("live_lower_wick_pct"), 3),
            "ema25_dist": rf(row.get("distance_ema25_pct")),
            "rank": rf(row.get("rank_score"), 2),
            "htf": {
                "tf": htf.get("timeframe"),
                "trend": htf.get("trend"),
                "rsi": rf(htf.get("rsi14"), 2),
                "chg6": rf(htf.get("change_6")),
            },
            "btc_eth": {
                "rs": anchor.get("relative_strength_state"),
                "btc12": rf(anchor.get("btc_change_12")),
                "eth12": rf(anchor.get("eth_change_12")),
                "vs_btc12": rf(anchor.get("symbol_vs_btc_change_12")),
                "vs_eth12": rf(anchor.get("symbol_vs_eth_change_12")),
            },
            "skill": {
                "rs": skill.get("relative_strength"),
                "btc": skill.get("btc_alignment"),
                "eth": skill.get("eth_alignment"),
                "bo": skill.get("breakout_state"),
                "pb": skill.get("pullback_state"),
            },
        })
    compact_selection = {
        "max_market_candidates": selection.get("max_market_candidates"),
        "selected": selection.get("selected"),
        "available_by_timeframe": selection.get("available_by_timeframe"),
        "selected_by_timeframe": selection.get("selected_by_timeframe"),
        "tier_counts": selection.get("tier_counts"),
        "expectancy_selection": selection.get("expectancy_selection"),
        "hot_paths": {
            "opening_impulse": selection.get("opening_impulse_candidates"),
            "early_formation": selection.get("early_formation_candidates"),
            "exhaustion_reversal": selection.get("exhaustion_reversal_candidates"),
            "watch": selection.get("watch_hot_path_candidates"),
        },
        "prompt_candidate_policy": {
            "limit": int(safe_float(config.get("llm_prompt_max_candidates"), 8)),
            "context_limit": int(safe_float(config.get("llm_prompt_context_candidates"), 2)),
            "tradeable_timeframes": sorted(tradeable_tfs),
            "selected_by_role": {
                "trade_candidate": sum(1 for row in rows_for_prompt if str(row.get("timeframe")) in tradeable_tfs),
                "context_only": sum(1 for row in rows_for_prompt if str(row.get("timeframe")) not in tradeable_tfs),
            },
            "selected_by_timeframe": {
                tf: sum(1 for row in rows_for_prompt if str(row.get("timeframe")) == tf)
                for tf in (config.get("timeframes") or ["15m", "1h", "4h"])
            },
        },
    }
    return {
        "schema_version": "llm_signal_prompt_evidence_v2_compact",
        "generated_at": evidence.get("generated_at"),
        "freshness_guard": freshness_guard,
        "market_sentiment": {
            "market_bias": decision.get("market_bias"),
            "confidence": decision.get("confidence"),
            "risk_multipliers": decision.get("risk_multipliers"),
            "notes": list(decision.get("notes") or [])[:6],
        },
        "candidate_selection": compact_selection,
        "candidates": compact_candidates,
    }


def compact_evidence_for_json_repair(evidence: dict[str, Any]) -> dict[str, Any]:
    sentiment = evidence.get("market_sentiment") if isinstance(evidence.get("market_sentiment"), dict) else {}
    decision = sentiment.get("decision") if isinstance(sentiment.get("decision"), dict) else {}
    rows: list[dict[str, Any]] = []
    for row in evidence.get("candidates") or []:
        if not isinstance(row, dict):
            continue
        rows.append({
            "symbol": row.get("symbol"),
            "timeframe": row.get("timeframe"),
            "side_hint": row.get("formation_entry_side") or row.get("opening_impulse_direction") or row.get("exhaustion_reversal_direction"),
            "last": row.get("last"),
            "trend": row.get("trend"),
            "rsi14": row.get("rsi14"),
            "change_3": row.get("change_3"),
            "change_6": row.get("change_6"),
            "volume_ratio": row.get("volume_ratio"),
            "spread_bps": row.get("spread_bps"),
            "quote_age_seconds": row.get("quote_age_seconds"),
            "current_bar_open_move_pct": row.get("current_bar_open_move_pct"),
            "current_bar_volume_ratio": row.get("current_bar_volume_ratio"),
            "live_close_position": row.get("live_close_position"),
            "live_reversal_from_high_pct": row.get("live_reversal_from_high_pct"),
            "live_reversal_from_low_pct": row.get("live_reversal_from_low_pct"),
            "formation_timing_state": row.get("formation_timing_state"),
            "entry_timing_state": row.get("entry_timing_state"),
            "exhaustion_reversal_direction": row.get("exhaustion_reversal_direction"),
            "setup_families": row.get("setup_families"),
            "rank_score": row.get("rank_score"),
        })
    return {
        "schema_version": "llm_signal_prompt_evidence_repair_v1",
        "freshness_guard": evidence.get("freshness_guard"),
        "market_sentiment": {
            "market_bias": decision.get("market_bias"),
            "confidence": decision.get("confidence"),
            "risk_multipliers": decision.get("risk_multipliers"),
            "notes": list(decision.get("notes") or [])[:6],
        },
        "candidate_selection": evidence.get("candidate_selection"),
        "candidates": rows,
    }


LLM_OPPORTUNITY_TERMS = (
    "opportunity",
    "firsat",
    "fÄ±rsat",
    "potansiyel",
    "strongest",
    "en guclu",
    "en gÃ¼Ã§lÃ¼",
    "onerilir",
    "Ã¶nerilir",
    "high-probability",
    "high probability",
)


def llm_has_empty_opportunity_decision(llm: dict[str, Any]) -> bool:
    if llm.get("signals"):
        return False
    if llm.get("no_trade_reasons"):
        return False
    summary = str(llm.get("summary") or "").lower()
    return any(term in summary for term in LLM_OPPORTUNITY_TERMS)


def repair_empty_opportunity_decision(
    *,
    config: dict[str, Any],
    evidence: dict[str, Any],
    model: str,
    timeout_seconds: int,
    parsed: dict[str, Any],
) -> dict[str, Any]:
    """Resolve an invalid LLM contract: opportunity summary with no signal/reason."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": JSON_REPAIR_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": "/no_think\nContract Repair Input JSON:\n"
                + json.dumps(
                    {
                        "contract_violation": "summary_says_opportunity_but_signals_and_no_trade_reasons_are_empty",
                        "previous_valid_json": {
                            "market_bias": parsed.get("market_bias"),
                            "summary": parsed.get("summary"),
                            "signals": parsed.get("signals") or [],
                            "no_trade_reasons": parsed.get("no_trade_reasons") or [],
                            "needed_telemetry": parsed.get("needed_telemetry") or [],
                        },
                        "required_resolution": "Return at least one valid signal from candidates, or return no_trade_reasons with the hard rule that blocks every opportunity named in summary.",
                        "compact_evidence": compact_evidence_for_json_repair(evidence),
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        "stream": False,
        "format": "json",
        "think": bool(config.get("llm_think", False)),
        "keep_alive": config.get("llm_keep_alive", "30m"),
        "options": {
            "temperature": 0.05,
            "num_ctx": int(config.get("llm_num_ctx", 8192)),
            "num_predict": max(1800, min(int(config.get("llm_num_predict", 2500)), 4096)),
        },
    }
    meta: dict[str, Any] = {"attempted": True, "used": False, "reason": "empty_opportunity_decision"}
    try:
        proc = subprocess.run(
            [
                "curl",
                "-sS",
                "--max-time",
                str(max(1, timeout_seconds)),
                config.get("ollama_url", DEFAULT_CONFIG["ollama_url"]),
                "-d",
                json.dumps(payload, ensure_ascii=False),
            ],
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
        )
        meta["returncode"] = proc.returncode
        if proc.returncode != 0:
            meta["error"] = f"rc={proc.returncode} stderr={proc.stderr[-500:]}"
            parsed["_contract_repair_retry"] = meta
            return parsed
        outer = json.loads(proc.stdout)
        message = outer.get("message") or {}
        repaired = extract_json(message.get("content") or "{}")
        meta["done_reason"] = outer.get("done_reason")
        if repaired.get("parse_error"):
            meta["parse_error"] = str(repaired.get("parse_error"))[:180]
            meta["raw_tail"] = str(repaired.get("raw") or "")[-400:]
            parsed["_contract_repair_retry"] = meta
            return parsed
        repaired["_contract_repair_retry"] = {**meta, "used": True}
        return repaired
    except Exception as exc:
        meta["error"] = str(exc)[:500]
        parsed["_contract_repair_retry"] = meta
        return parsed


def build_features(config: dict[str, Any]) -> dict[str, Any]:
    snap = read_json(MARKET_SNAPSHOT, {})
    quotes = read_json(QUOTE_SNAPSHOT, {}).get("quotes", {})
    status = read_json(COLLECTOR_STATUS, {})
    sentiment = read_json(MARKET_SENTIMENT, {})
    execution_tradable = build_execution_tradable_map()
    execution_skips: dict[str, int] = {}
    rows: list[dict[str, Any]] = []
    tnow = time.time()
    symbols = snap.get("symbols") or {}
    for symbol, tf_map in symbols.items():
        execution_skip_reason = execution_tradable_reason(str(symbol), execution_tradable)
        if execution_skip_reason:
            execution_skips[execution_skip_reason] = execution_skips.get(execution_skip_reason, 0) + 1
            continue
        q = quotes.get(symbol) or {}
        bid = safe_float(q.get("best_bid"))
        ask = safe_float(q.get("best_ask"))
        mid = (bid + ask) / 2.0 if bid and ask else 0.0
        spread_bps = ((ask - bid) / mid * 10000.0) if mid else None
        quote_age = tnow - safe_float(q.get("cached_at"), tnow)
        for tf in config.get("timeframes", ["15m", "1h", "4h"]):
            bars = tf_map.get(tf) or []
            if len(bars) < 30:
                continue
            closed = [b for b in bars if b.get("closed")]
            series = closed[-80:] if len(closed) >= 30 else bars[-80:]
            closes = [safe_float(b.get("close")) for b in series if safe_float(b.get("close")) > 0]
            vols = [safe_float(b.get("volume")) for b in series]
            if len(closes) < 30:
                continue
            last_bar = series[-1]
            last = mid or closes[-1]
            e7 = ema(closes[-40:], 7)
            e25 = ema(closes[-60:], 25)
            e99 = ema(closes[-80:], 99)
            r = rsi(closes)
            ch3 = pct(closes[-1], closes[-4]) if len(closes) >= 4 else 0.0
            ch6 = pct(closes[-1], closes[-7]) if len(closes) >= 7 else 0.0
            ch12 = pct(closes[-1], closes[-13]) if len(closes) >= 13 else 0.0
            rng = [abs(pct(safe_float(b.get("high")), safe_float(b.get("low")))) for b in series[-20:] if safe_float(b.get("low"))]
            vol_pct = sum(rng) / len(rng) if rng else 0.0
            vol_last = vols[-1] if vols else 0.0
            vol_avg = sum(vols[-21:-1]) / 20.0 if len(vols) >= 21 else (sum(vols) / max(len(vols), 1))
            vol_ratio = vol_last / vol_avg if vol_avg else 1.0
            live_bar = bars[-1] if bars and isinstance(bars[-1], dict) and not bars[-1].get("closed") else None
            live_move_pct = pct(last, closes[-1]) if last and closes[-1] else 0.0
            live_volume = safe_float(live_bar.get("volume")) if isinstance(live_bar, dict) else 0.0
            live_volume_ratio = live_volume / vol_avg if live_volume and vol_avg else 0.0
            live_open = safe_float(live_bar.get("open")) if isinstance(live_bar, dict) else 0.0
            live_open_move_pct = pct(last, live_open) if live_open and last else 0.0
            live_high = safe_float(live_bar.get("high")) if isinstance(live_bar, dict) else 0.0
            live_low = safe_float(live_bar.get("low")) if isinstance(live_bar, dict) else 0.0
            live_range = max(0.0, live_high - live_low) if live_high and live_low else 0.0
            live_close_position = ((last - live_low) / live_range) if live_range > 0 else 0.5
            live_close_position = max(0.0, min(1.0, live_close_position))
            live_upper_wick_pct = ((live_high - max(live_open, last)) / live_range) if live_range > 0 and live_open else 0.0
            live_lower_wick_pct = ((min(live_open, last) - live_low) / live_range) if live_range > 0 and live_open else 0.0
            live_body_pct = (abs(last - live_open) / live_range) if live_range > 0 and live_open else 0.0
            live_reversal_from_high_pct = pct(last, live_high) if live_high and last else 0.0
            live_reversal_from_low_pct = pct(last, live_low) if live_low and last else 0.0
            live_open_ms = safe_float(live_bar.get("open_time")) if isinstance(live_bar, dict) else 0.0
            current_bar_elapsed_seconds = max(0.0, tnow - (live_open_ms / 1000.0)) if live_open_ms else None
            early_window_seconds = 300.0 if tf == "15m" else 900.0 if tf == "1h" else 3600.0 if tf == "4h" else 120.0
            current_bar_phase = "closed_bar_only"
            if live_bar:
                if current_bar_elapsed_seconds is not None and current_bar_elapsed_seconds <= early_window_seconds:
                    current_bar_phase = "early_open"
                else:
                    current_bar_phase = "mid_bar"
            current_bar_state = "closed_bar_only"
            if live_bar:
                directional_move = live_open_move_pct if abs(live_open_move_pct) >= abs(live_move_pct) else live_move_pct
                if current_bar_phase == "early_open" and directional_move >= 0.25 and live_volume_ratio >= 0.20:
                    current_bar_state = "early_open_impulse_up"
                elif current_bar_phase == "early_open" and directional_move <= -0.25 and live_volume_ratio >= 0.20:
                    current_bar_state = "early_open_impulse_down"
                elif directional_move >= 0.35 and live_volume_ratio >= 0.35:
                    current_bar_state = "live_impulse_up"
                elif directional_move <= -0.35 and live_volume_ratio >= 0.35:
                    current_bar_state = "live_impulse_down"
                elif abs(directional_move) >= 0.18:
                    current_bar_state = "live_early_move"
                else:
                    current_bar_state = "live_quiet"
            higher_context = build_higher_timeframe_context(symbols, symbol, tf)
            trend = "mixed"
            if e7 > e25 > e99:
                trend = "bull"
            elif e7 < e25 < e99:
                trend = "bear"
            min_volume_ratio = timeframe_value(config.get("min_volume_ratio_by_timeframe"), tf, 0.0)
            if vol_ratio < min_volume_ratio:
                continue
            momentum_score = abs(ch3) * 1.4 + abs(ch6) + abs(ch12) * 0.6 + min(vol_ratio, 4.0) * 0.2
            if tf == "15m" and live_bar:
                # OPERATION INVARIANT:
                # LLM lab must not wait for a full 15m candle to notice the
                # first impulse. Closed-bar features remain the baseline, but
                # live quote/current-candle movement is added as early evidence.
                momentum_score += abs(live_move_pct) * 2.0 + min(live_volume_ratio, 3.0) * 0.25
                if current_bar_phase == "early_open":
                    momentum_score += abs(live_open_move_pct) * 2.8 + min(live_volume_ratio, 3.0) * 0.35
            if tf == "1h" and live_bar:
                # 1h is an execution horizon, but it should still benefit from
                # lower-candle live evidence instead of waiting for a full hour.
                momentum_score += abs(live_move_pct) * 1.7 + min(live_volume_ratio, 3.0) * 0.22
                if current_bar_phase == "early_open":
                    momentum_score += abs(live_open_move_pct) * 2.0 + min(live_volume_ratio, 3.0) * 0.28
            if tf == "4h" and live_bar and current_bar_phase == "early_open":
                # 4h entries should not wait for a full 4h candle if the first
                # hour already shows a strong directional push. Use this as
                # early evidence, while 1h lower_execution_context carries
                # structure confirmation.
                momentum_score += abs(live_open_move_pct) * 1.4 + min(live_volume_ratio, 3.0) * 0.20
            if spread_bps is not None and spread_bps > 10:
                momentum_score *= 0.4
            if quote_age > 10:
                momentum_score *= 0.5
            rows.append({
                "symbol": symbol,
                "timeframe": tf,
                "last": round(last, 10),
                "trend": trend,
                "ema7": round(e7, 10),
                "ema25": round(e25, 10),
                "ema99": round(e99, 10),
                "distance_ema25_pct": round(pct(last, e25), 4) if last and e25 else 0.0,
                "rsi14": round(r, 2),
                "change_3": round(ch3, 4),
                "change_6": round(ch6, 4),
                "change_12": round(ch12, 4),
                "volatility_pct": round(vol_pct, 4),
                "volume_ratio": round(vol_ratio, 3),
                "spread_bps": round(spread_bps, 3) if spread_bps is not None else None,
                "quote_age_seconds": round(quote_age, 3),
                "bar_open_time": last_bar.get("open_time"),
                "bar_close_time": last_bar.get("close_time"),
                "closed_bar": bool(last_bar.get("closed")),
                "current_bar_move_pct": round(live_move_pct, 4),
                "current_bar_open_move_pct": round(live_open_move_pct, 4),
                "current_bar_elapsed_seconds": round(current_bar_elapsed_seconds, 3) if current_bar_elapsed_seconds is not None else None,
                "current_bar_phase": current_bar_phase,
                "current_bar_volume_ratio": round(live_volume_ratio, 3),
                "live_high": round(live_high, 10),
                "live_low": round(live_low, 10),
                "live_close_position": round(live_close_position, 4),
                "live_upper_wick_pct": round(live_upper_wick_pct, 4),
                "live_lower_wick_pct": round(live_lower_wick_pct, 4),
                "live_body_pct": round(live_body_pct, 4),
                "live_reversal_from_high_pct": round(live_reversal_from_high_pct, 4),
                "live_reversal_from_low_pct": round(live_reversal_from_low_pct, 4),
                "entry_timing_state": current_bar_state,
                "higher_timeframe_context": higher_context,
                "rank_score": round(momentum_score, 5),
            })
    selected_rows, selection = select_balanced_candidates(rows, config)
    watch_scan_rows, watch_scan_summary = build_watch_live_scan_rows(rows, config)
    freshness_guard = build_skill_freshness(status)
    skill_market_pack_summary: list[dict[str, Any]] = []

    def enrich_with_skill_market_pack(row: dict[str, Any], *, include_summary: bool = False) -> None:
        skill_pack = build_skill_market_pack(row)
        row["skill_market_pack"] = skill_pack
        if isinstance(skill_pack, dict):
            apply_skill_market_pack_to_row(row, skill_pack)
            if not include_summary:
                return
            corr = row.get("skill_btc_eth_alignment") if isinstance(row.get("skill_btc_eth_alignment"), dict) else {}
            strength = row.get("skill_relative_strength") if isinstance(row.get("skill_relative_strength"), dict) else {}
            skill_market_pack_summary.append(
                {
                    "symbol": row.get("symbol"),
                    "timeframe": row.get("timeframe"),
                    "available": bool(skill_pack.get("available", False)),
                    "trend": skill_pack.get("trend"),
                    "breakout_state": skill_pack.get("breakout_state"),
                    "relative_strength": strength.get("interpretation"),
                    "btc_alignment": corr.get("btc_alignment"),
                    "eth_alignment": corr.get("eth_alignment"),
                    "technical_score": row.get("skill_technical_score"),
                }
            )

    for row in selected_rows:
        enrich_with_skill_market_pack(row, include_summary=True)
    # Watch-live-scan rows can become executable LLM signals even when they are
    # not part of the selected candidate quota. They must carry the same range
    # and ATR evidence as selected rows, otherwise LLM may pass a structure stop
    # that V4 later rejects at submit time.
    for row in watch_scan_rows:
        enrich_with_skill_market_pack(row, include_summary=False)
    professional_pack = build_professional_market_pack(
        config=config,
        selected_rows=selected_rows,
        sentiment=sentiment,
        symbols=symbols,
    )
    return {
        "schema_version": "llm_signal_evidence_v1",
        "generated_at": now_iso(),
        "collector": {
            "source": "ws_collector_runtime_snapshots",
            "connected": status.get("connected"),
            "quote_connected": status.get("quote_connected"),
            "market_environment": status.get("market_environment"),
            "transport": status.get("transport"),
            "rest_base_url": status.get("rest_base_url"),
            "symbols_count": status.get("symbols_count"),
            "last_message_age_seconds": status.get("last_message_age_seconds"),
            "quote_last_message_age_seconds": status.get("quote_last_message_age_seconds"),
        },
        "market_sentiment": {
            "generated_at": sentiment.get("generated_at"),
            "decision": sentiment.get("decision"),
            "fear_and_greed": sentiment.get("fear_and_greed"),
            "binance_futures_24h": sentiment.get("binance_futures_24h"),
            "v4_symbol_universe_24h": sentiment.get("v4_symbol_universe_24h"),
        } if config.get("allow_internet_context") else {},
        "freshness_guard": freshness_guard,
        "professional_market_pack": professional_pack,
        "skill_market_pack_summary": skill_market_pack_summary,
        "candidate_selection": selection,
        "watch_live_scan": watch_scan_summary,
        "execution_universe_filter": {
            "source": str(V4_EXCHANGE_INFO),
            "mode": "status_TRADING_contract_PERPETUAL",
            "skipped_symbols": sum(execution_skips.values()),
            "skip_reasons": execution_skips,
        },
        "candidates": selected_rows,
        "watch_scan_rows": watch_scan_rows,
    }


def extract_json(text: str) -> dict[str, Any]:
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "parse_error": "no_json", "raw": text[-4000:]}
    try:
        return json.loads(m.group(0))
    except Exception as exc:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "parse_error": str(exc), "raw": text[-4000:]}


def call_ollama(config: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    freshness = evidence.get("freshness_guard") if isinstance(evidence.get("freshness_guard"), dict) else {}
    if freshness.get("action") == "force_skip":
        return {
            "schema_version": "llm_signal_engine_v1",
            "market_bias": "unknown",
            "summary": "collector_or_quote_stale_no_trade",
            "signals": [],
            "no_trade_reasons": [str(x) for x in freshness.get("stale_sources", [])] or ["freshness_guard_force_skip"],
            "needed_telemetry": ["fresh_runtime_data"],
            "_freshness_guard_skip": True,
        }
    model = config.get("model", "gemma4:12b")
    prompt_evidence = compact_evidence_for_prompt(evidence, config)
    prompt_json = json.dumps(prompt_evidence, ensure_ascii=False, separators=(",", ":"))
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": "/no_think\nReturn ONLY valid JSON.\nCompact Evidence JSON:\n" + prompt_json,
            },
        ],
        "stream": False,
        "format": "json",
        "think": bool(config.get("llm_think", False)),
        "keep_alive": config.get("llm_keep_alive", "30m"),
        "options": {
            "temperature": 0.2,
            "num_ctx": int(config.get("llm_num_ctx", 8192)),
            "num_predict": int(config.get("llm_num_predict", 1500)),
        },
    }
    timeout_seconds = int(config.get("llm_timeout_seconds", 160))
    try:
        call_started = time.perf_counter()
        proc = subprocess.run(
            [
                "curl",
                "-sS",
                "--max-time",
                str(max(1, timeout_seconds)),
                config.get("ollama_url", DEFAULT_CONFIG["ollama_url"]),
                "-d",
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            ],
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
        )
        call_elapsed = time.perf_counter() - call_started
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"ollama_timeout_after_{timeout_seconds}s model={model}") from exc
    if proc.returncode != 0:
        raise RuntimeError(f"ollama_call_failed rc={proc.returncode} stderr={proc.stderr[-1000:]}")
    outer = json.loads(proc.stdout)
    message = outer.get("message") or {}
    content = message.get("content") or "{}"
    parsed = extract_json(content)
    effective_done_reason = outer.get("done_reason")
    ollama_latency = {
        "latency_seconds": round(call_elapsed, 3),
        "prompt_chars": len(prompt_json),
        "prompt_candidate_count": len(prompt_evidence.get("candidates") or []),
        "total_duration_ms": round(safe_float(outer.get("total_duration")) / 1_000_000.0, 3) if outer.get("total_duration") is not None else None,
        "load_duration_ms": round(safe_float(outer.get("load_duration")) / 1_000_000.0, 3) if outer.get("load_duration") is not None else None,
        "prompt_eval_count": outer.get("prompt_eval_count"),
        "eval_count": outer.get("eval_count"),
    }
    if parsed.get("parse_error"):
        first_parse_error = str(parsed.get("parse_error"))[:180]
        first_raw_tail = str(parsed.get("raw") or "")[-1000:]
        thinking_tail = str(message.get("thinking") or "")[-1000:]
        retry_meta: dict[str, Any] = {
            "attempted": True,
            "used": False,
            "first_done_reason": outer.get("done_reason"),
            "first_parse_error": first_parse_error,
        }
        try:
            repair_payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": JSON_REPAIR_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": "/no_think\nRepair Input JSON:\n"
                        + json.dumps(
                            {
                                "previous_invalid_raw_tail": first_raw_tail[-1200:],
                                "previous_thinking_tail": thinking_tail[-600:],
                                "first_parse_error": first_parse_error,
                                "compact_evidence": compact_evidence_for_json_repair(evidence),
                            },
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ),
                    },
                ],
                "stream": False,
                "format": "json",
                "think": bool(config.get("llm_think", False)),
                "keep_alive": config.get("llm_keep_alive", "30m"),
                "options": {
                    "temperature": 0.1,
                    "num_ctx": int(config.get("llm_num_ctx", 8192)),
                    "num_predict": max(1800, min(int(config.get("llm_num_predict", 2500)), 4096)),
                },
            }
            retry_proc = subprocess.run(
                [
                    "curl",
                    "-sS",
                    "--max-time",
                    str(max(1, timeout_seconds)),
                    config.get("ollama_url", DEFAULT_CONFIG["ollama_url"]),
                    "-d",
                    json.dumps(repair_payload, ensure_ascii=False, separators=(",", ":")),
                ],
                text=True,
                capture_output=True,
                timeout=timeout_seconds,
            )
            if retry_proc.returncode == 0:
                retry_outer = json.loads(retry_proc.stdout)
                retry_message = retry_outer.get("message") or {}
                retry_parsed = extract_json(retry_message.get("content") or "{}")
                retry_meta["retry_done_reason"] = retry_outer.get("done_reason")
                if retry_parsed.get("parse_error"):
                    retry_meta["retry_parse_error"] = str(retry_parsed.get("parse_error"))[:180]
                    retry_meta["retry_raw_tail"] = str(retry_parsed.get("raw") or "")[-400:]
                else:
                    parsed = retry_parsed
                    effective_done_reason = retry_outer.get("done_reason")
                    retry_meta["used"] = True
                    parsed["_json_repair_retry"] = retry_meta
            else:
                retry_meta["retry_error"] = f"rc={retry_proc.returncode} stderr={retry_proc.stderr[-500:]}"
        except Exception as exc:
            retry_meta["retry_error"] = str(exc)[:500]
        if parsed.get("parse_error"):
            parsed = {
                "schema_version": "llm_signal_engine_v1",
                "market_bias": "unknown",
                "summary": "LLM JSON Ã§Ä±ktÄ±sÄ± geÃ§ersiz veya kesildi; gÃ¼venli no-trade fallback uygulandÄ±.",
                "signals": [],
                "no_trade_reasons": [
                    "llm_json_invalid_no_trade",
                    first_parse_error,
                ],
                "needed_telemetry": ["shorter_or_more_structured_llm_output"],
                "_llm_parse_degraded": True,
                "_raw_tail": first_raw_tail,
                "_thinking_tail": thinking_tail,
                "_thinking_present": bool(message.get("thinking")),
                "_json_repair_retry": retry_meta,
            }
    parsed["_raw_model"] = model
    parsed["_ollama_done_reason"] = effective_done_reason
    parsed["_ollama_latency"] = ollama_latency
    if llm_has_empty_opportunity_decision(parsed):
        parsed = repair_empty_opportunity_decision(
            config=config,
            evidence=evidence,
            model=model,
            timeout_seconds=timeout_seconds,
            parsed=parsed,
        )
        parsed["_raw_model"] = model
        parsed["_ollama_done_reason"] = parsed.get("_ollama_done_reason") or effective_done_reason
    if SKILL_LAYER_AVAILABLE and skill_decision_schema_validator_run is not None:
        schema_check = skill_decision_schema_validator_run({"payload": parsed})
        parsed["_schema_validation"] = {
            "ok": bool(schema_check.get("ok")) if isinstance(schema_check, dict) else False,
            "errors": list(schema_check.get("errors") or []) if isinstance(schema_check, dict) else ["validator_unavailable"],
            "warnings": list(schema_check.get("warnings") or []) if isinstance(schema_check, dict) else [],
        }
        if not skill_result_ok(schema_check):
            parsed = {
                "schema_version": "llm_signal_engine_v1",
                "market_bias": "unknown",
                "summary": "llm_schema_invalid_no_trade_fallback",
                "signals": [],
                "no_trade_reasons": ["llm_schema_invalid_no_trade"],
                "needed_telemetry": ["schema_bound_model_output"],
                "_schema_validation": {
                    "ok": False,
                    "errors": list(schema_check.get("errors") or []) if isinstance(schema_check, dict) else ["validator_unavailable"],
                    "warnings": list(schema_check.get("warnings") or []) if isinstance(schema_check, dict) else [],
                },
                "_raw_model": model,
                "_ollama_done_reason": outer.get("done_reason"),
            }
    return parsed


def validate_signals(llm: dict[str, Any], evidence: dict[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    market_rows = [
        c for c in ((evidence.get("candidates") or []) + (evidence.get("watch_scan_rows") or []))
        if isinstance(c, dict)
    ]
    allowed = {(c["symbol"], c["timeframe"]) for c in market_rows if c.get("symbol") and c.get("timeframe")}
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for c in market_rows:
        key = (str(c.get("symbol") or ""), str(c.get("timeframe") or ""))
        if key[0] and key[1] and key not in by_key:
            by_key[key] = c
    committee_cfg = config.get("trade_committee") if isinstance(config.get("trade_committee"), dict) else {}
    memory = evidence.get("decision_memory") if isinstance(evidence.get("decision_memory"), dict) else {}
    min_confidence = safe_float(committee_cfg.get("min_confidence_for_trade"), 0.0) if committee_cfg.get("enabled", True) else 0.0
    soft_strategy_contracts = strategy_contracts_are_soft(config)
    tradeable_tfs = {str(x) for x in (config.get("tradeable_timeframes") or [])}
    rejections: list[dict[str, Any]] = []
    llm["_validation_rejections"] = rejections

    def reject(reason: str, row: dict[str, Any], market: dict[str, Any] | None = None, extra: dict[str, Any] | None = None) -> None:
        if len(rejections) >= 20:
            return
        item = {
            "reason": reason,
            "symbol": str(row.get("symbol", "")).upper(),
            "timeframe": str(row.get("timeframe", "")),
            "side": str(row.get("side", "")).lower(),
            "entry": row.get("entry"),
            "stop": row.get("stop"),
            "tp1": row.get("tp1"),
            "tp2": row.get("tp2"),
        }
        if market:
            item.update({
                "formation_timing_state": market.get("formation_timing_state"),
                "formation_entry_side": market.get("formation_entry_side"),
                "exhaustion_reversal_direction": market.get("exhaustion_reversal_direction"),
                "same_direction_chase_allowed": market.get("same_direction_chase_allowed"),
                "same_direction_chase_blocked_side": market.get("same_direction_chase_blocked_side"),
                "current_bar_volume_ratio": market.get("current_bar_volume_ratio"),
                "rank_score": market.get("rank_score"),
            })
        if extra:
            item.update(extra)
        rejections.append(item)

    out = []
    for row in (llm.get("signals") or [])[: int(config.get("max_llm_signals", 6))]:
        symbol = str(row.get("symbol", "")).upper()
        tf = str(row.get("timeframe", ""))
        side = str(row.get("side", "")).lower()
        if (symbol, tf) not in allowed or side not in ("long", "short"):
            reject("symbol_timeframe_or_side_not_allowed", row)
            continue
        if tradeable_tfs and tf not in tradeable_tfs:
            reject("timeframe_context_only_not_tradeable", row)
            continue
        market = by_key[(symbol, tf)]
        entry = safe_float(row.get("entry")) or safe_float(market.get("last"))
        stop = safe_float(row.get("stop"))
        tp1 = safe_float(row.get("tp1"))
        tp2 = safe_float(row.get("tp2"))
        if not entry or not stop or not tp1 or not tp2:
            reject("missing_entry_stop_or_tp", row, market)
            continue
        if side == "long" and not (stop < entry < tp1 < tp2):
            reject("invalid_long_price_order", row, market, {"normalized_entry": entry, "normalized_stop": stop, "normalized_tp1": tp1, "normalized_tp2": tp2})
            continue
        if side == "short" and not (stop > entry > tp1 > tp2):
            reject("invalid_short_price_order", row, market, {"normalized_entry": entry, "normalized_stop": stop, "normalized_tp1": tp1, "normalized_tp2": tp2})
            continue
        confidence = max(0.0, min(1.0, safe_float(row.get("confidence"))))
        if confidence < min_confidence:
            reject("confidence_below_minimum", row, market, {"confidence": confidence, "min_confidence": min_confidence})
            continue
        formation_state = str(market.get("formation_timing_state") or "")
        formation_side = str(market.get("formation_entry_side") or "")
        reversal_side = str(market.get("exhaustion_reversal_direction") or "")
        entry_style = str(row.get("entry_style") or "").lower()
        chase_blocked_side = str(market.get("same_direction_chase_blocked_side") or "")
        chase_allowed = bool(market.get("same_direction_chase_allowed", True))
        current_volume = safe_float(market.get("current_bar_volume_ratio"))
        volume = max(current_volume, safe_float(market.get("volume_ratio")))
        min_late_continuation_volume = timeframe_value(
            config.get("late_extension_continuation_min_volume_by_timeframe"),
            tf,
            3.0 if tf == "15m" else 2.5 if tf == "1h" else 2.0 if tf == "4h" else 3.0,
        )
        late_extension_continuation_override = bool(
            formation_state == "late_extension"
            and side == formation_side
            and chase_allowed
            and chase_blocked_side != side
            and reversal_side != side
            and entry_style in {"", "market", "breakout"}
            and volume >= min_late_continuation_volume
        )
        if formation_state == "early_formation" and formation_side in {"long", "short"} and side != formation_side:
            reject("early_formation_side_mismatch", row, market)
            continue
        if formation_state == "late_extension" and reversal_side != side and entry_style in {"", "market", "breakout"} and not late_extension_continuation_override:
            reject("late_extension_requires_reversal_or_pullback", row, market, {
                "entry_style": entry_style,
                "same_direction_chase_allowed": chase_allowed,
                "same_direction_chase_blocked_side": chase_blocked_side,
                "current_bar_volume_ratio": current_volume,
                "volume_ratio_effective": volume,
                "min_late_continuation_volume": min_late_continuation_volume,
            })
            continue
        if late_extension_continuation_override:
            row["late_extension_continuation_override"] = {
                "schema_version": "llm_late_extension_continuation_override_v1",
                "reason": "same_direction_continuation_chase_allowed_with_volume",
                "formation_timing_state": formation_state,
                "formation_entry_side": formation_side,
                "same_direction_chase_allowed": chase_allowed,
                "current_bar_volume_ratio": round(current_volume, 6),
                "volume_ratio_effective": round(volume, 6),
                "min_late_continuation_volume": round(min_late_continuation_volume, 6),
            }
        pullback_entry_adjustment: dict[str, Any] | None = None
        if entry_style == "pullback":
            cfg = config.get("reaction_risk_entry") if isinstance(config.get("reaction_risk_entry"), dict) else {}
            retest_pct = safe_float(cfg.get("retest_pct"), 0.35)
            old_entry = entry
            last = safe_float(market.get("last"), entry)
            if last > 0:
                if side == "long" and entry >= last:
                    entry = last * (1.0 - retest_pct / 100.0)
                    row["entry"] = entry
                elif side == "short" and entry <= last:
                    entry = last * (1.0 + retest_pct / 100.0)
                    row["entry"] = entry
                if old_entry != entry:
                    pullback_entry_adjustment = {
                        "schema_version": "pullback_entry_marketability_adjustment_v1",
                        "reason": "pullback_limit_was_marketable",
                        "old_entry": round(old_entry, 10),
                        "new_entry": round(entry, 10),
                        "last": round(last, 10),
                        "side": side,
                        "retest_pct": retest_pct,
                        "formation_timing_state": formation_state,
                    }
            if side == "long" and not (stop < entry < tp1 < tp2):
                reject("pullback_entry_adjustment_invalid_long_geometry", row, market, {"old_entry": old_entry, "adjusted_entry": entry, "last": last})
                continue
            if side == "short" and not (stop > entry > tp1 > tp2):
                reject("pullback_entry_adjustment_invalid_short_geometry", row, market, {"old_entry": old_entry, "adjusted_entry": entry, "last": last})
                continue
        reaction_risk = tf == "15m" and not chase_allowed and chase_blocked_side == side and reversal_side != side
        reaction_entry_adjustment: dict[str, Any] | None = None
        reversal_target_adjustment: dict[str, Any] | None = None
        if reaction_risk:
            cfg = config.get("reaction_risk_entry") if isinstance(config.get("reaction_risk_entry"), dict) else {}
            retest_pct = safe_float(cfg.get("retest_pct"), 0.35)
            stop_buffer_pct = safe_float(cfg.get("stop_buffer_pct"), 0.12)
            old_entry = entry
            last = safe_float(market.get("last"), entry)
            ema7 = safe_float(market.get("ema7"))
            if side == "short":
                candidate = max(entry, last * (1.0 + retest_pct / 100.0))
                if ema7 > 0:
                    candidate = max(candidate, ema7)
                max_entry = stop * (1.0 - stop_buffer_pct / 100.0)
                entry = min(candidate, max_entry)
            else:
                candidate = min(entry, last * (1.0 - retest_pct / 100.0))
                if ema7 > 0:
                    candidate = min(candidate, ema7)
                min_entry = stop * (1.0 + stop_buffer_pct / 100.0)
                entry = max(candidate, min_entry)
            if side == "long" and not (stop < entry < tp1 < tp2):
                entry = old_entry
            elif side == "short" and not (stop > entry > tp1 > tp2):
                entry = old_entry
            entry_style = "pullback"
            row["entry_style"] = "pullback"
            row["entry_timing_label"] = "reaction_risk_retest"
            row["entry"] = entry
            reasons = row.get("reason") if isinstance(row.get("reason"), list) else [str(row.get("reason") or "")]
            row["reason"] = reasons + [
                "reaction_risk_retest_entry",
                f"same_direction_extreme:{market.get('overbought_oversold_state')}",
                f"blocked_chase_side:{chase_blocked_side}",
            ]
            reaction_entry_adjustment = {
                "schema_version": "reaction_risk_entry_adjustment_v1",
                "reason": "same_direction_extreme_retest_required",
                "old_entry": round(old_entry, 10),
                "new_entry": round(entry, 10),
                "entry_style": entry_style,
                "retest_pct": retest_pct,
                "stop_buffer_pct": stop_buffer_pct,
                "state": market.get("overbought_oversold_state"),
                "blocked_side": chase_blocked_side,
                "reversal_side": reversal_side,
            }

        volume_check = pullback_current_bar_volume_check(
            market=market,
            config=config,
            entry_style=entry_style,
            formation_state=formation_state,
        )
        if not volume_check.get("ok", True):
            reject(str(volume_check.get("reason") or "pullback_current_bar_volume_below_minimum"), row, market, volume_check)
            continue

        # OPERATION INVARIANT: 15m market continuation must have live candle
        # participation. Pullback and exhaustion-reversal signals are evaluated
        # separately; this blocks weak-volume same-direction chase like AEROUSDT.
        if tf == "15m" and formation_state == "active_continuation" and entry_style in {"", "market", "breakout"}:
            live_volume_ratio = safe_float(market.get("current_bar_volume_ratio"))
            min_live_volume_ratio = timeframe_value(config.get("min_volume_ratio_by_timeframe"), tf, 1.5)
            if live_volume_ratio < min_live_volume_ratio:
                reject("active_continuation_live_volume_below_minimum", row, market, {"live_volume_ratio": live_volume_ratio, "min_live_volume_ratio": min_live_volume_ratio})
                continue

        policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
        min_tp1_r = timeframe_value(policy.get("min_tp1_r_by_timeframe"), tf, 1.0)
        min_tp2_r = timeframe_value(policy.get("min_tp2_r_by_timeframe"), tf, 2.0)
        max_tp1_pct = timeframe_value(policy.get("max_tp1_pct_by_timeframe"), tf, 999.0)
        max_tp2_pct = timeframe_value(policy.get("max_tp2_pct_by_timeframe"), tf, 999.0)
        pre_target_metrics = calc_rr_metrics(side, entry, stop, tp1, tp2)
        reversal_target_eligible = bool(
            reversal_side == side
            and side_conflicts_with_trend(side, str(market.get("trend") or "mixed").lower())
            and entry_style in {"", "market", "breakout", "pullback"}
        )
        if reversal_target_eligible and pre_target_metrics.get("tp2_r", 0.0) + 1e-9 < min_tp2_r:
            risk_abs = abs(entry - stop)
            old_tp1 = tp1
            old_tp2 = tp2
            if side == "long":
                proposed_tp1 = entry + risk_abs * min_tp1_r
                proposed_tp2 = entry + risk_abs * min_tp2_r
            else:
                proposed_tp1 = entry - risk_abs * min_tp1_r
                proposed_tp2 = entry - risk_abs * min_tp2_r
            new_tp1_pct = abs((proposed_tp1 - entry) / entry) * 100.0 if entry else 0.0
            new_tp2_pct = abs((proposed_tp2 - entry) / entry) * 100.0 if entry else 0.0
            valid_geometry = (
                (side == "long" and stop < entry < proposed_tp1 < proposed_tp2)
                or (side == "short" and stop > entry > proposed_tp1 > proposed_tp2)
            )
            if valid_geometry and new_tp1_pct <= max_tp1_pct and new_tp2_pct <= max_tp2_pct:
                tp1 = proposed_tp1
                tp2 = proposed_tp2
                row["tp1"] = tp1
                row["tp2"] = tp2
                reversal_target_adjustment = {
                    "schema_version": "llm_reversal_target_adjustment_v1",
                    "reason": "reversal_tp_targets_expanded_to_policy_r",
                    "old_tp1": round(old_tp1, 10),
                    "old_tp2": round(old_tp2, 10),
                    "new_tp1": round(tp1, 10),
                    "new_tp2": round(tp2, 10),
                    "old_tp1_r": round(safe_float(pre_target_metrics.get("tp1_r")), 6),
                    "old_tp2_r": round(safe_float(pre_target_metrics.get("tp2_r")), 6),
                    "new_tp1_r": round(min_tp1_r, 6),
                    "new_tp2_r": round(min_tp2_r, 6),
                    "new_tp1_pct": round(new_tp1_pct, 6),
                    "new_tp2_pct": round(new_tp2_pct, 6),
                    "max_tp1_pct": round(max_tp1_pct, 6),
                    "max_tp2_pct": round(max_tp2_pct, 6),
                }

        structure_stop_contract = build_llm_structure_stop_contract(
            {**row, "entry": entry, "stop": stop, "tp1": tp1, "tp2": tp2, "confidence": confidence},
            market,
            config,
        )
        if structure_stop_contract.get("enabled", True) and structure_stop_contract.get("proof") == "fail":
            if (not soft_strategy_contracts) or is_hard_strategy_contract_failure(str(structure_stop_contract.get("reason") or ""), structure_stop_contract):
                reject("llm_structure_stop_contract_blocked", row, market, {"llm_structure_stop_contract": structure_stop_contract})
                continue
            append_soft_contract_warning(row, "llm_structure_stop_contract", str(structure_stop_contract.get("reason") or "structure_stop_contract_fail"), structure_stop_contract)
        if structure_stop_contract.get("adjusted"):
            stop = safe_float(structure_stop_contract.get("new_stop"), stop)
            tp1 = safe_float(structure_stop_contract.get("new_tp1"), tp1)
            tp2 = safe_float(structure_stop_contract.get("new_tp2"), tp2)
            row["stop"] = stop
            row["tp1"] = tp1
            row["tp2"] = tp2
            if side == "long" and not (stop < entry < tp1 < tp2):
                reject("llm_structure_stop_adjustment_invalid_long_geometry", row, market, {"llm_structure_stop_contract": structure_stop_contract})
                continue
            if side == "short" and not (stop > entry > tp1 > tp2):
                reject("llm_structure_stop_adjustment_invalid_short_geometry", row, market, {"llm_structure_stop_contract": structure_stop_contract})
                continue

        risk_profile = build_signal_risk_profile({**row, "confidence": confidence}, market, memory, config)
        if not risk_profile.get("allow", True):
            risk_reasons = [str(x) for x in (risk_profile.get("reasons") or [])]
            hard_reason = next((r for r in risk_reasons if is_hard_strategy_contract_failure(r, risk_profile)), "")
            if (not soft_strategy_contracts) or hard_reason:
                reject("risk_profile_blocked", row, market, {
                    "risk_profile_reasons": risk_reasons,
                    "risk_metrics": risk_profile.get("metrics") or {},
                    "risk_profile": risk_profile.get("llm_profile_strength_contract"),
                })
                continue
            append_soft_contract_warning(row, "risk_profile", risk_reasons[0] if risk_reasons else "risk_profile_disallow", {
                "risk_profile_reasons": risk_reasons,
                "risk_metrics": risk_profile.get("metrics") or {},
                "llm_profile_strength_contract": risk_profile.get("llm_profile_strength_contract"),
                "expectancy_tier_contract": risk_profile.get("expectancy_tier_contract"),
                "repeat_entry_edge_reset_contract": risk_profile.get("repeat_entry_edge_reset_contract"),
                "operational_research_policy": risk_profile.get("operational_research_policy"),
            })
            risk_profile = {
                **risk_profile,
                "allow": True,
                "soft_strategy_contract_override": True,
                "soft_original_reasons": risk_reasons,
            }
        risk_sizing = build_skill_risk_sizing({**row, "confidence": confidence}, risk_profile)
        trade_memory_summary = None
        if SKILL_LAYER_AVAILABLE and skill_trade_memory_run is not None:
            memory_result = skill_trade_memory_run({"symbol": symbol, "timeframe": tf, "side": side})
            if isinstance(memory_result, dict):
                trade_memory_summary = memory_result.get("result")
        sig = dict(row)
        base_notional = safe_float(config.get("paper_notional_usdt"), 100.0)
        risk_multiplier = safe_float(risk_sizing.get("risk_multiplier"), safe_float(risk_profile.get("notional_multiplier"), 1.0))
        # OPERATION INVARIANT:
        # LLM lab paper trades are evaluated on a fixed 100 USDT notional basis.
        # Risk multipliers remain audit/model evidence, but must not shrink the
        # paper position notional because that makes closed net comparisons drift.
        effective_notional = round(base_notional, 6)
        sig.update({
            "schema_version": "llm_signal_paper_signal_v1",
            "id": f"llm_{int(time.time())}_{symbol}_{tf}_{side}",
            "created_at": now_iso(),
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "entry": entry,
            "stop": stop,
            "tp1": tp1,
            "tp2": tp2,
            "confidence": confidence,
            "market_last": market.get("last"),
            "market_rank_score": market.get("rank_score"),
            "btc_eth_context": market.get("btc_eth_context"),
            "committee_context_version": (evidence.get("professional_market_pack") or {}).get("schema_version"),
            "risk_profile": risk_profile,
            "llm_profile_strength_contract": risk_profile.get("llm_profile_strength_contract"),
            "profile_strength_proof": (risk_profile.get("llm_profile_strength_contract") or {}).get("proof"),
            "profile_strength_reason": (risk_profile.get("llm_profile_strength_contract") or {}).get("reason"),
            "expectancy_tier_contract": risk_profile.get("expectancy_tier_contract"),
            "expectancy_tier": risk_profile.get("expectancy_tier"),
            "repeat_entry_edge_reset_contract": risk_profile.get("repeat_entry_edge_reset_contract"),
            "llm_structure_stop_contract": structure_stop_contract,
            "soft_contract_warnings": row.get("soft_contract_warnings") or [],
            "validator_contract_mode": {
                "schema_version": "llm_validator_contract_mode_v1",
                "strategy_contracts": "telemetry_only" if soft_strategy_contracts else "hard_block",
                "hard_blocks": ["invalid_price_geometry", "missing_price", "source_authority", "stale", "unsupported_symbol_timeframe_side", "trend_conflict_no_override", "tp1_r_lt_policy_floor"],
            },
            "structure_stop_proof": structure_stop_contract.get("proof"),
            "structure_stop_reason": structure_stop_contract.get("reason"),
            "risk_sizing": risk_sizing,
            "trade_memory_summary": trade_memory_summary,
            "overbought_oversold_state": market.get("overbought_oversold_state"),
            "same_direction_chase_allowed": market.get("same_direction_chase_allowed"),
            "same_direction_chase_blocked_side": market.get("same_direction_chase_blocked_side"),
            "reversal_candidate_side": market.get("reversal_candidate_side"),
            "extreme_chase_guard_reasons": market.get("extreme_chase_guard_reasons"),
            "reaction_risk_entry_adjustment": reaction_entry_adjustment,
            "pullback_entry_adjustment": pullback_entry_adjustment,
            "reversal_target_adjustment": reversal_target_adjustment,
            "base_notional_usdt": base_notional,
            "effective_notional_usdt": effective_notional,
            "partial_tp1_pct": safe_float(risk_profile.get("partial_tp1_pct"), 0.5),
            "writes_to_live_system": False,
        })
        if SKILL_LAYER_AVAILABLE and skill_tool_result_auditor_run is not None:
            audit = skill_tool_result_auditor_run({"decision": sig, "market_pack": market.get("skill_market_pack") or {}})
            sig["tool_result_audit"] = audit
            if isinstance(audit, dict) and not audit.get("ok", False):
                audit_result = audit.get("result") if isinstance(audit.get("result"), dict) else {}
                audit_reason = ",".join(str(x) for x in (audit_result.get("contradictions") or audit.get("warnings") or [])) or "tool_result_audit_failed"
                if (not soft_strategy_contracts) or is_hard_strategy_contract_failure(audit_reason, audit):
                    reject("tool_result_audit_failed", row, market, {"audit": audit})
                    continue
                append_soft_contract_warning(sig, "tool_result_auditor", audit_reason, audit)
        out.append(sig)
    return out


def record_reversal_retest_watch(llm: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    cfg = config.get("reversal_retest_watch") if isinstance(config.get("reversal_retest_watch"), dict) else {}
    if cfg.get("enabled", True) is False:
        return {"enabled": False}
    ttl_seconds = int(cfg.get("ttl_seconds", 6 * 3600) or 6 * 3600)
    max_items = int(cfg.get("max_items", 80) or 80)
    now = now_iso()
    now_ts = time.time()
    state = read_json(REVERSAL_RETEST_WATCH, {"schema_version": "llm_reversal_retest_watch_v1", "items": []})
    items_by_key: dict[str, dict[str, Any]] = {}
    for item in state.get("items") or []:
        if not isinstance(item, dict):
            continue
        raw_updated_at = str(item.get("updated_at") or item.get("created_at") or "")
        try:
            updated_at = datetime.fromisoformat(raw_updated_at.replace("Z", "+00:00"))
            if now_ts - updated_at.timestamp() > ttl_seconds:
                continue
        except Exception:
            pass
        key = str(item.get("key") or "")
        if key:
            items_by_key[key] = item

    added = 0
    updated = 0
    for rej in llm.get("_validation_rejections") or []:
        reason = str(rej.get("reason") or "")
        if not isinstance(rej, dict) or reason not in {"risk_profile_blocked", "llm_structure_stop_contract_blocked"}:
            continue
        risk_profile = rej.get("risk_profile") if isinstance(rej.get("risk_profile"), dict) else {}
        structure_contract = rej.get("llm_structure_stop_contract") if isinstance(rej.get("llm_structure_stop_contract"), dict) else {}
        favorable = {str(x) for x in (risk_profile.get("favorable_evidence") or [])}
        context = risk_profile.get("context") if isinstance(risk_profile.get("context"), dict) else {}
        side = str(rej.get("side") or "").lower()
        reversal_side = str(context.get("exhaustion_reversal_direction") or rej.get("exhaustion_reversal_direction") or "").lower()
        if "exhaustion_reversal_aligned" not in favorable and reversal_side != side:
            continue
        metrics = risk_profile.get("metrics") if isinstance(risk_profile.get("metrics"), dict) else {}
        tf = str(rej.get("timeframe") or "")
        risk_policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
        min_tp2_r = safe_float(metrics.get("min_tp2_r"), timeframe_value(risk_policy.get("min_tp2_r_by_timeframe"), tf, 2.0))
        if structure_contract:
            contract_metrics = structure_contract.get("metrics") if isinstance(structure_contract.get("metrics"), dict) else {}
            min_tp2_r = safe_float(contract_metrics.get("min_tp2_r_after_adjust"), min_tp2_r)
            metrics = {
                **metrics,
                "risk_pct": metrics.get("risk_pct", contract_metrics.get("old_risk_pct")),
                "tp1_r": metrics.get("tp1_r", contract_metrics.get("old_tp1_r")),
                "tp2_r": metrics.get("tp2_r", contract_metrics.get("old_tp2_r")),
            }
        entry = safe_float(rej.get("entry"))
        stop = safe_float(rej.get("stop"))
        tp2 = safe_float(rej.get("tp2"))
        if entry <= 0 or stop <= 0 or tp2 <= 0 or min_tp2_r <= 0:
            continue
        required_entry = 0.0
        if side == "short" and stop > entry > tp2:
            required_entry = (min_tp2_r * stop + tp2) / (1.0 + min_tp2_r)
        elif side == "long" and stop < entry < tp2:
            required_entry = (tp2 + min_tp2_r * stop) / (1.0 + min_tp2_r)
        if required_entry <= 0:
            continue
        key = f"{str(rej.get('symbol') or '').upper()}|{tf}|{side}"
        old = items_by_key.get(key)
        item = {
            "schema_version": "llm_reversal_retest_watch_item_v1",
            "key": key,
            "symbol": str(rej.get("symbol") or "").upper(),
            "timeframe": tf,
            "side": side,
            "created_at": old.get("created_at") if old else now,
            "updated_at": now,
            "source": "validation_rejection_retest_required",
            "reason": "exhaustion_reversal_rr_invalid_wait_retest",
            "source_rejection_reason": reason,
            "entry_seen": round(entry, 10),
            "stop": round(stop, 10),
            "tp2": round(tp2, 10),
            "required_retest_entry_for_min_tp2_r": round(required_entry, 10),
            "min_tp2_r": round(min_tp2_r, 6),
            "risk_metrics": {
                "risk_pct": metrics.get("risk_pct"),
                "tp1_r": metrics.get("tp1_r"),
                "tp2_r": metrics.get("tp2_r"),
                "trend": context.get("trend"),
                "formation_timing_state": context.get("formation_timing_state"),
                "overbought_oversold_state": context.get("overbought_oversold_state"),
                "current_bar_volume_ratio": metrics.get("live_volume_ratio"),
                "distance_ema25_pct": metrics.get("distance_ema25_pct"),
            },
            "validation_reasons": rej.get("risk_profile_reasons") or [],
        }
        if old:
            updated += 1
        else:
            added += 1
        items_by_key[key] = item

    items = sorted(items_by_key.values(), key=lambda x: str(x.get("updated_at") or ""), reverse=True)[:max_items]
    payload = {
        "schema_version": "llm_reversal_retest_watch_v1",
        "updated_at": now,
        "ttl_seconds": ttl_seconds,
        "count": len(items),
        "added": added,
        "updated": updated,
        "items": items,
    }
    write_json(REVERSAL_RETEST_WATCH, payload)
    return {k: payload[k] for k in ("updated_at", "ttl_seconds", "count", "added", "updated")}


def summarize_validated_signals(source: str, signals: list[dict[str, Any]], fallback: str = "") -> str:
    if not signals:
        return fallback or f"{source} produced 0 valid signal(s)"
    by_style: dict[str, int] = {}
    by_tf: dict[str, int] = {}
    for sig in signals:
        style = str(sig.get("entry_style") or "unknown").lower()
        tf = str(sig.get("timeframe") or "unknown")
        by_style[style] = by_style.get(style, 0) + 1
        by_tf[tf] = by_tf.get(tf, 0) + 1
    style_text = ",".join(f"{k}:{v}" for k, v in sorted(by_style.items()))
    tf_text = ",".join(f"{k}:{v}" for k, v in sorted(by_tf.items()))
    return f"{source} produced {len(signals)} valid signal(s) [{style_text}] [{tf_text}]"


def should_probe_reversal_break(validated: list[dict[str, Any]]) -> bool:
    if not validated:
        return True
    for sig in validated:
        style = str(sig.get("entry_style") or "").lower()
        reasons = " ".join(str(x).lower() for x in (sig.get("reason") or []))
        timing = str(sig.get("entry_timing_label") or "").lower()
        if (
            style == "pullback"
            or "late_extension" in reasons
            or "rsi_market_chase_risk" in reasons
            or "watch_candidate_trigger" in reasons
            or timing in {"reaction_risk_retest", "watch_candidate_trigger"}
        ):
            return True
    return False


def relative_strength_interpretation(row: dict[str, Any]) -> str:
    strength = row.get("skill_relative_strength")
    if isinstance(strength, dict):
        return str(strength.get("interpretation") or "").lower()
    pack = row.get("skill_market_pack")
    if isinstance(pack, dict):
        nested = pack.get("relative_strength")
        if isinstance(nested, dict):
            return str(nested.get("interpretation") or "").lower()
    return ""


def choose_exploration_side(row: dict[str, Any], config: dict[str, Any]) -> tuple[str | None, str]:
    cfg = config.get("lab_exploration_fallback") if isinstance(config.get("lab_exploration_fallback"), dict) else {}
    reversal_side = str(row.get("exhaustion_reversal_direction") or "")
    if reversal_side in {"long", "short"}:
        return reversal_side, f"exhaustion_reversal_{reversal_side}"
    impulse_side = str(row.get("opening_impulse_direction") or "")
    if impulse_side in {"long", "short"}:
        return impulse_side, f"opening_impulse_{impulse_side}"
    trend = str(row.get("trend") or "").lower()
    rs = relative_strength_interpretation(row)
    rsi = safe_float(row.get("rsi14"), 50.0)
    max_rsi_long = safe_float(cfg.get("max_rsi_long"), 78.0)
    min_rsi_short = safe_float(cfg.get("min_rsi_short"), 24.0)
    if trend == "bull" and rs == "positive":
        if rsi <= max_rsi_long:
            return "long", "trend_bull_relative_strength_positive"
        return None, f"long_rsi_too_hot_{round(rsi, 2)}"
    if trend == "bear" and rs == "negative":
        if rsi >= min_rsi_short:
            return "short", "trend_bear_relative_strength_negative"
        return None, f"short_rsi_too_oversold_{round(rsi, 2)}"
    return None, f"no_directional_alignment_trend={trend}_rs={rs or 'unknown'}"


WATCH_OPPORTUNITY_TERMS = (
    "fÄ±rsat",
    "firsat",
    "potansiyel",
    "aday",
    "dÃ¶nÃ¼ÅŸ",
    "donus",
    "reversal",
    "toparlanma",
    "gÃ¼Ã§lÃ¼",
    "guclu",
    "strong",
    "impulse",
)


def infer_watch_side(row: dict[str, Any]) -> tuple[str | None, str]:
    for key, reason in (
        ("exhaustion_reversal_direction", "exhaustion_reversal"),
        ("formation_entry_side", "formation_entry"),
    ):
        side = str(row.get(key) or "").lower()
        if side in {"long", "short"}:
            return side, reason
    impulse = str(row.get("opening_impulse_direction") or "").lower()
    if impulse in {"up", "long"}:
        return "long", "opening_impulse_up"
    if impulse in {"down", "short"}:
        return "short", "opening_impulse_down"
    trend = str(row.get("trend") or "").lower()
    rsi = safe_float(row.get("rsi14"), 50.0)
    if rsi <= 30.0:
        return "long", "oversold_reversal_watch"
    if rsi >= 70.0:
        return "short", "overbought_reversal_watch"
    if trend == "bull":
        return "long", "trend_bull_watch"
    if trend == "bear":
        return "short", "trend_bear_watch"
    return None, "no_watch_side"


def build_cold_start_watch_rehydrate(
    state: dict[str, Any],
    evidence: dict[str, Any],
    config: dict[str, Any],
    now: str,
    tnow: float,
    event_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cfg = config.get("watch_candidate_trigger") if isinstance(config.get("watch_candidate_trigger"), dict) else {}
    cold_cfg = cfg.get("cold_start_rehydrate") if isinstance(cfg.get("cold_start_rehydrate"), dict) else {}
    telemetry: dict[str, Any] = {
        "enabled": bool(cold_cfg.get("enabled", True)),
        "detected": False,
        "reason": "disabled",
        "gap_seconds": 0.0,
        "history_pairs": 0,
        "fresh_matches": 0,
        "rehydrated_count": 0,
        "anchor_policy": "fresh_current_price_no_immediate_trigger",
    }
    if not telemetry["enabled"]:
        return [], telemetry
    updated_at = str(state.get("updated_at") or "")
    try:
        updated_ts = datetime.fromisoformat(updated_at.replace("Z", "+00:00")).timestamp()
    except Exception:
        telemetry["reason"] = "no_previous_watch_timestamp"
        return [], telemetry
    gap_seconds = max(0.0, tnow - updated_ts)
    telemetry["gap_seconds"] = round(gap_seconds, 3)
    min_gap_seconds = max(60.0, safe_float(cold_cfg.get("min_gap_seconds"), 1800.0))
    if gap_seconds < min_gap_seconds:
        telemetry["reason"] = "watch_state_is_warm"
        return [], telemetry

    telemetry["detected"] = True
    telemetry["reason"] = "watch_state_gap_revalidated"
    tradeable_tfs = {str(value) for value in (config.get("tradeable_timeframes") or ["1h", "4h"])}
    history_pairs: dict[tuple[str, str], dict[str, Any]] = {}
    for report in event_rows:
        generated_at = report.get("generated_at")
        for signal_row in report.get("signals") or []:
            if not isinstance(signal_row, dict):
                continue
            symbol = str(signal_row.get("symbol") or "").upper()
            timeframe = str(signal_row.get("timeframe") or "")
            if symbol and timeframe in tradeable_tfs:
                history_pairs[(symbol, timeframe)] = {
                    "last_seen_at": generated_at,
                    "history_source": "signal",
                }
        skill_layer = report.get("skill_layer") if isinstance(report.get("skill_layer"), dict) else {}
        market_pairs = report.get("market_pairs")
        if not isinstance(market_pairs, list):
            market_pairs = skill_layer.get("market_pack_summary") or []
        for summary_row in market_pairs:
            if not isinstance(summary_row, dict):
                continue
            symbol = str(summary_row.get("symbol") or "").upper()
            timeframe = str(summary_row.get("timeframe") or "")
            if symbol and timeframe in tradeable_tfs and (symbol, timeframe) not in history_pairs:
                history_pairs[(symbol, timeframe)] = {
                    "last_seen_at": generated_at,
                    "history_source": "market_pack",
                }
    telemetry["history_pairs"] = len(history_pairs)

    fresh_rows: dict[tuple[str, str], dict[str, Any]] = {}
    for row in watch_trigger_evidence_rows(evidence):
        symbol = str(row.get("symbol") or "").upper()
        timeframe = str(row.get("timeframe") or "")
        if symbol and timeframe in tradeable_tfs:
            fresh_rows.setdefault((symbol, timeframe), row)

    max_items = max(1, int(safe_float(cold_cfg.get("max_items"), 30)))
    ranked: list[tuple[float, dict[str, Any]]] = []
    for pair, history in history_pairs.items():
        row = fresh_rows.get(pair)
        if not row:
            continue
        side, side_reason = infer_watch_side(row)
        last = safe_float(row.get("last"))
        if side not in {"long", "short"} or last <= 0:
            continue
        symbol, timeframe = pair
        item = {
            "schema_version": "llm_watch_candidate_v1",
            "key": f"{symbol}|{timeframe}|{side}",
            "symbol": symbol,
            "timeframe": timeframe,
            "side": side,
            "side_reason": side_reason,
            "first_seen_at": now,
            "updated_at": now,
            "first_price": last,
            "last": last,
            "rank_score": safe_float(row.get("rank_score")),
            "current_bar_open_move_pct": row.get("current_bar_open_move_pct"),
            "current_bar_volume_ratio": row.get("current_bar_volume_ratio"),
            "volume_ratio": row.get("volume_ratio"),
            "rsi14": row.get("rsi14"),
            "trend": row.get("trend"),
            "source": "cold_start_rehydrate",
            "cold_start_rehydrate": {
                "source_gap_seconds": round(gap_seconds, 3),
                "source_last_seen_at": history.get("last_seen_at"),
                "history_source": history.get("history_source"),
                "revalidated_at": now,
                "anchor_policy": "fresh_current_price_no_immediate_trigger",
            },
        }
        rank = safe_float(row.get("rank_score"))
        ranked.append((rank, item))
    ranked.sort(key=lambda value: value[0], reverse=True)
    items = [item for _, item in ranked[:max_items]]
    telemetry["fresh_matches"] = len(ranked)
    telemetry["rehydrated_count"] = len(items)
    return items, telemetry


def update_llm_watch_candidates(llm: dict[str, Any], evidence: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    cfg = config.get("watch_candidate_trigger") if isinstance(config.get("watch_candidate_trigger"), dict) else {}
    enabled = bool(cfg.get("enabled", True))
    now = now_iso()
    state = read_json(WATCH_CANDIDATES, {"schema_version": "llm_watch_candidates_v1", "items": []})
    old_items = [x for x in (state.get("items") or []) if isinstance(x, dict)]
    missed_state = load_missed_entry_watch(config)
    missed_items = [x for x in (missed_state.get("items") or []) if isinstance(x, dict)]
    reversal_state = read_json(REVERSAL_RETEST_WATCH, {"schema_version": "llm_reversal_retest_watch_v1", "items": []})
    reversal_items = [x for x in (reversal_state.get("items") or []) if isinstance(x, dict)]
    ttl_seconds = int(safe_float(cfg.get("ttl_seconds"), 24 * 3600))
    max_items = int(safe_float(cfg.get("max_items", 80)))
    tnow = time.time()

    def age_ok(item: dict[str, Any]) -> bool:
        try:
            ts = datetime.fromisoformat(str(item.get("first_seen_at")).replace("Z", "+00:00")).timestamp()
            return (tnow - ts) <= ttl_seconds
        except Exception:
            return False

    cold_cfg = cfg.get("cold_start_rehydrate") if isinstance(cfg.get("cold_start_rehydrate"), dict) else {}
    event_limit = max(1, int(safe_float(cold_cfg.get("event_tail_limit"), 800)))
    event_rows: list[dict[str, Any]] = []
    try:
        state_updated_ts = datetime.fromisoformat(str(state.get("updated_at") or "").replace("Z", "+00:00")).timestamp()
        state_gap_seconds = max(0.0, tnow - state_updated_ts)
    except Exception:
        state_gap_seconds = 0.0
    min_cold_gap = max(60.0, safe_float(cold_cfg.get("min_gap_seconds"), 1800.0))
    if bool(cold_cfg.get("enabled", True)) and state_gap_seconds >= min_cold_gap:
        event_source = SIGNAL_FUNNEL_EVENTS if SIGNAL_FUNNEL_EVENTS.exists() else SIGNAL_EVENTS
        event_rows = read_jsonl(event_source, event_limit)
    rehydrated_items, cold_start_telemetry = build_cold_start_watch_rehydrate(
        state,
        evidence,
        config,
        now,
        tnow,
        event_rows,
    )
    if cold_start_telemetry.get("detected"):
        items_by_key = {str(x.get("key")): x for x in rehydrated_items if x.get("key")}
    else:
        items_by_key = {
            str(x.get("key")): x for x in old_items if x.get("key") and age_ok(x)
        }
    rows_by_symbol_tf: dict[tuple[str, str], dict[str, Any]] = {}
    for row in watch_trigger_evidence_rows(evidence):
        symbol = str(row.get("symbol") or "").upper()
        tf = str(row.get("timeframe") or "")
        if symbol and tf:
            rows_by_symbol_tf.setdefault((symbol, tf), row)
    for missed in missed_items:
        key = str(missed.get("key") or "")
        if not key:
            continue
        item = items_by_key.get(key) or {
            "schema_version": "llm_watch_candidate_v1",
            "key": key,
            "symbol": missed.get("symbol"),
            "timeframe": missed.get("timeframe"),
            "side": missed.get("side"),
            "first_seen_at": missed.get("first_seen_at") or missed.get("canceled_at") or now,
            "first_price": safe_float(missed.get("first_price")) or safe_float(missed.get("entry")) or safe_float(missed.get("last")),
        }
        item.update({
            "updated_at": now,
            "last": safe_float(missed.get("last")) or safe_float(item.get("last")) or safe_float(item.get("first_price")),
            "source": "missed_entry_watch",
            "source_missed_entry": {
                "outcome": missed.get("outcome"),
                "position_id": missed.get("position_id"),
                "client_order_id": missed.get("v4_entry_client_id"),
                "entry_style": missed.get("entry_style"),
                "follow_up_policy": missed.get("follow_up_policy"),
            },
        })
        items_by_key[key] = item
    for reversal in reversal_items:
        key = str(reversal.get("key") or "")
        symbol = str(reversal.get("symbol") or "").upper()
        tf = str(reversal.get("timeframe") or "")
        side = str(reversal.get("side") or "").lower()
        required_retest = safe_float(reversal.get("required_retest_entry_for_min_tp2_r"))
        if not key or not symbol or tf not in {"15m", "1h", "4h"} or side not in {"long", "short"} or required_retest <= 0:
            continue
        item = items_by_key.get(key) or {
            "schema_version": "llm_watch_candidate_v1",
            "key": key,
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "first_seen_at": reversal.get("created_at") or now,
            # Anchor retest watches at the tradeable retest price, not at the rejected chase entry.
            "first_price": required_retest,
        }
        row = rows_by_symbol_tf.get((symbol, tf)) or {}
        live_last = first_positive_float(row.get("last"), item.get("last"), reversal.get("entry_seen"), required_retest)
        live_high = first_positive_float(row.get("live_high"), row.get("current_bar_high"), live_last)
        live_low = first_positive_float(row.get("live_low"), row.get("current_bar_low"), live_last)
        retest_touched = bool(item.get("retest_touched"))
        if side == "long" and live_low > 0 and live_low <= required_retest:
            retest_touched = True
        elif side == "short" and live_high > 0 and live_high >= required_retest:
            retest_touched = True
        item.update({
            "updated_at": now,
            "last": live_last,
            "source": "reversal_retest_watch",
            "side_reason": "exhaustion_reversal_retest_required",
            "first_price": required_retest,
            "source_reversal_retest": {
                "source_rejection_reason": reversal.get("source_rejection_reason"),
                "entry_seen": reversal.get("entry_seen"),
                "required_retest_entry_for_min_tp2_r": required_retest,
                "min_tp2_r": reversal.get("min_tp2_r"),
                "risk_metrics": reversal.get("risk_metrics"),
            },
            "required_retest_entry_for_min_tp2_r": required_retest,
            "retest_touched": retest_touched,
        })
        items_by_key[key] = item
    summary_text = (str(llm.get("summary") or "") + " " + " ".join(str(x) for x in (llm.get("no_trade_reasons") or []))).lower()
    candidates = [c for c in (evidence.get("candidates") or []) if isinstance(c, dict)]
    min_rank = safe_float(cfg.get("min_rank_score"), 8.0)
    watch_added = []
    for row in candidates:
        symbol = str(row.get("symbol") or "").upper()
        tf = str(row.get("timeframe") or "")
        if not symbol or tf not in {"15m", "1h", "4h"}:
            continue
        side, side_reason = infer_watch_side(row)
        if side not in {"long", "short"}:
            continue
        rank = safe_float(row.get("rank_score"))
        mentioned = symbol.lower() in summary_text and any(term in summary_text for term in WATCH_OPPORTUNITY_TERMS)
        strong_telemetry = rank >= min_rank or safe_float(row.get("current_bar_volume_ratio")) >= 1.5 or safe_float(row.get("volume_ratio")) >= 2.0
        if not mentioned and not strong_telemetry:
            continue
        last = safe_float(row.get("last"))
        if last <= 0:
            continue
        key = f"{symbol}|{tf}|{side}"
        item = items_by_key.get(key) or {
            "schema_version": "llm_watch_candidate_v1",
            "key": key,
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "first_seen_at": now,
            "first_price": last,
        }
        if item.get("key") in items_by_key:
            first_price = safe_float(item.get("first_price"))
            old_side = str(item.get("side") or side).lower()
            side_move = 0.0
            if first_price > 0:
                side_move = ((last - first_price) / first_price) * 100.0 if old_side == "long" else ((first_price - last) / first_price) * 100.0
            age_seconds = 0.0
            try:
                first_ts = datetime.fromisoformat(str(item.get("first_seen_at")).replace("Z", "+00:00")).timestamp()
                age_seconds = max(0.0, time.time() - first_ts)
            except Exception:
                age_seconds = 0.0
            reset_after = timeframe_value(
                cfg.get("anchor_reset_after_seconds_by_timeframe"),
                tf,
                3600.0 if tf == "15m" else 7200.0 if tf == "1h" else 21600.0,
            )
            reset_move = timeframe_value(
                cfg.get("anchor_reset_move_pct_by_timeframe"),
                tf,
                12.0 if tf == "15m" else 16.0 if tf == "1h" else 24.0,
            )
            if (reset_after > 0 and age_seconds >= reset_after) or (reset_move > 0 and abs(side_move) >= reset_move):
                item["previous_anchor"] = {
                    "first_seen_at": item.get("first_seen_at"),
                    "first_price": item.get("first_price"),
                    "side_move_pct": round(side_move, 6),
                    "age_seconds": round(age_seconds, 3),
                    "reason": "watch_anchor_rearmed_after_stale_or_extended_move",
                }
                item["first_seen_at"] = now
                item["first_price"] = last
        item.update({
            "updated_at": now,
            "last": last,
            "rank_score": rank,
            "side_reason": side_reason,
            "formation_timing_state": row.get("formation_timing_state"),
            "formation_entry_side": row.get("formation_entry_side"),
            "exhaustion_reversal_direction": row.get("exhaustion_reversal_direction"),
            "current_bar_open_move_pct": row.get("current_bar_open_move_pct"),
            "current_bar_volume_ratio": row.get("current_bar_volume_ratio"),
            "volume_ratio": row.get("volume_ratio"),
            "rsi14": row.get("rsi14"),
            "trend": row.get("trend"),
            "source_summary": str(llm.get("summary") or "")[:500],
            "source": "llm_no_trade_watch" if not llm.get("signals") else "llm_candidate_watch",
        })
        items_by_key[key] = item
        watch_added.append(key)
    items = sorted(items_by_key.values(), key=lambda x: str(x.get("updated_at") or ""), reverse=True)[:max_items]
    out = {
        "schema_version": "llm_watch_candidates_v1",
        "updated_at": now,
        "enabled": enabled,
        "ttl_seconds": ttl_seconds,
        "items": items,
        "last_added": watch_added[:20],
        "missed_entry_watch": {
            "enabled": missed_state.get("enabled"),
            "items": len(missed_items),
        },
        "cold_start_rehydrate": cold_start_telemetry,
    }
    if enabled:
        write_json(WATCH_CANDIDATES, out)
    return out


def build_watch_trigger_llm(evidence: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    cfg = config.get("watch_candidate_trigger") if isinstance(config.get("watch_candidate_trigger"), dict) else {}
    if cfg.get("enabled", True) is False:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "_watch_candidate_trigger": {"enabled": False}}
    state = read_json(WATCH_CANDIDATES, {"items": []})
    watched = {str(x.get("key")): x for x in (state.get("items") or []) if isinstance(x, dict)}
    if not watched:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "_watch_candidate_trigger": {"enabled": True, "used": False, "reason": "no_watch_candidates"}}
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    retest_pct = safe_float(cfg.get("retest_pct"), 0.35)
    min_move_pct = safe_float(cfg.get("min_move_from_watch_pct"), 1.2)
    min_live_volume = safe_float(cfg.get("min_live_volume_ratio"), 1.2)
    max_signals = max(1, int(safe_float(cfg.get("max_signals"), 2)))
    signals: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    ready_rows: list[tuple[float, dict[str, Any], dict[str, Any]]] = []

    def side_aligned_pct(row: dict[str, Any], side_name: str, keys: tuple[str, ...]) -> float:
        best = 0.0
        for key_name in keys:
            value = safe_float(row.get(key_name))
            if side_name == "long" and value > best:
                best = value
            elif side_name == "short" and -value > best:
                best = -value
        return best

    for row in watch_trigger_evidence_rows(evidence):
        symbol = str(row.get("symbol") or "").upper()
        tf = str(row.get("timeframe") or "")
        side, _ = infer_watch_trigger_side(row)
        key = f"{symbol}|{tf}|{side}"
        watch = watched.get(key)
        if not watch or side not in {"long", "short"}:
            continue
        last = safe_float(row.get("last"))
        first = safe_float(watch.get("first_price"))
        if last <= 0 or first <= 0:
            continue
        required_retest = safe_float(watch.get("required_retest_entry_for_min_tp2_r"))
        if required_retest > 0 and not bool(watch.get("retest_touched")):
            live_high = first_positive_float(row.get("live_high"), row.get("current_bar_high"), last)
            live_low = first_positive_float(row.get("live_low"), row.get("current_bar_low"), last)
            retest_touched_now = bool(
                (side == "long" and live_low > 0 and live_low <= required_retest)
                or (side == "short" and live_high > 0 and live_high >= required_retest)
            )
            if not retest_touched_now:
                rejected.append({
                    "symbol": symbol,
                    "timeframe": tf,
                    "side": side,
                    "reason": "reversal_retest_not_touched",
                    "last": round(last, 10),
                    "required_retest_entry_for_min_tp2_r": round(required_retest, 10),
                    "live_high": round(live_high, 10),
                    "live_low": round(live_low, 10),
                    "source": watch.get("source"),
                })
                continue
        move_pct = ((last - first) / first) * 100.0 if side == "long" else ((first - last) / first) * 100.0
        live_open_move = safe_float(row.get("current_bar_open_move_pct"))
        live_move = safe_float(row.get("current_bar_move_pct"))
        live_impulse_move = side_aligned_pct(row, side, ("current_bar_open_move_pct", "current_bar_move_pct"))
        context_move = side_aligned_pct(row, side, (
            "change_1",
            "change_3",
            "change_6",
            "change_12",
            "change_24",
            "change_24h",
            "pct_change_24h",
            "price_change_percent_24h",
            "priceChangePercent",
        ))
        ema_extension = abs(safe_float(row.get("distance_ema25_pct")))
        effective_move = max(move_pct, live_impulse_move, context_move, ema_extension)
        late_anchor_min_move = timeframe_value(
            cfg.get("watch_late_anchor_min_effective_move_pct_by_timeframe"),
            tf,
            safe_float(cfg.get("watch_late_anchor_min_effective_move_pct"), 6.0),
        )
        late_anchor_min_gap = timeframe_value(
            cfg.get("watch_late_anchor_min_gap_pct_by_timeframe"),
            tf,
            safe_float(cfg.get("watch_late_anchor_min_gap_pct"), 2.0),
        )
        watch_late_anchor = bool(effective_move >= late_anchor_min_move and (effective_move - move_pct) >= late_anchor_min_gap)
        live_volume = safe_float(row.get("current_bar_volume_ratio"))
        volume = max(live_volume, safe_float(row.get("volume_ratio")))
        impulse = str(row.get("opening_impulse_direction") or "").lower()
        formation_state = str(row.get("formation_timing_state") or "")
        impulse_match = bool((side == "long" and impulse in {"long", "up"}) or (side == "short" and impulse in {"short", "down"}))
        state_text = str(row.get("entry_timing_state") or row.get("current_bar_state") or "").lower()
        live_impulse_match = bool(
            impulse_match
            or (side == "long" and state_text in {"live_impulse_up", "early_open_impulse_up"})
            or (side == "short" and state_text in {"live_impulse_down", "early_open_impulse_down"})
        )
        market_start_move_max = timeframe_value(
            cfg.get("market_entry_max_move_from_watch_pct_by_timeframe"),
            tf,
            safe_float(cfg.get("market_entry_max_move_from_watch_pct"), 4.5 if tf == "15m" else 5.25 if tf == "1h" else 6.0),
        )
        market_effective_move_max = timeframe_value(
            cfg.get("market_entry_max_effective_move_pct_by_timeframe"),
            tf,
            market_start_move_max,
        )
        min_live_impulse_move = timeframe_value(
            cfg.get("market_entry_min_live_impulse_move_pct_by_timeframe"),
            tf,
            1.1,
        )
        rsi = safe_float(row.get("rsi14"), 50.0)
        market_long_max_rsi = timeframe_value(cfg.get("market_long_max_rsi_by_timeframe"), tf, 78.0)
        market_short_min_rsi = timeframe_value(cfg.get("market_short_min_rsi_by_timeframe"), tf, 22.0)
        rsi_market_chase_risk = bool((side == "long" and rsi >= market_long_max_rsi) or (side == "short" and rsi <= market_short_min_rsi))
        fresh_live_impulse_start = bool(
            live_impulse_match
            and min_live_impulse_move <= live_impulse_move <= market_start_move_max
            and effective_move <= market_effective_move_max
            and volume >= min_live_volume
            and not watch_late_anchor
            and not rsi_market_chase_risk
            and formation_state in {"early_formation", "active_continuation", "neutral"}
        )
        if (move_pct < min_move_pct or volume < min_live_volume) and not fresh_live_impulse_start:
            rejected.append({
                "symbol": symbol,
                "timeframe": tf,
                "side": side,
                "reason": "trigger_not_ready",
                "move_pct": round(move_pct, 4),
                "effective_move_pct": round(effective_move, 4),
                "context_move_pct": round(context_move, 4),
                "live_impulse_move_pct": round(live_impulse_move, 4),
                "volume": round(volume, 4),
            })
            continue
        max_continuation_move = timeframe_value(
            cfg.get("max_move_from_watch_pct_for_continuation_by_timeframe"),
            tf,
            safe_float(cfg.get("max_move_from_watch_pct_for_continuation"), 5.0),
        )
        extended_move = bool(move_pct > max_continuation_move)
        retest_depth = (
            safe_float(row.get("live_reversal_from_high_pct"))
            if side == "long"
            else safe_float(row.get("live_reversal_from_low_pct"))
        )
        min_extended_retest = timeframe_value(
            cfg.get("min_extended_pullback_retest_pct_by_timeframe"),
            tf,
            safe_float(cfg.get("min_extended_pullback_retest_pct"), 0.75),
        )
        extended_pullback_retest = bool(
            cfg.get("allow_extended_pullback_retest", True)
            and extended_move
            and retest_depth >= min_extended_retest
            and volume >= safe_float(cfg.get("min_extended_pullback_retest_volume"), min_live_volume)
        )
        extended_pullback_quality = extended_pullback_quality_check(
            market=row,
            config=config,
            side=side,
            entry_style="pullback",
            move_from_watch_pct=move_pct,
            retest_depth_pct=retest_depth,
        ) if (extended_move or watch_late_anchor or formation_state == "late_extension") else {"ok": True, "reason": "not_extended_pullback"}
        if (extended_move or watch_late_anchor) and not extended_pullback_retest:
            rejected.append({
                "symbol": symbol,
                "timeframe": tf,
                "side": side,
                "reason": "watch_late_anchor_wait_for_retest_or_reversal" if watch_late_anchor else "extended_followup_wait_for_retest_or_reversal",
                "move_pct": round(move_pct, 4),
                "effective_move_pct": round(effective_move, 4),
                "context_move_pct": round(context_move, 4),
                "live_impulse_move_pct": round(live_impulse_move, 4),
                "ema_extension_pct": round(ema_extension, 4),
                "watch_late_anchor": watch_late_anchor,
                "max_continuation_move_pct": max_continuation_move,
                "retest_depth_pct": round(retest_depth, 4),
                "min_retest_depth_pct": min_extended_retest,
                "volume": round(volume, 4),
                "formation": formation_state,
                "source": "watch_live_scan" if row.get("watch_live_scan") else "selected_candidate",
            })
            continue
        if not extended_pullback_quality.get("ok", True):
            rejected.append({
                "symbol": symbol,
                "timeframe": tf,
                "side": side,
                "reason": str(extended_pullback_quality.get("reason") or "extended_pullback_quality_failed"),
                **extended_pullback_quality,
                "source": "watch_live_scan" if row.get("watch_live_scan") else "selected_candidate",
            })
            continue
        extreme_state = str(row.get("overbought_oversold_state") or "")
        chase_allowed = bool(row.get("same_direction_chase_allowed", True))
        chase_blocked_side = str(row.get("same_direction_chase_blocked_side") or "")
        same_direction_extreme = bool(not chase_allowed and chase_blocked_side == side and extreme_state in {"overbought", "oversold"})
        if same_direction_extreme:
            rejected.append({
                "symbol": symbol,
                "timeframe": tf,
                "side": side,
                "reason": "reaction_risk_retest_requires_confirmation",
                "move_pct": round(move_pct, 4),
                "volume": round(volume, 4),
                "state": extreme_state,
                "blocked_side": chase_blocked_side,
            })
            continue
        market_start_move_min = safe_float(cfg.get("market_entry_min_move_from_watch_pct"), min_move_pct)
        market_start_allowed = bool(
            fresh_live_impulse_start
            or (
                market_start_move_min <= move_pct <= market_start_move_max
                and effective_move <= market_effective_move_max
                and not watch_late_anchor
                and not rsi_market_chase_risk
                and (
                    (impulse_match and formation_state in {"early_formation", "active_continuation"})
                    or (
                        live_impulse_match
                        and live_impulse_move >= min_live_impulse_move
                        and formation_state in {"neutral", "active_continuation", "late_extension"}
                    )
                )
            )
        )
        close_position = safe_float(row.get("live_close_position"), 0.5)
        lower_wick = safe_float(row.get("live_lower_wick_pct"))
        upper_wick = safe_float(row.get("live_upper_wick_pct"))
        bounce_from_low = safe_float(row.get("live_reversal_from_low_pct"))
        pullback_from_high = abs(safe_float(row.get("live_reversal_from_high_pct")))
        min_adverse_move = timeframe_value(
            cfg.get("pullback_turn_min_adverse_live_move_pct_by_timeframe"),
            tf,
            safe_float(cfg.get("pullback_turn_min_adverse_live_move_pct"), 0.5),
        )
        min_turn_bounce = timeframe_value(
            cfg.get("pullback_turn_min_bounce_pct_by_timeframe"),
            tf,
            safe_float(cfg.get("pullback_turn_min_bounce_pct"), 0.25),
        )
        adverse_live_pullback = bool(
            not market_start_allowed
            and (
                (side == "long" and live_open_move <= -min_adverse_move and live_move <= -min_adverse_move)
                or (side == "short" and live_open_move >= min_adverse_move and live_move >= min_adverse_move)
            )
        )
        turn_confirmed = bool(
            (side == "long" and (
                bounce_from_low >= min_turn_bounce
                or close_position >= safe_float(cfg.get("pullback_turn_min_close_position_long"), 0.45)
                or lower_wick >= safe_float(cfg.get("pullback_turn_min_wick_pct"), 0.18)
            ))
            or (side == "short" and (
                pullback_from_high >= min_turn_bounce
                or close_position <= safe_float(cfg.get("pullback_turn_max_close_position_short"), 0.55)
                or upper_wick >= safe_float(cfg.get("pullback_turn_min_wick_pct"), 0.18)
            ))
        )
        if cfg.get("require_pullback_turn_confirmation", True) and adverse_live_pullback and not turn_confirmed:
            rejected.append({
                "symbol": symbol,
                "timeframe": tf,
                "side": side,
                "reason": "pullback_limit_wait_for_turn_confirmation",
                "move_pct": round(move_pct, 4),
                "open_move_pct": round(live_open_move, 4),
                "live_move_pct": round(live_move, 4),
                "min_adverse_move_pct": min_adverse_move,
                "bounce_from_low_pct": round(bounce_from_low, 4),
                "pullback_from_high_pct": round(pullback_from_high, 4),
                "close_position": round(close_position, 4),
                "lower_wick_pct": round(lower_wick, 4),
                "upper_wick_pct": round(upper_wick, 4),
                "formation": formation_state,
                "source": "watch_live_scan" if row.get("watch_live_scan") else "selected_candidate",
            })
            continue
        if not market_start_allowed:
            volume_check = pullback_current_bar_volume_check(
                market=row,
                config=config,
                entry_style="pullback",
                formation_state=formation_state,
            )
            if not volume_check.get("ok", True):
                rejected.append({
                    "symbol": symbol,
                    "timeframe": tf,
                    "side": side,
                    **volume_check,
                })
                continue
        priority = (
            safe_float(row.get("rank_score")) * 0.01
            + move_pct * 2.0
            + volume * 3.0
            + (50.0 if impulse_match else 0.0)
            + (25.0 if formation_state == "early_formation" else 0.0)
        )
        ready_rows.append((priority, row, {
            "key": key,
            "symbol": symbol,
            "tf": tf,
            "side": side,
            "watch": watch,
            "last": last,
            "first": first,
            "move_pct": move_pct,
            "volume": volume,
            "impulse_match": impulse_match,
            "live_impulse_match": live_impulse_match,
            "live_impulse_move": live_impulse_move,
            "context_move": context_move,
            "ema_extension": ema_extension,
            "effective_move": effective_move,
            "watch_late_anchor": watch_late_anchor,
            "rsi": rsi,
            "rsi_market_chase_risk": rsi_market_chase_risk,
            "formation_state": formation_state,
            "market_start_allowed": market_start_allowed,
            "fresh_live_impulse_start": fresh_live_impulse_start,
            "extended_move": extended_move,
            "extended_pullback_retest": extended_pullback_retest,
            "extended_pullback_quality": extended_pullback_quality,
            "retest_depth": retest_depth,
            "turn_confirmed": turn_confirmed,
        }))

    for _, row, meta in sorted(ready_rows, key=lambda x: x[0], reverse=True):
        symbol = meta["symbol"]
        tf = meta["tf"]
        side = meta["side"]
        watch = meta["watch"]
        key = meta["key"]
        last = meta["last"]
        first = meta["first"]
        move_pct = meta["move_pct"]
        volume = meta["volume"]
        max_risk_pct = timeframe_value(policy.get("max_risk_pct_by_timeframe"), tf, 1.5)
        risk_pct = min(max_risk_pct, max(0.6, max_risk_pct * 0.75))
        entry_style = "market" if meta.get("market_start_allowed") else "pullback"
        entry = last if entry_style == "market" else last * (1.0 - retest_pct / 100.0) if side == "long" else last * (1.0 + retest_pct / 100.0)
        tp1_r = 1.35 if tf == "15m" else 1.5
        tp2_r = 2.6 if tf == "15m" else 3.0
        if side == "long":
            stop = entry * (1.0 - risk_pct / 100.0)
            tp1 = entry * (1.0 + (risk_pct * tp1_r) / 100.0)
            tp2 = entry * (1.0 + (risk_pct * tp2_r) / 100.0)
        else:
            stop = entry * (1.0 + risk_pct / 100.0)
            tp1 = entry * (1.0 - (risk_pct * tp1_r) / 100.0)
            tp2 = entry * (1.0 - (risk_pct * tp2_r) / 100.0)
        draft_signal = {
            **row,
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "entry": entry,
            "stop": stop,
            "tp1": tp1,
            "tp2": tp2,
            "entry_style": entry_style,
        }
        structure_stop_contract = build_llm_structure_stop_contract(draft_signal, row, config)
        if structure_stop_contract.get("enabled", True) and structure_stop_contract.get("proof") == "fail":
            rejected.append({
                "symbol": symbol,
                "timeframe": tf,
                "side": side,
                "reason": "watch_candidate_structure_geometry_failed",
                "entry_style": entry_style,
                "entry": round(entry, 10),
                "stop": round(stop, 10),
                "tp1": round(tp1, 10),
                "tp2": round(tp2, 10),
                "structure_stop_reason": structure_stop_contract.get("reason"),
                "structure_stop_blockers": structure_stop_contract.get("blockers") or [],
                "structure_stop_contract": structure_stop_contract,
                "move_from_watch_pct": round(move_pct, 4),
                "effective_move_pct": round(safe_float(meta.get("effective_move")), 4),
                "source": "watch_candidate_trigger_pre_signal_geometry",
            })
            continue
        if structure_stop_contract.get("adjusted"):
            stop = safe_float(structure_stop_contract.get("new_stop"), stop)
            tp1 = safe_float(structure_stop_contract.get("new_tp1"), tp1)
            tp2 = safe_float(structure_stop_contract.get("new_tp2"), tp2)
        min_conf = timeframe_value(policy.get("min_confidence_by_timeframe"), tf, 0.60)
        signals.append({
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "entry": round(entry, 10),
            "stop": round(stop, 10),
            "tp1": round(tp1, 10),
            "tp2": round(tp2, 10),
            "confidence": round(max(min_conf + 0.03, 0.66), 4),
            "entry_style": entry_style,
            "llm_structure_stop_contract": structure_stop_contract,
            "structure_stop_proof": structure_stop_contract.get("proof"),
            "structure_stop_reason": structure_stop_contract.get("reason"),
            "reason": [
                "watch_candidate_trigger",
                f"move_from_watch:{round(move_pct, 4)}",
                f"volume:{round(volume, 4)}",
                f"priority:{round(_, 4)}",
                f"formation:{meta.get('formation_state')}",
            ] + (["opening_impulse_match"] if meta.get("impulse_match") else [])
              + (["live_impulse_match"] if meta.get("live_impulse_match") else [])
              + (["early_move_market_entry_window"] if entry_style == "market" else [])
              + (["fresh_live_impulse_start"] if meta.get("fresh_live_impulse_start") else [])
              + ([f"effective_move:{round(safe_float(meta.get('effective_move')), 4)}"] if meta.get("effective_move") is not None else [])
              + ([f"context_move:{round(safe_float(meta.get('context_move')), 4)}"] if safe_float(meta.get("context_move")) > 0 else [])
              + ([f"live_impulse_move:{round(safe_float(meta.get('live_impulse_move')), 4)}"] if safe_float(meta.get("live_impulse_move")) > 0 else [])
              + (["watch_late_anchor"] if meta.get("watch_late_anchor") else [])
              + (["rsi_market_chase_risk"] if meta.get("rsi_market_chase_risk") else [])
              + ([f"extended_pullback_retest:{round(safe_float(meta.get('retest_depth')), 4)}"] if meta.get("extended_pullback_retest") else [])
              + ([f"extended_pullback_quality:{(meta.get('extended_pullback_quality') or {}).get('reason')}"] if meta.get("extended_pullback_retest") else [])
              + (["pullback_turn_confirmed"] if meta.get("turn_confirmed") and entry_style == "pullback" else []),
            "invalidation": ["watch_trigger_failed_retest", "break_watch_trigger_structure"],
            "risk_note": (
                "early move can use market entry"
                if entry_style == "market"
                else "extended move accepted only as proven pullback retest, no market chase"
                if meta.get("extended_pullback_retest")
                else "armed candidate triggered; use pullback limit, no chase"
            ),
            "watch_candidate": {"key": key, "first_seen_at": watch.get("first_seen_at"), "first_price": first, "move_pct": round(move_pct, 6)},
            "watch_trigger_source": "watch_live_scan" if row.get("watch_live_scan") else "selected_candidate",
        })
        if len(signals) >= max_signals:
            break
    return {
        "schema_version": "llm_signal_engine_v1",
        "market_bias": "watch_trigger",
        "summary": f"watch_candidate_trigger produced {len(signals)} pullback signal(s)",
        "signals": signals,
        "no_trade_reasons": [] if signals else ["watch_candidate_trigger_no_ready_setup"],
        "_watch_candidate_trigger": {"enabled": True, "used": bool(signals), "rejected": rejected[:10]},
    }


def build_watch_reversal_break_llm(evidence: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    cfg = config.get("watch_reversal_break_trigger") if isinstance(config.get("watch_reversal_break_trigger"), dict) else {}
    if cfg.get("enabled", True) is False:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "_watch_reversal_break_trigger": {"enabled": False}}
    state = read_json(WATCH_CANDIDATES, {"items": []})
    watched = [x for x in (state.get("items") or []) if isinstance(x, dict)]
    if not watched:
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "_watch_reversal_break_trigger": {"enabled": True, "used": False, "reason": "no_watch_candidates"}}
    by_symbol_tf: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in watched:
        by_symbol_tf.setdefault((str(item.get("symbol") or "").upper(), str(item.get("timeframe") or "")), []).append(item)

    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    min_move_against = safe_float(cfg.get("min_move_against_watch_pct"), 1.2)
    min_live_volume = safe_float(cfg.get("min_live_volume_ratio"), 1.0)
    max_signals = max(1, int(safe_float(cfg.get("max_signals"), 2)))
    rejected: list[dict[str, Any]] = []
    ready_rows: list[tuple[float, dict[str, Any], dict[str, Any]]] = []

    for row in watch_trigger_evidence_rows(evidence):
        symbol = str(row.get("symbol") or "").upper()
        tf = str(row.get("timeframe") or "")
        watches = by_symbol_tf.get((symbol, tf)) or []
        if not watches:
            continue
        last = safe_float(row.get("last"))
        if last <= 0:
            continue
        impulse = str(row.get("opening_impulse_direction") or "").lower()
        reversal = str(row.get("exhaustion_reversal_direction") or row.get("reversal_candidate_side") or "").lower()
        current_state = str(row.get("entry_timing_state") or row.get("current_bar_state") or "").lower()
        trigger_side = ""
        trigger_reason = ""
        if reversal in {"long", "short"}:
            trigger_side = reversal
            trigger_reason = "exhaustion_reversal_confirmation"
        elif impulse in {"long", "up"} or current_state == "early_open_impulse_up" or current_state == "live_impulse_up":
            trigger_side = "long"
            trigger_reason = "opposite_live_impulse_up"
        elif impulse in {"short", "down"} or current_state == "early_open_impulse_down" or current_state == "live_impulse_down":
            trigger_side = "short"
            trigger_reason = "opposite_live_impulse_down"
        if trigger_side not in {"long", "short"}:
            continue
        current_volume = safe_float(row.get("current_bar_volume_ratio"))
        volume = max(current_volume, safe_float(row.get("volume_ratio")))
        if volume < min_live_volume:
            rejected.append({"symbol": symbol, "timeframe": tf, "side": trigger_side, "reason": "volume_below_reversal_break_minimum", "volume": round(volume, 4), "min_volume": min_live_volume})
            continue
        min_current_market_volume = timeframe_value(
            cfg.get("min_current_bar_volume_ratio_for_market_by_timeframe"),
            tf,
            safe_float(cfg.get("min_current_bar_volume_ratio_for_market"), min_live_volume),
        )
        if current_volume < min_current_market_volume:
            aggregate_override_ok = False
            if bool(cfg.get("aggregate_volume_override_enabled", True)):
                aggregate_min = timeframe_value(
                    cfg.get("aggregate_volume_override_min_by_timeframe"),
                    tf,
                    2.0 if tf == "15m" else 1.8 if tf == "1h" else 1.6 if tf == "4h" else 2.0,
                )
                current_floor = timeframe_value(
                    cfg.get("aggregate_volume_override_min_current_by_timeframe"),
                    tf,
                    0.55 if tf == "15m" else 0.60 if tf == "1h" else 0.65 if tf == "4h" else 0.55,
                )
                aggregate_override_ok = bool(volume >= aggregate_min and current_volume >= current_floor)
            if not aggregate_override_ok:
                rejected.append({
                    "symbol": symbol,
                    "timeframe": tf,
                    "side": trigger_side,
                    "reason": "current_bar_volume_below_market_reversal_break_minimum",
                    "scope": "reversal_market_only",
                    "continuation_path": "watch_candidate_trigger_still_evaluated",
                    "current_bar_volume": round(current_volume, 4),
                    "min_current_bar_volume": min_current_market_volume,
                    "aggregate_volume": round(volume, 4),
                })
                continue
        for watch in watches:
            watch_side = str(watch.get("side") or "").lower()
            if watch_side not in {"long", "short"} or watch_side == trigger_side:
                continue
            first = safe_float(watch.get("first_price")) or safe_float(watch.get("last"))
            if first <= 0:
                continue
            move_against = ((last - first) / first * 100.0) if trigger_side == "long" else ((first - last) / first * 100.0)
            if move_against < min_move_against:
                rejected.append({
                    "symbol": symbol,
                    "timeframe": tf,
                    "watch_side": watch_side,
                    "trigger_side": trigger_side,
                    "reason": "move_against_watch_below_minimum",
                    "move_against_watch_pct": round(move_against, 4),
                    "min_move_against_watch_pct": min_move_against,
                })
                continue
            max_market_move = timeframe_value(
                cfg.get("max_move_against_watch_market_pct_by_timeframe"),
                tf,
                safe_float(cfg.get("max_move_against_watch_market_pct"), 5.0),
            )
            explicit_exhaustion_reversal = bool(trigger_reason.startswith("exhaustion"))
            if move_against > max_market_move and not explicit_exhaustion_reversal:
                rejected.append({
                    "symbol": symbol,
                    "timeframe": tf,
                    "watch_side": watch_side,
                    "trigger_side": trigger_side,
                    "reason": "extended_reversal_break_requires_retest_or_exhaustion_confirmation",
                    "move_against_watch_pct": round(move_against, 4),
                    "max_market_move_against_watch_pct": max_market_move,
                    "trigger_reason": trigger_reason,
                    "current_bar_volume": round(current_volume, 4),
                    "aggregate_volume": round(volume, 4),
                })
                continue
            priority = (
                safe_float(row.get("rank_score")) * 0.01
                + move_against * 4.0
                + volume * 5.0
                + (60.0 if trigger_reason.startswith("exhaustion") else 35.0)
                + (25.0 if row.get("watch_hot_path") else 0.0)
            )
            ready_rows.append((priority, row, {
                "watch": watch,
                "watch_side": watch_side,
                "trigger_side": trigger_side,
                "trigger_reason": trigger_reason,
                "move_against": move_against,
                "volume": volume,
                "current_volume": current_volume,
                "last": last,
            }))

    signals: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for priority, row, meta in sorted(ready_rows, key=lambda x: x[0], reverse=True):
        symbol = str(row.get("symbol") or "").upper()
        tf = str(row.get("timeframe") or "")
        side = str(meta["trigger_side"])
        key = (symbol, tf, side)
        if key in seen:
            continue
        seen.add(key)
        entry = safe_float(meta.get("last"))
        max_risk_pct = timeframe_value(policy.get("max_risk_pct_by_timeframe"), tf, 1.5)
        risk_pct = min(max_risk_pct, max(0.55, max_risk_pct * 0.70))
        tp1_r = 1.25 if tf == "15m" else 1.45
        tp2_r = 2.4 if tf == "15m" else 3.0
        if side == "long":
            stop = entry * (1.0 - risk_pct / 100.0)
            tp1 = entry * (1.0 + (risk_pct * tp1_r) / 100.0)
            tp2 = entry * (1.0 + (risk_pct * tp2_r) / 100.0)
        else:
            stop = entry * (1.0 + risk_pct / 100.0)
            tp1 = entry * (1.0 - (risk_pct * tp1_r) / 100.0)
            tp2 = entry * (1.0 - (risk_pct * tp2_r) / 100.0)
        min_conf = timeframe_value(policy.get("min_confidence_by_timeframe"), tf, 0.60)
        signals.append({
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "entry": round(entry, 10),
            "stop": round(stop, 10),
            "tp1": round(tp1, 10),
            "tp2": round(tp2, 10),
            "confidence": round(max(min_conf + 0.06, 0.69), 4),
            "entry_style": str(cfg.get("entry_style") or "market"),
            "entry_timing_label": "watch_reversal_break",
            "reason": [
                "watch_reversal_break_trigger",
                str(meta.get("trigger_reason")),
                f"opposite_watch_side:{meta.get('watch_side')}",
                f"move_against_watch:{round(safe_float(meta.get('move_against')), 4)}",
                f"volume:{round(safe_float(meta.get('volume')), 4)}",
                f"priority:{round(priority, 4)}",
            ],
            "invalidation": ["watch_reversal_break_failed", "lost_live_impulse_or_reversal_confirmation"],
            "risk_note": "Watched setup reversed/broke in the opposite direction; market entry allowed on live confirmation.",
            "watch_candidate": {
                "key": meta.get("watch", {}).get("key"),
                "first_seen_at": meta.get("watch", {}).get("first_seen_at"),
                "first_price": meta.get("watch", {}).get("first_price"),
                "watch_side": meta.get("watch_side"),
                "move_against_watch_pct": round(safe_float(meta.get("move_against")), 6),
            },
        })
        if len(signals) >= max_signals:
            break

    return {
        "schema_version": "llm_signal_engine_v1",
        "market_bias": "watch_reversal_break",
        "summary": f"watch_reversal_break_trigger produced {len(signals)} market signal(s)",
        "signals": signals,
        "no_trade_reasons": [] if signals else ["watch_reversal_break_no_confirmed_setup"],
        "_watch_reversal_break_trigger": {"enabled": True, "used": bool(signals), "rejected": rejected[:10]},
    }


def build_lab_exploration_llm(llm: dict[str, Any], evidence: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    cfg = config.get("lab_exploration_fallback") if isinstance(config.get("lab_exploration_fallback"), dict) else {}
    if not cfg.get("enabled", False):
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "_lab_exploration_fallback": {"enabled": False}}
    allow_trade_signals = bool(cfg.get("allow_trade_signals", False))
    freshness = evidence.get("freshness_guard") if isinstance(evidence.get("freshness_guard"), dict) else {}
    if freshness.get("action") == "force_skip":
        return {"schema_version": "llm_signal_engine_v1", "signals": [], "_lab_exploration_fallback": {"enabled": True, "used": False, "reason": "freshness_force_skip"}}

    candidates = [c for c in (evidence.get("candidates") or []) if isinstance(c, dict)]
    prefer_tfs = [str(x) for x in (cfg.get("prefer_timeframes") or ["15m", "1h", "4h"])]
    tf_rank = {tf: idx for idx, tf in enumerate(prefer_tfs)}
    candidates.sort(key=lambda r: (tf_rank.get(str(r.get("timeframe")), 999), -safe_float(r.get("rank_score"))))

    rejected: list[dict[str, Any]] = []
    signals: list[dict[str, Any]] = []
    selected_meta: list[dict[str, Any]] = []
    max_fallback_signals = max(1, int(safe_float(cfg.get("max_signals"), 1)))
    policy = config.get("risk_policy") if isinstance(config.get("risk_policy"), dict) else {}
    for row in candidates:
        if len(signals) >= max_fallback_signals:
            break
        symbol = str(row.get("symbol") or "").upper()
        tf = str(row.get("timeframe") or "")
        entry = safe_float(row.get("last"))
        if not symbol or not tf or entry <= 0:
            rejected.append({"symbol": symbol, "timeframe": tf, "reason": "missing_symbol_timeframe_or_entry"})
            continue
        side, reason = choose_exploration_side(row, config)
        if not side:
            rejected.append({"symbol": symbol, "timeframe": tf, "reason": reason})
            continue

        max_risk_pct = timeframe_value(policy.get("max_risk_pct_by_timeframe"), tf, 1.5)
        risk_pct = max(safe_float(cfg.get("min_risk_pct"), 0.35), max_risk_pct * safe_float(cfg.get("risk_pct_factor"), 0.65))
        risk_pct = min(risk_pct, max_risk_pct)
        tp1_r = safe_float(cfg.get("tp1_r"), 1.15)
        tp2_r = safe_float(cfg.get("tp2_r"), 2.25)
        if side == "long":
            stop = entry * (1.0 - risk_pct / 100.0)
            tp1 = entry * (1.0 + (risk_pct * tp1_r) / 100.0)
            tp2 = entry * (1.0 + (risk_pct * tp2_r) / 100.0)
        else:
            stop = entry * (1.0 + risk_pct / 100.0)
            tp1 = entry * (1.0 - (risk_pct * tp1_r) / 100.0)
            tp2 = entry * (1.0 - (risk_pct * tp2_r) / 100.0)

        min_conf = timeframe_value(policy.get("min_confidence_by_timeframe"), tf, 0.60)
        confidence = max(safe_float(cfg.get("min_confidence"), 0.62), min_conf + 0.02)
        signal = {
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "entry": round(entry, 10),
            "stop": round(stop, 10),
            "tp1": round(tp1, 10),
            "tp2": round(tp2, 10),
            "confidence": round(min(confidence, 0.74), 4),
            "entry_style": "market",
            "reason": [
                "lab_exploration_fallback",
                reason,
                "llm_returned_no_trade",
            ],
            "invalidation": ["risk_policy_validation_failed", "freshness_guard_force_skip"],
            "risk_note": "paper-only controlled exploration after LLM no-trade",
        }
        probe_llm = {"signals": [signal]}
        validated = validate_signals(probe_llm, evidence, config)
        if validated:
            if not allow_trade_signals:
                selected_meta.append({
                    "symbol": symbol,
                    "timeframe": tf,
                    "side": side,
                    "reason": reason,
                    "entry": signal.get("entry"),
                    "stop": signal.get("stop"),
                    "tp1": signal.get("tp1"),
                    "tp2": signal.get("tp2"),
                    "suppressed": True,
                    "suppression_reason": "fallback_has_no_trade_authority",
                })
                continue
            signals.append(signal)
            selected_meta.append({"symbol": symbol, "timeframe": tf, "side": side, "reason": reason})
            continue
        risk_profile = build_signal_risk_profile(signal, row, evidence.get("decision_memory") if isinstance(evidence.get("decision_memory"), dict) else {}, config)
        rejected.append({
            "symbol": symbol,
            "timeframe": tf,
            "side": side,
            "reason": "risk_policy_or_schema_rejected",
            "risk_profile": risk_profile,
            "validation_rejections": probe_llm.get("_validation_rejections") or [],
        })

    if signals:
        return {
            "schema_version": "llm_signal_engine_v1",
            "market_bias": llm.get("market_bias", "mixed"),
            "summary": f"LLM no-trade dondu; lab exploration fallback {len(signals)} taze risk-policy uyumlu paper sinyal uretti.",
            "signals": signals,
            "no_trade_reasons": llm.get("no_trade_reasons") or [],
            "_lab_exploration_fallback": {
                "enabled": True,
                "used": True,
                "selected": selected_meta[0] if selected_meta else None,
                "selected_all": selected_meta,
                "original_summary": llm.get("summary"),
                "original_no_trade_reasons": llm.get("no_trade_reasons") or [],
            },
        }

    if selected_meta and not allow_trade_signals:
        return {
            "schema_version": "llm_signal_engine_v1",
            "signals": [],
            "no_trade_reasons": list(llm.get("no_trade_reasons") or []) + ["fallback_trade_authority_disabled"],
            "_lab_exploration_fallback": {
                "enabled": True,
                "used": False,
                "trade_authority": False,
                "reason": "fallback_has_no_trade_authority",
                "would_have_selected": selected_meta[: max_fallback_signals],
                "original_summary": llm.get("summary"),
                "original_no_trade_reasons": llm.get("no_trade_reasons") or [],
            },
        }

    return {
        "schema_version": "llm_signal_engine_v1",
        "signals": [],
        "_lab_exploration_fallback": {
            "enabled": True,
            "used": False,
            "reason": "no_candidate_passed_exploration_policy",
            "rejected_sample": rejected[:8],
            "original_summary": llm.get("summary"),
        },
    }


def load_positions() -> list[dict[str, Any]]:
    data = read_json(PAPER_POSITIONS, {"positions": []})
    return list(data.get("positions") or [])


def save_positions(positions: list[dict[str, Any]]) -> None:
    write_json(PAPER_POSITIONS, {"schema_version": "llm_paper_positions_v1", "updated_at": now_iso(), "positions": positions})


def missed_entry_watch_config(config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = (config or {}).get("missed_entry_watch") if isinstance((config or {}).get("missed_entry_watch"), dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "ttl_seconds": int(safe_float(cfg.get("ttl_seconds"), 6 * 3600)),
        "max_items": int(safe_float(cfg.get("max_items"), 80)),
        "seed_from_lifecycle_events": bool(cfg.get("seed_from_lifecycle_events", True)),
        "seed_event_limit": int(safe_float(cfg.get("seed_event_limit"), 500)),
    }


def missed_entry_watch_key(symbol: Any, timeframe: Any, side: Any) -> str:
    return f"{str(symbol or '').upper()}|{str(timeframe or '').lower()}|{str(side or '').lower()}"


def missed_entry_watch_age_ok(item: dict[str, Any], ttl_seconds: int, tnow: float | None = None) -> bool:
    tnow = tnow or time.time()
    for field in ("updated_at", "canceled_at", "opened_at", "first_seen_at"):
        try:
            raw = item.get(field)
            if not raw:
                continue
            ts = datetime.fromisoformat(str(raw).replace("Z", "+00:00")).timestamp()
            return (tnow - ts) <= ttl_seconds
        except Exception:
            continue
    return False


def load_missed_entry_watch(config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = missed_entry_watch_config(config)
    state = read_json(MISSED_ENTRY_WATCH, {"schema_version": "llm_missed_entry_watch_v1", "items": []})
    old_items = [x for x in (state.get("items") or []) if isinstance(x, dict)]
    tnow = time.time()
    items = [x for x in old_items if missed_entry_watch_age_ok(x, cfg["ttl_seconds"], tnow)]
    return {
        "schema_version": "llm_missed_entry_watch_v1",
        "updated_at": state.get("updated_at"),
        "enabled": cfg["enabled"],
        "ttl_seconds": cfg["ttl_seconds"],
        "items": items[: cfg["max_items"]],
    }


def save_missed_entry_watch(items: list[dict[str, Any]], config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = missed_entry_watch_config(config)
    tnow = time.time()
    pruned = [x for x in items if isinstance(x, dict) and missed_entry_watch_age_ok(x, cfg["ttl_seconds"], tnow)]
    pruned = sorted(pruned, key=lambda x: str(x.get("updated_at") or x.get("canceled_at") or ""), reverse=True)[: cfg["max_items"]]
    state = {
        "schema_version": "llm_missed_entry_watch_v1",
        "updated_at": now_iso(),
        "enabled": cfg["enabled"],
        "ttl_seconds": cfg["ttl_seconds"],
        "items": pruned,
    }
    if cfg["enabled"]:
        write_json(MISSED_ENTRY_WATCH, state)
    return state


def record_missed_entry_watch(position: dict[str, Any], *, outcome: str, exchange_status: Any = None, executed_qty: Any = None, source: str = "paper_entry_sync", config: dict[str, Any] | None = None) -> dict[str, Any] | None:
    cfg = missed_entry_watch_config(config)
    if not cfg["enabled"]:
        return None
    symbol = str(position.get("symbol") or "").upper()
    timeframe = str(position.get("timeframe") or "").lower()
    side = str(position.get("side") or "").lower()
    if not symbol or timeframe not in {"15m", "1h", "4h"} or side not in {"long", "short"}:
        return None
    state = load_missed_entry_watch(config)
    items_by_key = {str(x.get("key")): x for x in (state.get("items") or []) if x.get("key")}
    key = missed_entry_watch_key(symbol, timeframe, side)
    item = items_by_key.get(key) or {
        "schema_version": "llm_missed_entry_watch_item_v1",
        "key": key,
        "symbol": symbol,
        "timeframe": timeframe,
        "side": side,
        "first_seen_at": position.get("opened_at") or now_iso(),
        "first_price": safe_float(position.get("entry")),
    }
    item.update({
        "updated_at": now_iso(),
        "source": source,
        "outcome": outcome,
        "position_id": position.get("id"),
        "source_signal_id": position.get("source_signal_id") or position.get("id"),
        "opened_at": position.get("opened_at"),
        "canceled_at": position.get("closed_at") or now_iso(),
        "entry": safe_float(position.get("entry")),
        "last": safe_float(position.get("last_price") or position.get("entry")),
        "stop": position.get("stop"),
        "tp1": position.get("tp1"),
        "tp2": position.get("tp2"),
        "entry_style": position.get("entry_style"),
        "entry_timing_label": position.get("entry_timing_label"),
        "reason": position.get("reason"),
        "v4_entry_client_id": position.get("v4_entry_client_id"),
        "v4_entry_order_type": position.get("v4_entry_order_type"),
        "v4_entry_order_price": position.get("v4_entry_order_price"),
        "exchange_status": exchange_status,
        "executed_qty": safe_float(executed_qty),
        "follow_up_policy": "continue_evidence_watch_not_position_lifecycle",
    })
    items_by_key[key] = item
    save_missed_entry_watch(list(items_by_key.values()), config)
    return item


def seed_missed_entry_watch_from_lifecycle(config: dict[str, Any]) -> dict[str, Any]:
    cfg = missed_entry_watch_config(config)
    if not cfg["enabled"] or not cfg["seed_from_lifecycle_events"]:
        return {"enabled": cfg["enabled"], "seeded": 0, "reason": "disabled"}
    state = load_missed_entry_watch(config)
    items_by_key = {str(x.get("key")): x for x in (state.get("items") or []) if x.get("key")}
    signal_by_id: dict[str, dict[str, Any]] = {}
    for report in read_jsonl(SIGNAL_EVENTS, limit=cfg["seed_event_limit"]):
        if not isinstance(report, dict):
            continue
        for signal in report.get("signals") or []:
            if isinstance(signal, dict) and signal.get("id"):
                signal_by_id[str(signal.get("id"))] = signal
    seeded = 0
    event_types = {
        "v4_entry_canceled_unfilled",
        "v4_entry_expired_unfilled",
        "v4_entry_submit_failed_unfilled",
        "v4_entry_not_exported_stale_unfilled",
    }
    for event in read_jsonl(PAPER_EVENTS, limit=cfg["seed_event_limit"]):
        if str(event.get("type") or "") not in event_types:
            continue
        symbol = str(event.get("symbol") or "").upper()
        timeframe = str(event.get("timeframe") or "").lower()
        side = str(event.get("side") or "").lower()
        key = missed_entry_watch_key(symbol, timeframe, side)
        if not symbol or timeframe not in {"15m", "1h", "4h"} or side not in {"long", "short"}:
            continue
        if key in items_by_key:
            continue
        source_signal = signal_by_id.get(str(event.get("position_id") or ""))
        item = {
            "schema_version": "llm_missed_entry_watch_item_v1",
            "key": key,
            "symbol": symbol,
            "timeframe": timeframe,
            "side": side,
            "first_seen_at": event.get("event_at"),
            "updated_at": now_iso(),
            "source": "paper_lifecycle_event_seed",
            "outcome": event.get("type"),
            "position_id": event.get("position_id"),
            "source_signal_id": event.get("position_id"),
            "canceled_at": event.get("event_at"),
            "first_price": safe_float(source_signal.get("entry")) if isinstance(source_signal, dict) else 0.0,
            "entry": safe_float(source_signal.get("entry")) if isinstance(source_signal, dict) else 0.0,
            "last": safe_float(source_signal.get("entry")) if isinstance(source_signal, dict) else 0.0,
            "stop": source_signal.get("stop") if isinstance(source_signal, dict) else None,
            "tp1": source_signal.get("tp1") if isinstance(source_signal, dict) else None,
            "tp2": source_signal.get("tp2") if isinstance(source_signal, dict) else None,
            "entry_style": source_signal.get("entry_style") if isinstance(source_signal, dict) else None,
            "entry_timing_label": source_signal.get("entry_timing_label") if isinstance(source_signal, dict) else None,
            "reason": source_signal.get("reason") if isinstance(source_signal, dict) else None,
            "v4_entry_client_id": event.get("client_order_id"),
            "exchange_status": event.get("exchange_status"),
            "executed_qty": safe_float(event.get("executed_qty")),
            "follow_up_policy": "continue_evidence_watch_not_position_lifecycle",
        }
        if missed_entry_watch_age_ok(item, cfg["ttl_seconds"]):
            items_by_key[key] = item
            seeded += 1
    save_missed_entry_watch(list(items_by_key.values()), config)
    return {"enabled": True, "seeded": seeded, "items": len(items_by_key)}


def paper_active_status(status: Any) -> bool:
    return str(status or "").lower() in {"pending_entry", "entry_submitted", "open"}


def paper_entry_pending_status(status: Any) -> bool:
    return str(status or "").lower() in {"pending_entry", "entry_submitted"}


def unsubmitted_pending_expire_seconds(position: dict[str, Any], config: dict[str, Any] | None = None) -> int:
    cfg = (config or {}).get("pending_entry_recheck") if isinstance((config or {}).get("pending_entry_recheck"), dict) else {}
    by_tf = cfg.get("unsubmitted_pending_expire_seconds_by_timeframe") if isinstance(cfg.get("unsubmitted_pending_expire_seconds_by_timeframe"), dict) else {}
    tf = str(position.get("timeframe") or "").lower()
    fallback = 1815 if tf == "4h" else 915 if tf == "1h" else 195
    return int(safe_float(by_tf.get(tf), fallback))


def signal_reason_text(signal: dict[str, Any]) -> str:
    value = signal.get("reason")
    if isinstance(value, list):
        return "|".join(str(x) for x in value).lower()
    return str(value or "").lower()


def signal_entry_style(signal: dict[str, Any]) -> str:
    return str(signal.get("entry_style") or "").lower()


def is_reaction_risk_retest_signal(signal: dict[str, Any]) -> bool:
    reason_text = signal_reason_text(signal)
    timing = str(signal.get("entry_timing_label") or "").lower()
    style = signal_entry_style(signal)
    return bool(
        timing == "reaction_risk_retest"
        or "reaction_risk_retest_entry" in reason_text
        or (style == "pullback" and "same_direction_extreme" in reason_text)
    )


def signal_same_direction_extreme(signal: dict[str, Any]) -> bool:
    side = str(signal.get("side") or "").lower()
    state = str(signal.get("overbought_oversold_state") or "").lower()
    blocked_side = str(signal.get("same_direction_chase_blocked_side") or "").lower()
    chase_allowed = bool(signal.get("same_direction_chase_allowed", True))
    return bool(side and not chase_allowed and blocked_side == side and state in {"overbought", "oversold"})


def signal_follow_through_pct(pending: dict[str, Any], signal: dict[str, Any]) -> float:
    side = str(signal.get("side") or pending.get("side") or "").lower()
    old_entry = safe_float(pending.get("entry"))
    last = safe_float(signal.get("market_last")) or safe_float(signal.get("last")) or safe_float(signal.get("entry"))
    if old_entry <= 0 or last <= 0:
        return 0.0
    if side == "long":
        return max(0.0, (last - old_entry) / old_entry * 100.0)
    if side == "short":
        return max(0.0, (old_entry - last) / old_entry * 100.0)
    return 0.0


def signal_has_continuation_proof(signal: dict[str, Any], cfg: dict[str, Any]) -> bool:
    side = str(signal.get("side") or "").lower()
    impulse = str(signal.get("opening_impulse_direction") or "").lower()
    current_state = str(signal.get("current_bar_state") or "").lower()
    formation = str(signal.get("formation_timing_state") or "").lower()
    reason_text = signal_reason_text(signal)
    volume = max(safe_float(signal.get("current_bar_volume_ratio")), safe_float(signal.get("volume_ratio")))
    min_volume = safe_float(cfg.get("min_follow_through_volume"), 1.2)
    impulse_match = bool(
        (side == "long" and impulse in {"long", "up"})
        or (side == "short" and impulse in {"short", "down"})
        or (side == "long" and current_state == "early_open_impulse_up")
        or (side == "short" and current_state == "early_open_impulse_down")
        or (side == "long" and current_state == "live_impulse_up")
        or (side == "short" and current_state == "live_impulse_down")
    )
    continuation = (
        formation in {"early_formation", "active_continuation", "late_extension"}
        or "active_continuation" in reason_text
        or "early_open_impulse" in reason_text
        or "live_impulse" in reason_text
    )
    return bool((impulse_match or continuation) and volume >= min_volume)


def signal_confirms_opposite_reversal(pending: dict[str, Any], signal: dict[str, Any]) -> bool:
    pending_side = str(pending.get("side") or "").lower()
    side = str(signal.get("side") or "").lower()
    if not pending_side or not side or pending_side == side:
        return False
    reversal_side = str(signal.get("exhaustion_reversal_direction") or signal.get("reversal_candidate_side") or "").lower()
    reason_text = signal_reason_text(signal)
    return bool(
        reversal_side == side
        or "exhaustion_reversal" in reason_text
        or "reversal_candidate" in reason_text
        or "liquidity_sweep" in reason_text
    )


def pending_entry_recheck_decision(pending: dict[str, Any], signal: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    cfg = config.get("pending_entry_recheck") if isinstance(config.get("pending_entry_recheck"), dict) else {}
    if cfg.get("enabled", True) is False:
        return {"action": "keep_waiting", "reason": "pending_entry_recheck_disabled"}

    old_entry = safe_float(pending.get("entry"))
    new_entry = safe_float(signal.get("entry"))
    old_conf = safe_float(pending.get("confidence"))
    new_conf = safe_float(signal.get("confidence"))
    entry_reprice_pct = abs(new_entry - old_entry) / old_entry * 100.0 if old_entry > 0 and new_entry > 0 else 0.0
    min_reprice = safe_float(cfg.get("min_entry_reprice_pct"), 0.15)
    min_conf_improve = safe_float(cfg.get("min_confidence_improve"), 0.02)
    market_styles = {str(x).lower() for x in (cfg.get("market_upgrade_entry_styles") or ["market", "breakout"])}
    strong_tokens = [str(x).lower() for x in (cfg.get("strong_reason_tokens") or [])]
    reason_text = signal_reason_text(signal)
    style = signal_entry_style(signal)
    market_upgrade = style in market_styles
    strong_reason = any(token and token in reason_text for token in strong_tokens)
    confidence_upgrade = new_conf >= old_conf + min_conf_improve if old_conf > 0 else new_conf > 0
    reprice_upgrade = entry_reprice_pct >= min_reprice
    pending_side = str(pending.get("side") or signal.get("side") or "").lower()
    signal_side = str(signal.get("side") or "").lower()
    same_side_pending = bool(pending_side and signal_side and pending_side == signal_side)
    follow_through_pct = signal_follow_through_pct(pending, signal) if same_side_pending else 0.0
    min_follow_through = safe_float(cfg.get("min_follow_through_pct"), 0.55)
    max_follow_through = timeframe_value(
        cfg.get("max_follow_through_market_upgrade_pct_by_timeframe"),
        str(pending.get("timeframe") or signal.get("timeframe") or ""),
        safe_float(cfg.get("max_follow_through_market_upgrade_pct"), 5.0),
    )
    continuation_proof = signal_has_continuation_proof(signal, cfg)
    same_direction_extreme = signal_same_direction_extreme(signal)
    follow_through_in_market_window = bool(min_follow_through <= follow_through_pct <= max_follow_through)
    continuation_market_upgrade = bool(
        cfg.get("market_upgrade_on_follow_through", True)
        and same_side_pending
        and follow_through_in_market_window
        and continuation_proof
        and not same_direction_extreme
    )
    extended_follow_through = bool(same_side_pending and follow_through_pct > max_follow_through)
    opposite_reversal = bool(
        cfg.get("allow_opposite_reversal_confirmation", True)
        and signal_confirms_opposite_reversal(pending, signal)
    )
    should_replace = bool(market_upgrade or strong_reason or confidence_upgrade or reprice_upgrade or continuation_market_upgrade or opposite_reversal)
    same_reaction_retest = is_reaction_risk_retest_signal(pending) and is_reaction_risk_retest_signal(signal)
    worse_retest_price = (
        old_entry > 0
        and new_entry > 0
        and (
            (pending_side == "long" and new_entry > old_entry)
            or (pending_side == "short" and new_entry < old_entry)
        )
    )

    details = {
        "schema_version": "llm_pending_entry_recheck_v1",
        "old_entry": old_entry,
        "new_entry": new_entry,
        "entry_reprice_pct": round(entry_reprice_pct, 6),
        "old_confidence": old_conf,
        "new_confidence": new_conf,
        "entry_style": style,
        "market_upgrade": market_upgrade,
        "strong_reason": strong_reason,
        "confidence_upgrade": confidence_upgrade,
        "reprice_upgrade": reprice_upgrade,
        "same_reaction_retest": same_reaction_retest,
        "worse_retest_price": worse_retest_price,
        "same_side_pending": same_side_pending,
        "follow_through_pct": round(follow_through_pct, 6),
        "min_follow_through_pct": min_follow_through,
        "max_follow_through_market_upgrade_pct": max_follow_through,
        "follow_through_in_market_window": follow_through_in_market_window,
        "extended_follow_through": extended_follow_through,
        "continuation_proof": continuation_proof,
        "same_direction_extreme": same_direction_extreme,
        "continuation_market_upgrade": continuation_market_upgrade,
        "opposite_reversal_confirmation": opposite_reversal,
    }
    if continuation_market_upgrade:
        last = safe_float(signal.get("market_last")) or safe_float(signal.get("last")) or new_entry
        details.update({
            "force_entry_style": "market",
            "force_entry": last if last > 0 else new_entry,
            "force_entry_reason": "pending_limit_missed_follow_through_market_upgrade",
        })
    if opposite_reversal:
        details.update({
            "force_entry_style": signal_entry_style(signal) or "market",
            "force_entry_reason": "pending_limit_replaced_by_confirmed_opposite_reversal",
        })
    if same_reaction_retest and worse_retest_price and not bool(cfg.get("allow_worse_reaction_risk_reprice", False)):
        return {"action": "keep_waiting", "reason": "reaction_risk_retest_no_worse_reprice", **details}
    if extended_follow_through and continuation_proof and not opposite_reversal:
        return {"action": "keep_waiting", "reason": "extended_follow_through_wait_for_retest_or_reversal", **details}

    if not should_replace:
        return {"action": "keep_waiting", "reason": "new_signal_not_stronger_than_pending_entry", **details}

    if pending.get("v4_entry_client_id"):
        submitted_order_type = str(pending.get("v4_entry_order_type") or "").upper()
        if submitted_order_type == "MARKET":
            return {"action": "keep_waiting", "reason": "submitted_market_order_wait_for_fill_sync", **details}
        if cfg.get("request_cancel_for_submitted_limit", True):
            return {"action": "request_cancel_before_reentry", "reason": "submitted_limit_must_cancel_before_reentry", **details}
        return {"action": "keep_waiting", "reason": "submitted_limit_cannot_be_replaced_without_cancel", **details}

    if cfg.get("replace_unsubmitted_pending", True):
        reason = "new_cycle_signal_supersedes_unsubmitted_pending"
        if continuation_market_upgrade:
            reason = "pending_limit_missed_follow_through_market_upgrade"
        elif opposite_reversal:
            reason = "pending_limit_replaced_by_confirmed_opposite_reversal"
        return {"action": "replace_unsubmitted_pending", "reason": reason, **details}
    return {"action": "keep_waiting", "reason": "replace_unsubmitted_pending_disabled", **details}


def signal_id_from_v4_intent(intent: dict[str, Any]) -> str:
    for container_key in ("source_plan", "source_candidate"):
        container = intent.get(container_key)
        if not isinstance(container, dict):
            continue
        source_signal = container.get("source_signal")
        if isinstance(source_signal, dict) and source_signal.get("id"):
            return str(source_signal.get("id"))
        if container.get("source_signal_id"):
            return str(container.get("source_signal_id"))
        nested = container.get("llm_telemetry")
        if isinstance(nested, dict) and nested.get("source_signal_id"):
            return str(nested.get("source_signal_id"))
    return ""


def signal_id_from_v4_plan(plan: dict[str, Any]) -> str:
    source_signal = plan.get("source_signal")
    if isinstance(source_signal, dict) and source_signal.get("id"):
        return str(source_signal.get("id"))
    if plan.get("source_signal_id"):
        return str(plan.get("source_signal_id"))
    telemetry = plan.get("llm_telemetry")
    if isinstance(telemetry, dict) and telemetry.get("source_signal_id"):
        return str(telemetry.get("source_signal_id"))
    return ""


def exchange_event_client_id(event: dict[str, Any]) -> str:
    params = event.get("params") if isinstance(event.get("params"), dict) else {}
    data = event.get("response_data") if isinstance(event.get("response_data"), dict) else {}
    return str(
        data.get("clientOrderId")
        or params.get("newClientOrderId")
        or params.get("origClientOrderId")
        or ""
    )


def exchange_executed_qty(event: dict[str, Any]) -> float:
    data = event.get("response_data") if isinstance(event.get("response_data"), dict) else {}
    return max(safe_float(data.get("executedQty")), safe_float(data.get("cumQty")))


def mark_paper_entry_filled(
    position: dict[str, Any],
    filled_at: Any = None,
    exchange_status: str | None = None,
) -> dict[str, Any]:
    """Normalize the paper read model after V4/exchange proves an entry fill."""
    position["status"] = "open"
    position["paper_entry_state"] = "filled"
    position["filled_at"] = position.get("filled_at") or filled_at or now_iso()
    if exchange_status:
        position["v4_entry_exchange_status"] = exchange_status
    position["pending_entry_note"] = "V4/exchange fill evidence observed; paper lifecycle and PnL accounting are active."
    return position


def record_v4_entry_order_status(
    position: dict[str, Any],
    order_status: str,
    executed_qty: float,
    position_truth: dict[str, Any] | None,
) -> None:
    """Do not let a stale NEW order event override stronger open-position truth."""
    if position_truth and executed_qty <= 0 and order_status in {"NEW", "PENDING_NEW"}:
        position["v4_entry_order_status_observed"] = order_status
        return
    position["v4_entry_exchange_status"] = order_status


def request_pending_timeframe_cutover_cancel(
    position: dict[str, Any],
    config: dict[str, Any],
    requested_at: str,
) -> bool:
    """Request cancellation when an unfilled entry belongs to a disabled timeframe."""
    tradeable = {str(value).lower() for value in (config.get("tradeable_timeframes") or [])}
    timeframe = str(position.get("timeframe") or "").lower()
    if not tradeable or not timeframe or timeframe in tradeable or position.get("v4_cancel_requested"):
        return False
    position["v4_cancel_requested"] = True
    position["v4_cancel_requested_at"] = requested_at
    position["v4_cancel_reason"] = f"timeframe_no_longer_tradeable:{timeframe}"
    return True


def should_rearm_after_v4_cancel(position: dict[str, Any], config: dict[str, Any] | None = None) -> tuple[bool, str]:
    recheck = position.get("pending_entry_recheck") if isinstance(position.get("pending_entry_recheck"), dict) else {}
    if not position.get("v4_cancel_requested"):
        return False, "no_cancel_requested"
    if str(recheck.get("action") or "") != "request_cancel_before_reentry":
        return False, "recheck_not_cancel_before_reentry"
    if not (
        recheck.get("force_entry_style")
        or recheck.get("continuation_market_upgrade")
        or recheck.get("opposite_reversal_confirmation")
    ):
        return False, "recheck_has_no_reentry_permission"
    cfg = (config or {}).get("pending_entry_recheck") if isinstance((config or {}).get("pending_entry_recheck"), dict) else {}
    max_age = timeframe_value(
        cfg.get("reentry_after_cancel_max_age_seconds_by_timeframe"),
        str(position.get("timeframe") or ""),
        safe_float(cfg.get("reentry_after_cancel_max_age_seconds"), 180.0),
    )
    requested_ms = parse_epoch_ms(position.get("v4_cancel_requested_at"))
    if requested_ms and max_age > 0:
        age_sec = max(0.0, (int(time.time() * 1000) - requested_ms) / 1000.0)
        if age_sec > max_age:
            return False, f"reentry_after_cancel_expired:{age_sec:.1f}s>{max_age:.1f}s"
    return True, "reentry_after_cancel_allowed"


def rearm_position_after_v4_cancel(position: dict[str, Any], order_status: str) -> dict[str, Any]:
    recheck = position.get("pending_entry_recheck") if isinstance(position.get("pending_entry_recheck"), dict) else {}
    old_client_id = position.get("v4_entry_client_id")
    new_entry = safe_float(recheck.get("force_entry")) or safe_float(recheck.get("new_entry")) or safe_float(position.get("entry"))
    if new_entry > 0:
        position["entry"] = new_entry
        position["last_price"] = new_entry
    force_style = str(recheck.get("force_entry_style") or "").lower()
    if force_style:
        position["entry_style"] = force_style
    elif recheck.get("continuation_market_upgrade") or recheck.get("opposite_reversal_confirmation"):
        position["entry_style"] = "market"
    force_reason = str(recheck.get("force_entry_reason") or "v4_cancel_ack_reentry")
    position["entry_timing_label"] = force_reason
    position["pending_entry_note"] = "Prior V4 LIMIT was canceled unfilled; recheck evidence still permits re-entry."
    position["paper_entry_state"] = "waiting_v4_fill"
    position["status"] = "pending_entry"
    position["source_signal_id"] = f"{position.get('source_signal_id') or position.get('id')}:reentry:{int(time.time())}"
    position["v4_reentry_after_cancel"] = {
        "schema_version": "llm_v4_reentry_after_cancel_v1",
        "old_client_order_id": old_client_id,
        "old_exchange_status": order_status,
        "reason": force_reason,
        "pending_entry_recheck": recheck,
        "rearmed_at": now_iso(),
    }
    position["pending_entry_recheck_force"] = recheck
    for key in (
        "v4_entry_client_id",
        "v4_entry_order_type",
        "v4_entry_order_price",
        "v4_entry_exchange_status",
        "v4_entry_executed_qty",
        "v4_entry_exchange_event_at_ms",
        "v4_execution_identity",
        "v4_order_intent_at",
        "v4_cancel_requested",
        "v4_cancel_requested_at",
        "v4_cancel_reason",
    ):
        position.pop(key, None)
    return position


def sync_v4_entry_state_for_paper_positions(positions: list[dict[str, Any]], config: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    intents_by_signal: dict[str, dict[str, Any]] = {}
    for row in read_jsonl(V4_ORDER_INTENTS, limit=5000):
        if str(row.get("execution_identity") or "").startswith("llm_v4:") or row.get("source_plan_hash_version") == "llm_v4_mirror_source_hash_v1":
            sid = signal_id_from_v4_intent(row)
            if sid:
                intents_by_signal[sid] = row

    exchange_by_client: dict[str, dict[str, Any]] = {}
    exchange_by_symbol: dict[str, list[dict[str, Any]]] = {}
    for row in read_jsonl(V4_EXCHANGE_WRITES, limit=10000):
        if str(row.get("path") or "") != "/fapi/v1/order":
            continue
        params = row.get("params") if isinstance(row.get("params"), dict) else {}
        response_data = row.get("response_data") if isinstance(row.get("response_data"), dict) else {}
        symbol = str(params.get("symbol") or response_data.get("symbol") or "").upper()
        if symbol:
            exchange_by_symbol.setdefault(symbol, []).append(row)
        cid = exchange_event_client_id(row)
        if cid:
            exchange_by_client[cid] = row

    positions_state = read_json(V4_POSITIONS_STATE, {})
    position_by_signal: dict[str, dict[str, Any]] = {}
    position_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in positions_state.get("positions") or []:
        if not isinstance(row, dict) or not row.get("position_open", True):
            continue
        symbol = str(row.get("symbol") or "").upper()
        timeframe = str(row.get("timeframe") or "").lower()
        side = str(row.get("side") or "").lower()
        if symbol and timeframe and side:
            position_by_key[(symbol, timeframe, side)] = row
        plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
        sid = signal_id_from_v4_plan(plan)
        if sid:
            position_by_signal[sid] = row

    synced: list[dict[str, Any]] = []
    terminal_unfilled: list[dict[str, Any]] = []
    activated = 0
    submitted = 0
    for p in positions:
        status = str(p.get("status") or "open").lower()
        if status not in {"pending_entry", "entry_submitted", "open"}:
            continue

        sid = str(p.get("source_signal_id") or p.get("id") or "")
        position_truth = position_by_signal.get(sid) or position_by_key.get((
            str(p.get("symbol") or "").upper(),
            str(p.get("timeframe") or "").lower(),
            str(p.get("side") or "").lower(),
        ))
        if position_truth:
            mark_paper_entry_filled(
                p,
                filled_at=position_truth.get("updated_at"),
                exchange_status="FILLED_BY_POSITION_STATE",
            )
            p["v4_position_state"] = {
                "source": "execution_layer_v4/runtime/positions_state.json",
                "state": position_truth.get("state"),
                "updated_at": position_truth.get("updated_at"),
                "position": position_truth.get("position"),
            }
            # Mirror the V4 execution state to keep paper simulation aligned with reality
            v4_pos_data = position_truth.get("position") or {}
            v4_entry = safe_float(v4_pos_data.get("entryPrice"))
            if v4_entry > 0:
                p["entry"] = v4_entry
            v4_qty = safe_float(v4_pos_data.get("positionAmt"))
            if v4_qty != 0:
                p["qty"] = v4_qty
            v4_stop = safe_float(position_truth.get("protection", {}).get("current_stop"))
            if v4_stop > 0:
                p["stop"] = v4_stop
            if status != "open":
                emit_paper_event({
                    "type": "v4_entry_filled_by_position_state",
                    "position_id": p.get("id"),
                    "symbol": p.get("symbol"),
                    "timeframe": p.get("timeframe"),
                    "side": p.get("side"),
                    "client_order_id": p.get("v4_entry_client_id"),
                    "position_state": position_truth.get("state"),
                    "note": "V4 positions_state proves exchange position is open; paper lifecycle is activated.",
                })
                activated += 1
            status = "open"
        intent = intents_by_signal.get(sid)
        if intent:
            entry_order = (intent.get("orders") or {}).get("entry") if isinstance(intent.get("orders"), dict) else {}
            if isinstance(entry_order, dict):
                p["v4_entry_client_id"] = entry_order.get("newClientOrderId") or p.get("v4_entry_client_id")
                p["v4_entry_order_type"] = entry_order.get("type") or p.get("v4_entry_order_type")
                p["v4_entry_order_price"] = entry_order.get("price") or p.get("v4_entry_order_price")
            p["v4_execution_identity"] = intent.get("execution_identity") or p.get("v4_execution_identity")
            p["v4_order_intent_at"] = intent.get("created_at") or p.get("v4_order_intent_at")
            p["v4_entry_state_source"] = "execution_layer_v4/runtime/order_intents.jsonl"
            if status == "pending_entry":
                p["status"] = "entry_submitted"
                submitted += 1
        elif status == "pending_entry" and not p.get("v4_entry_client_id"):
            opened_ms = parse_epoch_ms(p.get("opened_at"))
            now_ms = int(time.time() * 1000)
            expire_seconds = unsubmitted_pending_expire_seconds(p, config)
            age_seconds = int(max(0, (now_ms - opened_ms) / 1000)) if opened_ms else 0
            if opened_ms and age_seconds > expire_seconds:
                outcome = "v4_entry_not_exported_stale_unfilled"
                p["status"] = outcome
                p["outcome"] = outcome
                p["closed_at"] = now_iso()
                p["v4_entry_state_source"] = "llm_paper_no_v4_order_intent_before_expiry"
                p["v4_entry_age_seconds"] = age_seconds
                p["v4_entry_expire_seconds"] = expire_seconds
                missed_watch = record_missed_entry_watch(p, outcome=outcome, exchange_status="NO_V4_INTENT", executed_qty=0, config=config)
                emit_paper_event({
                    "type": outcome,
                    "position_id": p.get("id"),
                    "symbol": p.get("symbol"),
                    "timeframe": p.get("timeframe"),
                    "side": p.get("side"),
                    "age_seconds": age_seconds,
                    "expire_seconds": expire_seconds,
                    "missed_entry_watch_key": missed_watch.get("key") if isinstance(missed_watch, dict) else None,
                    "note": "Pending paper entry never reached V4 order intent before source freshness expired; excluded from open lifecycle and kept as missed-entry watch evidence.",
                })
                terminal_unfilled.append(dict(p))
                continue

        cid = str(p.get("v4_entry_client_id") or "")
        event = exchange_by_client.get(cid) if cid else None
        if event:
            data = event.get("response_data") if isinstance(event.get("response_data"), dict) else {}
            order_status = str(data.get("status") or "").upper()
            executed_qty = exchange_executed_qty(event)
            record_v4_entry_order_status(p, order_status, executed_qty, position_truth)
            p["v4_entry_executed_qty"] = executed_qty
            p["v4_entry_exchange_event_at_ms"] = event.get("created_at_ms")
            p["v4_entry_state_source"] = "execution_layer_v4/runtime/exchange_write_events.jsonl"
            if executed_qty > 0 or order_status in {"FILLED", "PARTIALLY_FILLED"}:
                if status != "open":
                    emit_paper_event({
                        "type": "v4_entry_filled",
                        "position_id": p.get("id"),
                        "symbol": p.get("symbol"),
                        "timeframe": p.get("timeframe"),
                        "side": p.get("side"),
                        "client_order_id": cid,
                        "executed_qty": executed_qty,
                        "exchange_status": order_status,
                    })
                    activated += 1
                mark_paper_entry_filled(p, exchange_status=order_status)
            elif order_status in {"NEW", "PENDING_NEW"} and executed_qty <= 0 and not position_truth:
                if status == "open":
                    p["status"] = "entry_submitted"
                    p["paper_entry_state"] = "waiting_v4_fill"
                    p["pending_entry_note"] = "V4 order is live on exchange but not filled; paper lifecycle and PnL accounting are paused."
                    p.pop("unrealized_pnl", None)
                    submitted += 1
            elif order_status in {"CANCELED", "CANCELLED", "EXPIRED", "REJECTED"} and executed_qty <= 0:
                rearm, rearm_reason = should_rearm_after_v4_cancel(p, config=config)
                if order_status in {"CANCELED", "CANCELLED"} and rearm:
                    old_client_id = p.get("v4_entry_client_id")
                    rearmed = rearm_position_after_v4_cancel(p, order_status)
                    emit_paper_event({
                        "type": "v4_entry_canceled_unfilled_rearmed",
                        "position_id": rearmed.get("id"),
                        "symbol": rearmed.get("symbol"),
                        "timeframe": rearmed.get("timeframe"),
                        "side": rearmed.get("side"),
                        "old_client_order_id": old_client_id,
                        "entry": rearmed.get("entry"),
                        "entry_style": rearmed.get("entry_style"),
                        "source_signal_id": rearmed.get("source_signal_id"),
                        "rearm_reason": rearm_reason,
                        "pending_entry_recheck": rearmed.get("pending_entry_recheck"),
                        "note": "Canceled submitted LIMIT is rearmed because live recheck still permits market/reversal re-entry.",
                    })
                    synced.append(rearmed)
                    continue
                outcome = "v4_entry_canceled_unfilled" if order_status in {"CANCELED", "CANCELLED"} else "v4_entry_expired_unfilled"
                p["v4_reentry_after_cancel_skip_reason"] = rearm_reason
                p["status"] = outcome
                p["outcome"] = outcome
                p["closed_at"] = now_iso()
                missed_watch = record_missed_entry_watch(p, outcome=outcome, exchange_status=order_status, executed_qty=executed_qty, config=config)
                emit_paper_event({
                    "type": outcome,
                    "position_id": p.get("id"),
                    "symbol": p.get("symbol"),
                    "timeframe": p.get("timeframe"),
                    "side": p.get("side"),
                    "client_order_id": cid,
                    "exchange_status": order_status,
                    "executed_qty": executed_qty,
                    "missed_entry_watch_key": missed_watch.get("key") if isinstance(missed_watch, dict) else None,
                    "note": "Entry never filled; excluded from open paper lifecycle and PnL accounting.",
                })
                terminal_unfilled.append(dict(p))
                continue
        elif status in {"pending_entry", "entry_submitted", "open"}:
            opened_ms = parse_epoch_ms(p.get("opened_at"))
            wanted_side = "BUY" if str(p.get("side") or "").lower() == "long" else "SELL"
            failed_submit: dict[str, Any] | None = None
            for row in exchange_by_symbol.get(str(p.get("symbol") or "").upper(), []):
                params = row.get("params") if isinstance(row.get("params"), dict) else {}
                created_ms = int(safe_float(row.get("created_at_ms"), 0))
                if opened_ms and created_ms and created_ms < opened_ms - 5 * 60 * 1000:
                    continue
                if opened_ms and created_ms and created_ms > opened_ms + 30 * 60 * 1000:
                    continue
                if str(params.get("side") or "").upper() != wanted_side:
                    continue
                if row.get("ok") is False:
                    failed_submit = row
            if failed_submit is not None:
                params = failed_submit.get("params") if isinstance(failed_submit.get("params"), dict) else {}
                err = failed_submit.get("error") if isinstance(failed_submit.get("error"), dict) else {}
                p["status"] = "v4_entry_submit_failed_unfilled"
                p["outcome"] = "v4_entry_submit_failed_unfilled"
                p["closed_at"] = now_iso()
                p["v4_entry_client_id"] = params.get("newClientOrderId") or p.get("v4_entry_client_id")
                p["v4_entry_submit_error"] = err
                p["v4_entry_state_source"] = "execution_layer_v4/runtime/exchange_write_events.jsonl"
                missed_watch = record_missed_entry_watch(p, outcome="v4_entry_submit_failed_unfilled", exchange_status="SUBMIT_FAILED", executed_qty=0, config=config)
                emit_paper_event({
                    "type": "v4_entry_submit_failed_unfilled",
                    "position_id": p.get("id"),
                    "symbol": p.get("symbol"),
                    "timeframe": p.get("timeframe"),
                    "side": p.get("side"),
                    "client_order_id": p.get("v4_entry_client_id"),
                    "error": err,
                    "missed_entry_watch_key": missed_watch.get("key") if isinstance(missed_watch, dict) else None,
                    "note": "Entry submit failed before fill; excluded from open paper lifecycle and PnL accounting.",
                })
                terminal_unfilled.append(dict(p))
                continue

        synced.append(p)

    return synced, {
        "v4_entry_sync_version": "llm_paper_v4_entry_fill_state_v1",
        "intents_indexed": len(intents_by_signal),
        "exchange_order_events_indexed": len(exchange_by_client),
        "submitted_now": submitted,
        "activated_now": activated,
        "unfilled_terminal_now": len(terminal_unfilled),
        "unfilled_terminal": [
            {
                "symbol": x.get("symbol"),
                "timeframe": x.get("timeframe"),
                "side": x.get("side"),
                "status": x.get("status"),
                "client_order_id": x.get("v4_entry_client_id"),
                "exchange_status": x.get("v4_entry_exchange_status"),
            }
            for x in terminal_unfilled[-20:]
        ],
    }


def import_v4_llm_open_positions(
    positions: list[dict[str, Any]],
    v4_positions_state: dict[str, Any],
    closed_identities: set[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """V4'te acik LLM kaynakli pozisyon var ama paper'da hicbir izi yoksa
    (pending kayit V4 dolumundan once supersede/expire/canceled_unfilled
    olarak terminal duruma dusunce olusan orphan) burada telafi edilir.

    import_v4_llm_closed_trades'in ACIK pozisyon esdegeri; ayni prensip:
    V4 gercegi tek kaynaktir, paper'in kendi ic yasam dongusu bunu
    kaybetse bile paper gorunumu V4 ile mutabik kalmalidir. Kanit
    (2026-07-12): DOGEUSDT/ARBUSDT watch-terfili pozisyonlari hizli
    art arda sinyal degisiminde (kovalama) pending kayit V4 dolumundan
    once supersede edildigi icin hem acilista hem kapaniste gorunmez
    kaliyordu.
    """
    tracked_identities = {
        str(p.get("v4_execution_identity") or "")
        for p in positions
        if p.get("v4_execution_identity")
    }
    recovered: list[dict[str, Any]] = []
    for row in v4_positions_state.get("positions") or []:
        if not isinstance(row, dict) or not row.get("position_open", True):
            continue
        plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
        execution_identity = str(plan.get("execution_identity") or "")
        mirror_source = str(plan.get("v4_mirror_source") or "")
        is_llm = execution_identity.startswith("llm_v4:") or mirror_source.startswith("llm_lab")
        if not is_llm or not execution_identity:
            continue
        if execution_identity in tracked_identities or execution_identity in closed_identities:
            continue
        symbol = str(plan.get("symbol") or row.get("symbol") or "").upper()
        timeframe = str(plan.get("timeframe") or row.get("timeframe") or "").lower()
        side = str(plan.get("side") or row.get("side") or "").lower()
        if not symbol or not timeframe or side not in {"long", "short"}:
            continue
        v4_pos_data = row.get("position") if isinstance(row.get("position"), dict) else {}
        entry = safe_float(v4_pos_data.get("entryPrice")) or safe_float(plan.get("entry"))
        qty = safe_float(v4_pos_data.get("positionAmt"))
        protection = row.get("protection") if isinstance(row.get("protection"), dict) else {}
        stop = safe_float(protection.get("current_stop")) or safe_float(plan.get("initial_stop") or plan.get("stop"))
        if entry <= 0 or stop <= 0:
            continue
        opened_at = plan.get("source_signal_created_at") or plan.get("created_at") or row.get("updated_at") or now_iso()
        new_pos = {
            "schema_version": "llm_paper_position_v1",
            "tracking_version": "llm_paper_v4_open_position_import_v1",
            "id": f"v4_open_import_{stable_hash(execution_identity)[:16]}",
            "source": "execution_layer_v4_position_state_orphan_import",
            "source_signal_id": execution_identity,
            "v4_execution_identity": execution_identity,
            "symbol": symbol,
            "timeframe": timeframe,
            "side": side,
            "status": "open",
            "paper_entry_state": "filled",
            "opened_at": opened_at,
            "filled_at": row.get("updated_at") or now_iso(),
            "entry": entry,
            "stop": stop,
            "initial_stop": safe_float(plan.get("initial_stop") or plan.get("stop")) or stop,
            "tp1": safe_float(plan.get("tp1")),
            "tp2": safe_float(plan.get("tp2")),
            "qty": qty,
            "confidence": plan.get("confidence"),
            "engine": plan.get("engine"),
            "entry_style": plan.get("entry_style"),
            "partial_tp1_pct": safe_float(plan.get("partial_tp1_pct"), 0.5),
            "partial_tp2_pct": safe_float(plan.get("partial_tp2_pct"), 0.5),
            "break_even_after_tp1": bool(plan.get("break_even_after_tp1", True)),
            "trailing_enabled": bool(plan.get("trailing_enabled", True)),
            "max_hold_minutes": int(plan.get("max_hold_minutes") or 60),
            "base_notional_usdt": plan.get("base_notional_usdt"),
            "effective_notional_usdt": plan.get("effective_notional_usdt"),
            "v4_entry_exchange_status": "FILLED_BY_POSITION_STATE_ORPHAN_RECOVERY",
            "v4_entry_state_source": "execution_layer_v4/runtime/positions_state.json#orphan_recovery",
            "v4_position_state": {
                "source": "execution_layer_v4/runtime/positions_state.json",
                "state": row.get("state"),
                "updated_at": row.get("updated_at"),
                "position": v4_pos_data,
            },
            "watch_candidate": plan.get("watch_candidate"),
            "writes_to_live_system": False,
        }
        positions.append(new_pos)
        tracked_identities.add(execution_identity)
        recovered.append(new_pos)
        emit_paper_event({
            "type": "v4_open_position_orphan_recovered",
            "position_id": new_pos["id"],
            "symbol": symbol,
            "timeframe": timeframe,
            "side": side,
            "execution_identity": execution_identity,
            "watch_candidate": bool(plan.get("watch_candidate")),
            "note": "V4 positions_state showed an open LLM-sourced position with no matching paper record (pending entry likely superseded/expired before V4 fill was confirmed); paper view reconciled to V4 truth.",
        })
    return positions, {
        "recovered": len(recovered),
        "recovered_identities": [p.get("v4_execution_identity") for p in recovered],
    }


def import_v4_llm_closed_trades() -> dict[str, Any]:
    existing_ids = {
        str(row.get("v4_closed_trade_id") or row.get("id") or "")
        for row in read_jsonl(PAPER_CLOSED, limit=5000)
    }
    imported: list[dict[str, Any]] = []
    imported_identities: set[str] = set()
    for row in read_jsonl(V4_CLOSED_TRADES, limit=1000):
        execution_identity = str(row.get("execution_identity") or "")
        is_llm = (
            execution_identity.startswith("llm_v4:")
            or str(row.get("source_label") or "").lower() == "llm"
            or str(row.get("strategy_source") or "").lower() == "llm_lab"
        )
        if not is_llm:
            continue
        v4_id = str(row.get("id") or "")
        if not v4_id:
            continue
        if v4_id in existing_ids:
            if execution_identity:
                imported_identities.add(execution_identity)
            continue
        entry = safe_float(row.get("entry_price") or row.get("plan_entry"))
        exit_price = safe_float(row.get("last_price") or row.get("trigger_price"))
        net = safe_float(row.get("net_pnl_usdt"))
        fee = safe_float(row.get("commission_usdt"))
        closed = {
            "schema_version": "llm_paper_position_v1",
            "tracking_version": "llm_paper_v4_closed_import_v1",
            "id": f"v4_import_{v4_id}",
            "v4_closed_trade_id": v4_id,
            "v4_execution_identity": execution_identity,
            "source": "execution_layer_v4_closed_trade_import",
            "source_label": row.get("source_label"),
            "symbol": row.get("symbol"),
            "timeframe": row.get("timeframe"),
            "side": row.get("side"),
            "status": "closed",
            "outcome": row.get("outcome"),
            "opened_at": row.get("opened_at"),
            "closed_at": row.get("closed_at") or row.get("updated_at") or now_iso(),
            "entry": entry,
            "exit": exit_price,
            "net_pnl": net,
            "gross_pnl": net + fee,
            "fee": fee,
            "engine": row.get("engine"),
            "entry_style": row.get("entry_style"),
            "entry_timing_label": row.get("entry_timing_label"),
            "pullback_required": row.get("pullback_required"),
            "v4_outcome_source": row.get("outcome_source"),
            "v4_stop_source": row.get("stop_source"),
            "v4_latency_seconds": row.get("latency_seconds"),
        }
        append_jsonl(PAPER_CLOSED, closed)
        emit_paper_event({
            "type": "v4_llm_closed_trade_imported",
            "position_id": closed["id"],
            "symbol": closed.get("symbol"),
            "timeframe": closed.get("timeframe"),
            "side": closed.get("side"),
            "outcome": closed.get("outcome"),
            "net_pnl": closed.get("net_pnl"),
            "v4_closed_trade_id": v4_id,
            "execution_identity": execution_identity,
        })
        imported.append(closed)
        existing_ids.add(v4_id)
        if execution_identity:
            imported_identities.add(execution_identity)
    return {
        "imported": len(imported),
        "imported_ids": [x.get("v4_closed_trade_id") for x in imported],
        "imported_execution_identities": sorted(imported_identities),
    }


def current_price(symbol: str, quotes: dict[str, Any], fallback: float) -> float:
    q = quotes.get(symbol) or {}
    bid = safe_float(q.get("best_bid"))
    ask = safe_float(q.get("best_ask"))
    return (bid + ask) / 2.0 if bid and ask else fallback


def risk_per_unit(side: str, entry: float, stop: float) -> float:
    if side == "long":
        return max(0.0, entry - stop)
    if side == "short":
        return max(0.0, stop - entry)
    return 0.0


def infer_initial_risk_per_unit(p: dict[str, Any], side: str, entry: float, current_stop: float, tp1: float = 0.0) -> float:
    stored = safe_float(p.get("initial_risk_per_unit"))
    if stored > 0:
        return stored
    initial_stop = safe_float(p.get("initial_stop"))
    risk = risk_per_unit(side, entry, initial_stop)
    if risk > 0:
        return risk
    risk = risk_per_unit(side, entry, current_stop)
    if risk > 0:
        return risk
    # Legacy positions may already have their stop moved to BE without keeping
    # the original stop. TP1 distance is the safest remaining R proxy.
    tp1_dist = abs(safe_float(tp1) - entry)
    return tp1_dist if tp1_dist > 0 else 0.0


def normalize_position_risk_state(p: dict[str, Any], side: str, entry: float, current_stop: float, tp1: float = 0.0) -> None:
    if safe_float(p.get("initial_stop")) <= 0 and risk_per_unit(side, entry, current_stop) > 0:
        p["initial_stop"] = current_stop
    risk = infer_initial_risk_per_unit(p, side, entry, current_stop, tp1)
    if risk > 0:
        p["initial_risk_per_unit"] = risk


def update_paper_excursion_metrics(
    p: dict[str, Any],
    side: str,
    entry: float,
    high: float,
    low: float,
    now: str,
) -> None:
    """Track MFE/MAE for LLM paper lifecycle without changing exits."""
    if entry <= 0 or high <= 0 or low <= 0 or side not in {"long", "short"}:
        return
    risk = infer_initial_risk_per_unit(p, side, entry, safe_float(p.get("stop")), safe_float(p.get("tp1")))
    if risk <= 0:
        return

    if side == "long":
        favorable_price = high
        adverse_price = low
        favorable_pct = ((favorable_price - entry) / entry) * 100.0
        adverse_pct = ((adverse_price - entry) / entry) * 100.0
        favorable_r = (favorable_price - entry) / risk
        adverse_r = (adverse_price - entry) / risk
    else:
        favorable_price = low
        adverse_price = high
        favorable_pct = ((entry - favorable_price) / entry) * 100.0
        adverse_pct = ((entry - adverse_price) / entry) * 100.0
        favorable_r = (entry - favorable_price) / risk
        adverse_r = (entry - adverse_price) / risk

    old_fav = safe_float(p.get("max_favorable_R"), -999999.0)
    if favorable_r > old_fav:
        p["max_favorable_price"] = favorable_price
        p["max_favorable_pct"] = round(favorable_pct, 6)
        p["max_favorable_R"] = round(favorable_r, 6)
        p["max_favorable_at"] = now

    old_adv = safe_float(p.get("max_adverse_R"), 999999.0)
    if adverse_r < old_adv:
        p["max_adverse_price"] = adverse_price
        p["max_adverse_pct"] = round(adverse_pct, 6)
        p["max_adverse_R"] = round(adverse_r, 6)
        p["max_adverse_at"] = now

    p["excursion_tracking_version"] = "llm_paper_excursion_v1"


def parse_epoch_ms(value: Any) -> int | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        return int(datetime.fromisoformat(text).timestamp() * 1000)
    except Exception:
        return None


def timeframe_seconds(timeframe: str) -> int | None:
    mapping = {"5m": 5 * 60, "15m": 15 * 60, "1h": 60 * 60, "4h": 4 * 60 * 60}
    return mapping.get(str(timeframe))


def signal_age_seconds(signal_created_at: str | None, cycle_started_at: str | None) -> float | None:
    signal_ms = parse_epoch_ms(signal_created_at) if signal_created_at else None
    cycle_ms = parse_epoch_ms(cycle_started_at) if cycle_started_at else None
    if signal_ms is None or cycle_ms is None:
        return None
    return max(0.0, (cycle_ms - signal_ms) / 1000.0)


def candle_acceptance_check(
    timeframe: str,
    config: dict[str, Any],
    cycle_started_at: str | None,
    signal_created_at: str | None = None,
) -> dict[str, Any]:
    cfg = config.get("candle_open_acceptance") if isinstance(config.get("candle_open_acceptance"), dict) else {}
    if not cfg.get("enabled", True):
        return {"allowed": True, "reason": "disabled"}
    tf_seconds = timeframe_seconds(timeframe)
    if tf_seconds is None:
        return {"allowed": True, "reason": "unknown_timeframe"}
    started_ms = parse_epoch_ms(cycle_started_at) if cycle_started_at else None
    if started_ms is None:
        return {"allowed": False, "reason": "missing_cycle_started_at"}
    signal_age = signal_age_seconds(signal_created_at, cycle_started_at)
    signal_freshness_windows = cfg.get("signal_freshness_seconds_by_timeframe") if isinstance(cfg.get("signal_freshness_seconds_by_timeframe"), dict) else {}
    freshness_window = signal_freshness_windows.get(str(timeframe))
    if signal_age is not None and freshness_window is not None:
        max_signal_age = safe_float(freshness_window, 0.0)
        allowed = signal_age <= max_signal_age if max_signal_age > 0 else True
        return {
            "allowed": allowed,
            "timeframe": timeframe,
            "signal_created_at": signal_created_at,
            "cycle_started_at": cycle_started_at,
            "signal_age_seconds": round(signal_age, 3),
            "max_signal_age_seconds": max_signal_age,
            "reason": "inside_signal_freshness_window" if allowed else "outside_signal_freshness_window",
            "mode": "signal_age_override",
        }
    windows = cfg.get("windows_seconds_by_timeframe") if isinstance(cfg.get("windows_seconds_by_timeframe"), dict) else {}
    window = windows.get(str(timeframe)) if isinstance(windows.get(str(timeframe)), dict) else {}
    min_sec = safe_float(window.get("min"), 0.0)
    max_sec = safe_float(window.get("max"), tf_seconds)
    phase_sec = (started_ms / 1000.0) % tf_seconds
    remaining_sec = tf_seconds - phase_sec
    # OPERATION INVARIANT: this is candle-open acceptance.  The previous
    # implementation accidentally used remaining_sec, which turned an
    # "opening window" into a "near-close window" and made early signals wait
    # until the move was already old.
    allowed = min_sec <= phase_sec <= max_sec
    return {
        "allowed": allowed,
        "timeframe": timeframe,
        "phase_seconds": round(phase_sec, 3),
        "remaining_seconds": round(remaining_sec, 3),
        "min_seconds": min_sec,
        "max_seconds": max_sec,
        "cycle_started_at": cycle_started_at,
        "reason": "inside_candle_open_window" if allowed else "outside_candle_open_window",
        "mode": "candle_open_window",
    }


def price_evidence_since_open(symbol: str, timeframe: str, opened_at: Any, fallback: float, after_ms: Any = None) -> dict[str, Any]:
    snap = read_json(MARKET_SNAPSHOT, {})
    tf_map = ((snap.get("symbols") or {}).get(symbol) or {})
    tracking_timeframe = "5m" if tf_map.get("5m") else timeframe
    bars = tf_map.get(tracking_timeframe) or []
    opened_ms = parse_epoch_ms(opened_at)
    if opened_ms is None:
        return {"high": fallback, "low": fallback, "source": "fallback_no_open_time"}
    cursor_ms = int(safe_float(after_ms, opened_ms - 1))
    cursor_ms = max(cursor_ms, opened_ms - 1)
    relevant = []
    for bar in bars:
        close_time = int(safe_float(bar.get("close_time"), 0))
        open_time = int(safe_float(bar.get("open_time"), 0))
        if close_time > cursor_ms or open_time > cursor_ms:
            relevant.append({
                "open_time": open_time,
                "close_time": close_time,
                "open": safe_float(bar.get("open")),
                "high": safe_float(bar.get("high")),
                "low": safe_float(bar.get("low")),
                "close": safe_float(bar.get("close")),
            })
    highs = [safe_float(b.get("high")) for b in relevant if safe_float(b.get("high")) > 0]
    lows = [safe_float(b.get("low")) for b in relevant if safe_float(b.get("low")) > 0]
    if not highs or not lows:
        return {"high": fallback, "low": fallback, "source": "fallback_no_bars"}
    return {
        "high": max(highs),
        "low": min(lows),
        "source": "collector_bars_since_open",
        "tracking_timeframe": tracking_timeframe,
        "bars": len(relevant),
        "ordered_bars": relevant[-200:],
        "opened_ms": opened_ms,
        "from_cursor_ms": cursor_ms,
        "last_processed_close_time": max(int(safe_float(b.get("close_time"), 0)) for b in relevant),
    }


def emit_paper_event(event: dict[str, Any]) -> None:
    row = {"schema_version": "llm_paper_lifecycle_event_v1", "event_at": now_iso(), **event}
    append_jsonl(PAPER_EVENTS, row)


def mark_tp1_and_be(p: dict[str, Any], side: str, entry: float, tp1: float, now: str, evidence: dict[str, Any]) -> None:
    if p.get("tp1_touched"):
        return
    normalize_position_risk_state(p, side, entry, safe_float(p.get("stop")), tp1)
    p["tp1_touched"] = True
    p["tp1_touched_at"] = now
    p["tp1_touch_price"] = tp1
    p["stop"] = entry
    p["be_active"] = True
    p["be_activated_at"] = now
    emit_paper_event({"type": "tp1_touched", "position_id": p.get("id"), "symbol": p.get("symbol"), "timeframe": p.get("timeframe"), "side": side, "price": tp1, "evidence": evidence})
    emit_paper_event({"type": "break_even_activated", "position_id": p.get("id"), "symbol": p.get("symbol"), "timeframe": p.get("timeframe"), "side": side, "new_stop": entry})


def apply_profit_lock(
    p: dict[str, Any],
    side: str,
    entry: float,
    favorable_price: float,
    now: str,
    evidence: dict[str, Any],
    config: dict[str, Any],
) -> None:
    profit_cfg = config.get("profit_lock") if isinstance(config.get("profit_lock"), dict) else {}
    if not profit_cfg.get("enabled", True):
        return
    current_stop = safe_float(p.get("stop"))
    risk = infer_initial_risk_per_unit(p, side, entry, current_stop, safe_float(p.get("tp1")))
    if risk <= 0 or favorable_price <= 0:
        return
    p["initial_risk_per_unit"] = risk
    open_profit = (favorable_price - entry) if side == "long" else (entry - favorable_price)
    if open_profit <= 0:
        return
    unrealized_r = open_profit / risk
    timeframe = str(p.get("timeframe") or "")
    tiers_by_tf = profit_cfg.get("tiers_by_timeframe") if isinstance(profit_cfg.get("tiers_by_timeframe"), dict) else {}
    tiers = tiers_by_tf.get(timeframe) if isinstance(tiers_by_tf.get(timeframe), list) else []
    if not tiers:
        return
    chosen: dict[str, Any] | None = None
    for tier in tiers:
        trigger_r = safe_float(tier.get("trigger_r"))
        if unrealized_r >= trigger_r:
            chosen = tier
    if chosen is None:
        return
    lock_r = safe_float(chosen.get("lock_r"))
    if lock_r >= unrealized_r:
        lock_r = max(0.01, unrealized_r * 0.5)
    candidate_stop = entry + (risk * lock_r) if side == "long" else entry - (risk * lock_r)
    min_improve = entry * (safe_float(profit_cfg.get("min_improve_bps"), 3.0) / 10000.0)
    improves = (
        candidate_stop > current_stop + min_improve and candidate_stop < favorable_price
        if side == "long"
        else candidate_stop < current_stop - min_improve and candidate_stop > favorable_price
    )
    if not improves:
        return
    p["stop"] = candidate_stop
    p["profit_lock_active"] = True
    p["profit_lock_activated_at"] = p.get("profit_lock_activated_at") or now
    p["profit_lock_updated_at"] = now
    p["profit_lock_stop"] = candidate_stop
    p["profit_lock_unrealized_r"] = round(unrealized_r, 6)
    p["profit_lock_locked_r"] = round(lock_r, 6)
    p["profit_lock_tier"] = str(chosen.get("name") or "locked")
    emit_paper_event({
        "type": "profit_lock_updated",
        "position_id": p.get("id"),
        "symbol": p.get("symbol"),
        "timeframe": p.get("timeframe"),
        "side": side,
        "new_stop": candidate_stop,
        "unrealized_r": round(unrealized_r, 6),
        "locked_r": round(lock_r, 6),
        "tier": p.get("profit_lock_tier"),
        "evidence": {
            "source": evidence.get("source"),
            "tracking_timeframe": evidence.get("tracking_timeframe"),
            "bars": evidence.get("bars"),
        },
    })


def lifecycle_decision(
    p: dict[str, Any],
    side: str,
    entry: float,
    stop: float,
    tp1: float,
    tp2: float,
    now: str,
    evidence: dict[str, Any],
    config: dict[str, Any],
) -> tuple[str | None, float | None]:
    bars = evidence.get("ordered_bars") if isinstance(evidence.get("ordered_bars"), list) else []
    if not bars:
        return None, None
    current_stop = stop
    for bar in bars:
        high = safe_float(bar.get("high"))
        low = safe_float(bar.get("low"))
        update_paper_excursion_metrics(p, side, entry, high, low, now)
        if side == "long":
            if high >= tp2:
                mark_tp1_and_be(p, side, entry, tp1, now, evidence)
                return "tp2", tp2
            if low <= current_stop:
                if p.get("profit_lock_active"):
                    return "profit_lock", current_stop
                return ("be_stop" if p.get("be_active") else "stop"), current_stop
            if high >= tp1:
                mark_tp1_and_be(p, side, entry, tp1, now, evidence)
            if p.get("be_active"):
                current_stop = safe_float(p.get("stop"), entry)
            apply_profit_lock(p, side, entry, high, now, evidence, config)
            current_stop = safe_float(p.get("stop"), current_stop)
        else:
            if low <= tp2:
                mark_tp1_and_be(p, side, entry, tp1, now, evidence)
                return "tp2", tp2
            if high >= current_stop:
                if p.get("profit_lock_active"):
                    return "profit_lock", current_stop
                return ("be_stop" if p.get("be_active") else "stop"), current_stop
            if low <= tp1:
                mark_tp1_and_be(p, side, entry, tp1, now, evidence)
            if p.get("be_active"):
                current_stop = safe_float(p.get("stop"), entry)
            apply_profit_lock(p, side, entry, low, now, evidence, config)
            current_stop = safe_float(p.get("stop"), current_stop)
    return None, None






def realized_pnl_with_partial_tp(
    side: str,
    entry: float,
    exit_price: float,
    tp1: float,
    qty: float,
    fee_rate: float,
    outcome: str,
    tp1_touched: bool,
    tp1_pct: float = 0.5,
) -> dict[str, Any]:
    qty_abs = abs(qty)
    if qty_abs <= 0 or entry <= 0 or exit_price <= 0:
        return {
            "gross_pnl": 0.0,
            "fee": 0.0,
            "net_pnl": 0.0,
            "realized_legs": [],
            "accounting_version": "llm_paper_partial_tp_v1_invalid",
        }
    use_partial = bool(tp1_touched or outcome == "tp2") and tp1 > 0
    first_pct = max(0.0, min(1.0, tp1_pct if use_partial else 0.0))
    second_pct = 1.0 - first_pct

    def leg_pnl(close_price: float, pct: float) -> float:
        leg_qty = qty_abs * pct
        if side == "long":
            return (close_price - entry) * leg_qty
        return (entry - close_price) * leg_qty

    legs = []
    gross = 0.0
    exit_fee = 0.0
    if first_pct > 0:
        pnl1 = leg_pnl(tp1, first_pct)
        fee1 = abs(tp1 * qty_abs * first_pct) * fee_rate
        legs.append({"name": "tp1_partial", "price": tp1, "pct": first_pct, "gross_pnl": pnl1, "fee": fee1})
        gross += pnl1
        exit_fee += fee1
    if second_pct > 0:
        pnl2 = leg_pnl(exit_price, second_pct)
        fee2 = abs(exit_price * qty_abs * second_pct) * fee_rate
        legs.append({"name": outcome, "price": exit_price, "pct": second_pct, "gross_pnl": pnl2, "fee": fee2})
        gross += pnl2
        exit_fee += fee2

    entry_fee = abs(entry * qty_abs) * fee_rate
    fee = entry_fee + exit_fee
    return {
        "gross_pnl": gross,
        "fee": fee,
        "net_pnl": gross - fee,
        "entry_fee": entry_fee,
        "exit_fee": exit_fee,
        "realized_legs": legs,
        "accounting_version": "llm_paper_partial_tp_v1",
    }
def update_paper_trades(signals: list[dict[str, Any]], config: dict[str, Any], cycle_started_at: str | None = None, evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    quotes = read_json(QUOTE_SNAPSHOT, {}).get("quotes", {})
    positions, v4_entry_sync = sync_v4_entry_state_for_paper_positions(load_positions(), config=config)
    v4_positions_state = read_json(V4_POSITIONS_STATE, {})
    v4_open_positions = v4_positions_state.get("positions") or []
    v4_lifecycle_report = read_json(V4_LIFECYCLE_REPORT, {})
    v4_open_orders = v4_lifecycle_report.get("open_orders") or []
    missed_watch_seed = seed_missed_entry_watch_from_lifecycle(config)
    v4_closed_import = import_v4_llm_closed_trades()
    # Read all closed trade identities to prune positions robustly
    closed_identities = {
        str(row.get("v4_execution_identity") or "")
        for row in read_jsonl(PAPER_CLOSED, limit=5000)
        if row.get("v4_execution_identity")
    }
    if closed_identities:
        positions = [
            p for p in positions
            if str(p.get("v4_execution_identity") or "") not in closed_identities
        ]
    positions, v4_open_import = import_v4_llm_open_positions(positions, v4_positions_state, closed_identities)
    closed_now = []
    fee_rate = safe_float(config.get("fee_rate"), 0.0005)
    now = now_iso()
    skill_orders_created = 0
    journals_created = 0

    still_open = []
    open_skips: list[dict[str, Any]] = []
    for p in positions:
        # Reconcile all V4-managed positions (open or pending) against exchange reality
        sid = str(p.get("source_signal_id") or p.get("id") or "")
        status = str(p.get("status") or "").lower()
        side = p.get("side")
        entry = safe_float(p.get("entry"))
        stop = safe_float(p.get("stop"))
        tp1 = safe_float(p.get("tp1"))
        tp2 = safe_float(p.get("tp2"))
        qty = safe_float(p.get("qty"))
        px = current_price(p["symbol"], quotes, safe_float(p.get("last_price") or entry))
        normalize_position_risk_state(p, side, entry, stop, tp1)
        evidence = price_evidence_since_open(str(p.get("symbol")), str(p.get("timeframe")), p.get("opened_at"), px, p.get("lifecycle_cursor_ms"))
        high = safe_float(evidence.get("high"), px)
        low = safe_float(evidence.get("low"), px)

        v4_managed = bool(
            p.get("v4_execution_identity")
            or p.get("v4_entry_client_id")
            or p.get("v4_position_state")
            or p.get("v4_entry_exchange_status")
            or str(p.get("v4_entry_state") or "").lower() in {"filled", "protected_open", "open"}
            or str(p.get("source_detail") or "").startswith("llm_lab_paper")
        )
        if v4_managed:
            # Check if active position is open on exchange
            v4_still_open = False
            for v4_pos in v4_open_positions:
                if not isinstance(v4_pos, dict) or not v4_pos.get("position_open", True):
                    continue
                v4_plan = v4_pos.get("plan_snapshot") if isinstance(v4_pos.get("plan_snapshot"), dict) else {}
                v4_sid = signal_id_from_v4_plan(v4_plan)
                if v4_sid and v4_sid == sid:
                    v4_still_open = True
                    break
                v4_symbol = str(v4_pos.get("symbol") or "").upper()
                v4_tf = str(v4_pos.get("timeframe") or "").lower()
                v4_side = str(v4_pos.get("side") or "").lower()
                if (
                    v4_symbol == str(p.get("symbol") or "").upper()
                    and v4_tf == str(p.get("timeframe") or "").lower()
                    and v4_side == str(p.get("side") or "").lower()
                ):
                    v4_still_open = True
                    break

            # Check if active entry order is pending on exchange
            v4_order_active = False
            p_client_id = str(p.get("v4_entry_client_id") or "")
            for v4_ord in v4_open_orders:
                if not isinstance(v4_ord, dict):
                    continue
                v4_cid = str(v4_ord.get("clientOrderId") or "")
                if p_client_id and v4_cid and v4_cid == p_client_id:
                    v4_order_active = True
                    break
                v4_symbol = str(v4_ord.get("symbol") or "").upper()
                v4_side = "long" if str(v4_ord.get("side") or "").upper() == "BUY" else "short"
                if (
                    v4_symbol == str(p.get("symbol") or "").upper()
                    and v4_side == str(p.get("side") or "").lower()
                ):
                    v4_order_active = True
                    break

            if not v4_still_open and not v4_order_active:
                # Exchange position and entry order are both closed/canceled.
                # Force close/cancel on paper layer to stay synced with V4 UI.
                if status in {"pending_entry", "entry_submitted"}:
                    outcome = "v4_entry_canceled_unfilled"
                    p["status"] = outcome
                    p["outcome"] = outcome
                    p["closed_at"] = now
                    p["v4_entry_exchange_status"] = "CANCELED_BY_SYNC_FALLBACK"
                    p["close_evidence"] = {
                        "source": "v4_positions_state_sync_fallback",
                        "note": "Entry order was canceled or not found on exchange; canceled via sync fallback.",
                    }
                    record_missed_entry_watch(p, outcome=outcome, exchange_status="CANCELED", executed_qty=0, config=config)
                    emit_paper_event({
                        "type": outcome,
                        "position_id": p.get("id"),
                        "symbol": p.get("symbol"),
                        "timeframe": p.get("timeframe"),
                        "side": side,
                        "note": "Entry canceled via V4 sync fallback because no active order/position was found on exchange."
                    })
                else:
                    outcome = "v4_sync_forced_close"
                    exit_price = px
                    pnl = realized_pnl_with_partial_tp(
                        side=side,
                        entry=entry,
                        exit_price=exit_price,
                        tp1=tp1,
                        qty=qty,
                        fee_rate=fee_rate,
                        outcome=outcome,
                        tp1_touched=bool(p.get("tp1_touched")),
                        tp1_pct=safe_float(p.get("partial_tp1_pct"), 0.5),
                    )
                    closed = dict(p)
                    closed.update({
                        "tracking_version": "llm_paper_tracker_v3_v4_sync_forced_close",
                        "closed_at": now,
                        "exit": exit_price,
                        "mark_at_close": px,
                        "outcome": outcome,
                        "gross_pnl": pnl["gross_pnl"],
                        "fee": pnl["fee"],
                        "net_pnl": pnl["net_pnl"],
                        "entry_fee": pnl.get("entry_fee"),
                        "exit_fee": pnl.get("exit_fee"),
                        "realized_legs": pnl.get("realized_legs"),
                        "accounting_version": pnl.get("accounting_version"),
                        "status": "closed",
                        "close_evidence": {
                            "source": "v4_positions_state_sync_fallback",
                            "note": "Position was closed on V4/exchange; closed via V4 positions state sync fallback to sync UI.",
                            "exchange_write_events_checked": True
                        },
                        "tp1_touched": bool(p.get("tp1_touched")),
                        "be_active": bool(p.get("be_active")),
                        "profit_lock_active": bool(p.get("profit_lock_active")),
                        "profit_lock_stop": p.get("profit_lock_stop"),
                        "profit_lock_locked_r": p.get("profit_lock_locked_r"),
                        "profit_lock_tier": p.get("profit_lock_tier"),
                    })
                    journal = build_post_trade_journal(closed)
                    if isinstance(journal, dict):
                        closed["post_trade_journal"] = journal
                        journals_created += 1
                    append_jsonl(PAPER_CLOSED, closed)
                    emit_paper_event({
                        "type": "v4_sync_forced_close",
                        "position_id": p.get("id"),
                        "symbol": p.get("symbol"),
                        "timeframe": p.get("timeframe"),
                        "side": side,
                        "outcome": outcome,
                        "exit": exit_price,
                        "net_pnl": pnl["net_pnl"],
                        "gross_pnl": pnl["gross_pnl"],
                        "fee": pnl["fee"],
                        "note": "Closed via V4 positions state sync fallback because exchange position is closed."
                    })
                    closed_now.append(closed)
                continue

            if v4_still_open:
                mark_paper_entry_filled(p, exchange_status="FILLED_BY_POSITION_STATE")
                p["last_price"] = px
                p["last_high_since_open"] = high
                p["last_low_since_open"] = low
                p["price_evidence_source"] = evidence.get("source")
                p["paper_lifecycle_source_of_truth"] = "v4_closed_trade_import"
                p["paper_lifecycle_note"] = "V4-managed LLM position; paper bars must not synthesize close/profit-lock while exchange is source of truth."
                if safe_float(evidence.get("last_processed_close_time")) > 0:
                    p["lifecycle_cursor_ms"] = int(safe_float(evidence.get("last_processed_close_time")))
                p["unrealized_pnl"] = (px - entry) * qty if side == "long" else (entry - px) * abs(qty)
                p["updated_at"] = now
                still_open.append(p)
                continue

        # Handle normal paper transitions if not V4 managed or still waiting for first filled signal
        if (
            str(p.get("status") or "").lower() == "open"
            and str(p.get("paper_entry_state") or "").lower() == "waiting_v4_fill"
            and p.get("filled_at")
        ):
            p["paper_entry_state"] = "filled"
            p["pending_entry_note"] = "V4/exchange fill evidence observed; paper lifecycle and PnL accounting are active."
        if (
            str(p.get("status") or "").lower() == "open"
            and str(p.get("paper_entry_state") or "").lower() == "waiting_v4_fill"
            and not p.get("filled_at")
        ):
            p["status"] = "entry_submitted" if p.get("v4_entry_client_id") else "pending_entry"
            p["pending_entry_note"] = p.get("pending_entry_note") or "Waiting for V4/exchange fill before paper lifecycle and PnL accounting."
        if paper_entry_pending_status(p.get("status")):
            p["last_price"] = px
            p["updated_at"] = now
            p["pending_entry_note"] = "Waiting for V4/exchange fill before paper lifecycle and PnL accounting."
            still_open.append(p)
            continue
        if str(p.get("status") or "").lower() != "open":
            continue
        exit_reason, exit_price = lifecycle_decision(p, side, entry, stop, tp1, tp2, now, evidence, config)
        if exit_price is None:
            exit_price = px
        p["last_price"] = px
        p["last_high_since_open"] = high
        p["last_low_since_open"] = low
        p["price_evidence_source"] = evidence.get("source")
        if safe_float(evidence.get("last_processed_close_time")) > 0:
            p["lifecycle_cursor_ms"] = int(safe_float(evidence.get("last_processed_close_time")))
        p["unrealized_pnl"] = (px - entry) * qty if side == "long" else (entry - px) * abs(qty)
        p["updated_at"] = now
        if exit_reason:
            pnl = realized_pnl_with_partial_tp(
                side=side,
                entry=entry,
                exit_price=exit_price,
                tp1=tp1,
                qty=qty,
                fee_rate=fee_rate,
                outcome=exit_reason,
                tp1_touched=bool(p.get("tp1_touched")),
                tp1_pct=safe_float(p.get("partial_tp1_pct"), 0.5),
            )
            closed = dict(p)
            closed.update({
                "tracking_version": "llm_paper_tracker_v3_partial_tp_accounting",
                "closed_at": now,
                "exit": exit_price,
                "mark_at_close": px,
                "outcome": exit_reason,
                "gross_pnl": pnl["gross_pnl"],
                "fee": pnl["fee"],
                "net_pnl": pnl["net_pnl"],
                "entry_fee": pnl.get("entry_fee"),
                "exit_fee": pnl.get("exit_fee"),
                "realized_legs": pnl.get("realized_legs"),
                "accounting_version": pnl.get("accounting_version"),
                "status": "closed",
                "close_evidence": evidence,
                "tp1_touched": bool(p.get("tp1_touched")),
                "be_active": bool(p.get("be_active")),
                "profit_lock_active": bool(p.get("profit_lock_active")),
                "profit_lock_stop": p.get("profit_lock_stop"),
                "profit_lock_locked_r": p.get("profit_lock_locked_r"),
                "profit_lock_tier": p.get("profit_lock_tier"),
            })
            journal = build_post_trade_journal(closed)
            if isinstance(journal, dict):
                closed["post_trade_journal"] = journal
                journals_created += 1
            append_jsonl(PAPER_CLOSED, closed)
            emit_paper_event({"type": "closed", "position_id": p.get("id"), "symbol": p.get("symbol"), "timeframe": p.get("timeframe"), "side": side, "outcome": exit_reason, "exit": exit_price, "net_pnl": pnl["net_pnl"], "gross_pnl": pnl["gross_pnl"], "fee": pnl["fee"], "evidence": evidence})
            closed_now.append(closed)
        else:
            still_open.append(p)

    committee_cfg = config.get("trade_committee") if isinstance(config.get("trade_committee"), dict) else {}
    lab_policy_cfg = committee_cfg.get("lab_policy") if isinstance(committee_cfg.get("lab_policy"), dict) else {}
    lab_policy_enabled = bool(lab_policy_cfg.get("enabled", False))
    max_open_source = lab_policy_cfg if lab_policy_enabled else config
    max_open = int(max_open_source.get("max_open_positions", config.get("max_open_positions", 8)) or 0)
    max_by_tf = (
        lab_policy_cfg.get("max_open_positions_per_timeframe")
        if lab_policy_enabled and isinstance(lab_policy_cfg.get("max_open_positions_per_timeframe"), dict)
        else config.get("max_open_positions_per_timeframe")
    )
    if not isinstance(max_by_tf, dict):
        max_by_tf = {}
    allow_same_reentry = bool(lab_policy_cfg.get("allow_same_symbol_timeframe_side_reentry", False)) if lab_policy_enabled else False
    tf_open_counts: dict[str, int] = {}
    for p in still_open:
        tf_key = str(p.get("timeframe") or "")
        tf_open_counts[tf_key] = tf_open_counts.get(tf_key, 0) + 1
    pending_by_key = {
        (p["symbol"], p["timeframe"], p["side"]): p
        for p in still_open
        if paper_entry_pending_status(p.get("status"))
    }
    pending_by_symbol_tf = {
        (p["symbol"], p["timeframe"]): p
        for p in still_open
        if paper_entry_pending_status(p.get("status"))
    }
    open_keys = {(p["symbol"], p["timeframe"], p["side"]) for p in still_open}
    now_ms = parse_epoch_ms(now) or int(time.time() * 1000)

    def apply_pending_recheck_forces(signal: dict[str, Any], recheck: dict[str, Any]) -> dict[str, Any]:
        if not recheck.get("force_entry_style") and not recheck.get("force_entry"):
            return signal
        forced = dict(signal)
        if recheck.get("force_entry_style"):
            forced["entry_style"] = recheck.get("force_entry_style")
            forced["entry_timing_label"] = recheck.get("force_entry_reason") or forced.get("entry_timing_label")
        if safe_float(recheck.get("force_entry")) > 0:
            forced["entry"] = safe_float(recheck.get("force_entry"))
        reasons = forced.get("reason") if isinstance(forced.get("reason"), list) else [str(forced.get("reason") or "")]
        force_reason = str(recheck.get("force_entry_reason") or "")
        if force_reason and force_reason not in reasons:
            reasons.append(force_reason)
        forced["reason"] = [r for r in reasons if r]
        forced["pending_entry_recheck_force"] = recheck
        return forced

    def signal_is_non_exportable_fallback(signal: dict[str, Any]) -> bool:
        if bool(config.get("open_fallback_signals_as_pending", False)):
            return False
        reason_value = signal.get("reason")
        if isinstance(reason_value, list):
            reason_text = "|".join(str(x) for x in reason_value)
        else:
            reason_text = str(reason_value or "")
        meta = signal.get("raw_llm_meta") if isinstance(signal.get("raw_llm_meta"), dict) else {}
        fallback = meta.get("_lab_exploration_fallback") if isinstance(meta.get("_lab_exploration_fallback"), dict) else {}
        return bool(fallback.get("used") or "lab_exploration_fallback" in reason_text.lower() or "fallback" in reason_text.lower())

    def retire_pending_for_reentry(pending_match: dict[str, Any], replacement: dict[str, Any], recheck: dict[str, Any], event_type: str, note: str) -> None:
        nonlocal still_open
        pending_match["status"] = "v4_entry_superseded_unsubmitted"
        pending_match["outcome"] = "v4_entry_superseded_unsubmitted"
        pending_match["closed_at"] = now
        pending_match["pending_entry_recheck"] = recheck
        emit_paper_event({
            "type": event_type,
            "position_id": pending_match.get("id"),
            "symbol": pending_match.get("symbol"),
            "timeframe": pending_match.get("timeframe"),
            "side": pending_match.get("side"),
            "pending_entry_recheck": recheck,
            "replacement_signal_id": replacement.get("id"),
            "replacement_side": replacement.get("side"),
            "note": note,
        })
        old_key = (pending_match.get("symbol"), pending_match.get("timeframe"), pending_match.get("side"))
        old_symbol_tf = (pending_match.get("symbol"), pending_match.get("timeframe"))
        still_open = [p for p in still_open if p is not pending_match]
        open_keys.discard(old_key)
        pending_by_key.pop(old_key, None)
        pending_by_symbol_tf.pop(old_symbol_tf, None)
        tf_key = str(pending_match.get("timeframe") or "")
        tf_open_counts[tf_key] = max(0, tf_open_counts.get(tf_key, 0) - 1)

    def evidence_row_by_symbol_tf() -> dict[tuple[str, str], dict[str, Any]]:
        payload = evidence if isinstance(evidence, dict) else read_json(EVIDENCE_LATEST, {})
        out: dict[tuple[str, str], dict[str, Any]] = {}
        rows = (payload.get("candidates") or []) + (payload.get("watch_scan_rows") or [])
        for row in rows:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol") or "").upper()
            timeframe = str(row.get("timeframe") or row.get("tf") or "").lower()
            if not symbol or not timeframe:
                continue
            existing = out.get((symbol, timeframe))
            if not existing or safe_float(row.get("rank_score")) > safe_float(existing.get("rank_score")):
                out[(symbol, timeframe)] = row
        return out

    def live_recheck_signal_from_pending(pending_match: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        side = str(row.get("side") or pending_match.get("side") or "").lower()
        market_last = safe_float(row.get("last")) or safe_float(row.get("mark")) or safe_float(pending_match.get("last_price")) or safe_float(pending_match.get("entry"))
        current_state = str(row.get("entry_timing_state") or row.get("current_bar_state") or "")
        reasons = pending_match.get("reason") if isinstance(pending_match.get("reason"), list) else [str(pending_match.get("reason") or "")]
        live_reasons = [
            "pending_entry_live_evidence_recheck",
            current_state,
            str(row.get("formation_timing_state") or ""),
            f"volume:{max(safe_float(row.get('current_bar_volume_ratio')), safe_float(row.get('volume_ratio'))):.3f}",
        ]
        signal = {
            "id": f"live_recheck_{pending_match.get('id') or stable_hash(pending_match)}",
            "symbol": str(pending_match.get("symbol") or row.get("symbol") or "").upper(),
            "timeframe": str(pending_match.get("timeframe") or row.get("timeframe") or "").lower(),
            "side": side,
            "entry": market_last,
            "market_last": market_last,
            "last": market_last,
            "stop": pending_match.get("stop"),
            "tp1": pending_match.get("tp1"),
            "tp2": pending_match.get("tp2"),
            "confidence": max(safe_float(pending_match.get("confidence")), safe_float(row.get("confidence")), 0.68),
            "entry_style": "market",
            "entry_timing_label": "pending_entry_live_evidence_recheck",
            "reason": [x for x in reasons + live_reasons if x],
            "setup_type": pending_match.get("setup_type"),
            "formation_timing_state": row.get("formation_timing_state"),
            "opening_impulse_direction": row.get("opening_impulse_direction"),
            "entry_timing_state": current_state,
            "current_bar_state": current_state,
            "current_bar_volume_ratio": row.get("current_bar_volume_ratio"),
            "volume_ratio": row.get("volume_ratio"),
            "overbought_oversold_state": row.get("overbought_oversold_state"),
            "same_direction_chase_allowed": row.get("same_direction_chase_allowed", True),
            "same_direction_chase_blocked_side": row.get("same_direction_chase_blocked_side"),
            "reversal_candidate_side": row.get("reversal_candidate_side"),
            "exhaustion_reversal_direction": row.get("exhaustion_reversal_direction"),
        }
        return signal

    def pending_recheck_fallback_row(pending_match: dict[str, Any]) -> dict[str, Any] | None:
        symbol = str(pending_match.get("symbol") or "").upper()
        timeframe = str(pending_match.get("timeframe") or "").lower()
        side = str(pending_match.get("side") or "").lower()
        entry = safe_float(pending_match.get("entry"))
        last = current_price(symbol, quotes, safe_float(pending_match.get("last_price") or entry))
        if not symbol or not timeframe or side not in {"long", "short"} or entry <= 0 or last <= 0:
            return None
        risk_profile = pending_match.get("risk_profile") if isinstance(pending_match.get("risk_profile"), dict) else {}
        metrics = risk_profile.get("metrics") if isinstance(risk_profile.get("metrics"), dict) else {}
        contract = pending_match.get("llm_profile_strength_contract")
        if not isinstance(contract, dict):
            contract = risk_profile.get("llm_profile_strength_contract")
        context = contract.get("context") if isinstance(contract, dict) and isinstance(contract.get("context"), dict) else {}
        reason = pending_match.get("reason") if isinstance(pending_match.get("reason"), list) else [str(pending_match.get("reason") or "")]
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "side": side,
            "last": last,
            "mark": last,
            "confidence": pending_match.get("confidence"),
            "formation_timing_state": context.get("formation_timing_state") or pending_match.get("formation_timing_state"),
            "opening_impulse_direction": context.get("opening_impulse_direction") or pending_match.get("opening_impulse_direction"),
            "entry_timing_state": "quote_fallback_pending_recheck",
            "current_bar_state": "quote_fallback_pending_recheck",
            "current_bar_volume_ratio": metrics.get("live_volume_ratio") or metrics.get("current_bar_volume_ratio"),
            "volume_ratio": metrics.get("volume_ratio"),
            "overbought_oversold_state": context.get("overbought_oversold_state") or pending_match.get("overbought_oversold_state"),
            "same_direction_chase_allowed": pending_match.get("same_direction_chase_allowed", True),
            "same_direction_chase_blocked_side": pending_match.get("same_direction_chase_blocked_side"),
            "reversal_candidate_side": pending_match.get("reversal_candidate_side"),
            "exhaustion_reversal_direction": pending_match.get("exhaustion_reversal_direction") or context.get("exhaustion_reversal_direction"),
            "reason": reason + ["quote_fallback_pending_recheck"],
        }

    live_recheck_by_key = evidence_row_by_symbol_tf()
    signal_keys = {(str(s.get("symbol") or "").upper(), str(s.get("timeframe") or "").lower(), str(s.get("side") or "").lower()) for s in signals}
    live_recheck_signals: list[dict[str, Any]] = []
    for pending_match in list(pending_by_key.values()):
        pkey = (
            str(pending_match.get("symbol") or "").upper(),
            str(pending_match.get("timeframe") or "").lower(),
            str(pending_match.get("side") or "").lower(),
        )
        # Cutover guard (2026-07-14): tradeable_timeframes'ten cikarilan bir timeframe'in
        # in-flight pending girisi kalmissa yeniden onaylanmaz; mevcut cancel mekanizmasiyla iptal edilir.
        if request_pending_timeframe_cutover_cancel(pending_match, config, now):
            emit_paper_event({
                "type": "pending_entry_cancel_timeframe_not_tradeable",
                "position_id": pending_match.get("id"),
                "symbol": pending_match.get("symbol"),
                "timeframe": pending_match.get("timeframe"),
                "side": pending_match.get("side"),
                "note": "Tradeable timeframe policy changed; stale pending entry cancelled at cutover.",
            })
            continue
        if pkey in signal_keys:
            continue
        row = live_recheck_by_key.get((pkey[0], pkey[1]))
        if not row:
            row = pending_recheck_fallback_row(pending_match)
        if not row:
            continue
        synthetic = live_recheck_signal_from_pending(pending_match, row)
        recheck = pending_entry_recheck_decision(pending_match, synthetic, config)
        action = str(recheck.get("action") or "")
        if action == "replace_unsubmitted_pending":
            live_recheck_signals.append(apply_pending_recheck_forces(synthetic, recheck))
            emit_paper_event({
                "type": "pending_entry_live_recheck_replace_queued",
                "position_id": pending_match.get("id"),
                "symbol": pending_match.get("symbol"),
                "timeframe": pending_match.get("timeframe"),
                "side": pending_match.get("side"),
                "pending_entry_recheck": recheck,
                "note": "Existing pending entry was re-evaluated from live evidence without waiting for a fresh LLM signal.",
            })
        elif action == "request_cancel_before_reentry" and not pending_match.get("v4_cancel_requested"):
            pending_match["v4_cancel_requested"] = True
            pending_match["v4_cancel_requested_at"] = now
            pending_match["v4_cancel_reason"] = "pending_entry_live_evidence_recheck_upgrade_requires_cancel"
            pending_match["pending_entry_recheck"] = recheck
            pending_match["pending_entry_live_recheck"] = {
                "symbol": synthetic.get("symbol"),
                "timeframe": synthetic.get("timeframe"),
                "side": synthetic.get("side"),
                "market_last": synthetic.get("market_last"),
                "entry_timing_state": synthetic.get("entry_timing_state"),
                "formation_timing_state": synthetic.get("formation_timing_state"),
                "current_bar_volume_ratio": synthetic.get("current_bar_volume_ratio"),
                "volume_ratio": synthetic.get("volume_ratio"),
            }
            emit_paper_event({
                "type": "pending_entry_live_recheck_cancel_requested",
                "position_id": pending_match.get("id"),
                "symbol": pending_match.get("symbol"),
                "timeframe": pending_match.get("timeframe"),
                "side": pending_match.get("side"),
                "client_order_id": pending_match.get("v4_entry_client_id"),
                "pending_entry_recheck": recheck,
                "note": "Submitted limit must be canceled because live evidence shows missed follow-through or reversal.",
            })
    if live_recheck_signals:
        signals = live_recheck_signals + signals

    for s in signals:
        if signal_is_non_exportable_fallback(s):
            emit_paper_event({
                "type": "paper_research_signal_not_exportable",
                "position_id": s.get("id"),
                "symbol": s.get("symbol"),
                "timeframe": s.get("timeframe"),
                "side": s.get("side"),
                "reason": "fallback_signal_not_exportable_to_v4",
                "note": "Fallback/research-only signal is not opened as pending_entry because V4 mirror policy does not export fallback signals.",
            })
            open_skips.append({
                "symbol": s.get("symbol"),
                "timeframe": s.get("timeframe"),
                "side": s.get("side"),
                "reason": "fallback_signal_not_exportable_to_v4",
            })
            continue
        key = (s["symbol"], s["timeframe"], s["side"])
        pending_match = pending_by_key.get(key)
        symbol_tf_key = (s["symbol"], s["timeframe"])
        opposite_pending = pending_by_symbol_tf.get(symbol_tf_key)
        if opposite_pending and str(opposite_pending.get("side") or "") != str(s.get("side") or "") and not allow_same_reentry:
            recheck = pending_entry_recheck_decision(opposite_pending, s, config)
            action = str(recheck.get("action") or "")
            if action == "replace_unsubmitted_pending":
                s = apply_pending_recheck_forces(s, recheck)
                retire_pending_for_reentry(
                    opposite_pending,
                    s,
                    recheck,
                    "v4_entry_superseded_by_opposite_reversal",
                    "Pending entry was replaced by confirmed opposite-side reversal evidence.",
                )
            elif action == "request_cancel_before_reentry":
                opposite_pending["v4_cancel_requested"] = True
                opposite_pending["v4_cancel_requested_at"] = now
                opposite_pending["v4_cancel_reason"] = "pending_entry_recheck_opposite_reversal_requires_cancel"
                opposite_pending["pending_entry_recheck"] = recheck
                emit_paper_event({
                    "type": "pending_entry_recheck_opposite_cancel_requested",
                    "position_id": opposite_pending.get("id"),
                    "symbol": opposite_pending.get("symbol"),
                    "timeframe": opposite_pending.get("timeframe"),
                    "side": opposite_pending.get("side"),
                    "client_order_id": opposite_pending.get("v4_entry_client_id"),
                    "pending_entry_recheck": recheck,
                    "replacement_signal_id": s.get("id"),
                    "replacement_side": s.get("side"),
                    "note": "Submitted opposite pending limit must be canceled before reversal entry.",
                })
                open_skips.append({"symbol": s.get("symbol"), "timeframe": s.get("timeframe"), "side": s.get("side"), "reason": "opposite_pending_entry_cancel_requested_before_reentry", "pending_entry_recheck": recheck})
                continue
            else:
                open_skips.append({"symbol": s.get("symbol"), "timeframe": s.get("timeframe"), "side": s.get("side"), "reason": "opposite_pending_entry_kept", "pending_entry_recheck": recheck})
                continue
            key = (s["symbol"], s["timeframe"], s["side"])
            pending_match = pending_by_key.get(key)
        if pending_match and not allow_same_reentry:
            recheck = pending_entry_recheck_decision(pending_match, s, config)
            action = str(recheck.get("action") or "")
            if action == "replace_unsubmitted_pending":
                s = apply_pending_recheck_forces(s, recheck)
                retire_pending_for_reentry(
                    pending_match,
                    s,
                    recheck,
                    "v4_entry_superseded_unsubmitted",
                    "Pending entry had not reached V4; stronger new-cycle signal replaces it.",
                )
                key = (s["symbol"], s["timeframe"], s["side"])
            elif action == "request_cancel_before_reentry":
                pending_match["v4_cancel_requested"] = True
                pending_match["v4_cancel_requested_at"] = now
                pending_match["v4_cancel_reason"] = "pending_entry_recheck_upgrade_requires_cancel"
                pending_match["pending_entry_recheck"] = recheck
                emit_paper_event({
                    "type": "pending_entry_recheck_cancel_requested",
                    "position_id": pending_match.get("id"),
                    "symbol": pending_match.get("symbol"),
                    "timeframe": pending_match.get("timeframe"),
                    "side": pending_match.get("side"),
                    "client_order_id": pending_match.get("v4_entry_client_id"),
                    "pending_entry_recheck": recheck,
                    "replacement_signal_id": s.get("id"),
                    "note": "Submitted limit must be canceled before any market/reprice upgrade can be submitted.",
                })
                open_skips.append({"symbol": s.get("symbol"), "timeframe": s.get("timeframe"), "side": s.get("side"), "reason": "pending_entry_cancel_requested_before_reentry", "pending_entry_recheck": recheck})
                continue
            else:
                open_skips.append({"symbol": s.get("symbol"), "timeframe": s.get("timeframe"), "side": s.get("side"), "reason": "same_symbol_timeframe_side_pending_entry_kept", "pending_entry_recheck": recheck})
                continue
        if key in open_keys and not allow_same_reentry:
            open_skips.append({"symbol": s.get("symbol"), "timeframe": s.get("timeframe"), "side": s.get("side"), "reason": "same_symbol_timeframe_side_already_open"})
            continue
        if max_open > 0 and len(still_open) >= max_open:
            open_skips.append({"symbol": s.get("symbol"), "timeframe": s.get("timeframe"), "side": s.get("side"), "reason": "max_open_positions_reached"})
            break
        tf = str(s.get("timeframe") or "")
        acceptance = candle_acceptance_check(tf, config, cycle_started_at, str(s.get("created_at") or ""))
        if not acceptance.get("allowed", True):
            open_skips.append({"symbol": s.get("symbol"), "timeframe": tf, "side": s.get("side"), "reason": acceptance.get("reason"), "candle_acceptance": acceptance})
            continue
        blocked, exposure_reason = exposure_blocks_signal(s, still_open, config, now_ms)
        if blocked:
            open_skips.append({"symbol": s.get("symbol"), "timeframe": tf, "side": s.get("side"), "reason": exposure_reason})
            continue
        tf_limit = int(max_by_tf.get(tf, 0) or 0)
        if tf_limit > 0 and tf_open_counts.get(tf, 0) >= tf_limit:
            open_skips.append({"symbol": s.get("symbol"), "timeframe": tf, "side": s.get("side"), "reason": "timeframe_open_quota_reached", "limit": tf_limit})
            continue
        blocked, cooldown_reason = cooldown_blocks_signal(s, config, now_ms)
        if blocked:
            open_skips.append({"symbol": s.get("symbol"), "timeframe": tf, "side": s.get("side"), "reason": cooldown_reason})
            continue
        notional = safe_float(s.get("effective_notional_usdt"), safe_float(config.get("paper_notional_usdt"), 100.0))
        notional = safe_float(config.get("paper_notional_usdt"), 100.0)
        entry = safe_float(s["entry"])
        qty = notional / entry if entry else 0.0
        if s["side"] == "short":
            qty = -qty
        pos = {
            "schema_version": "llm_paper_position_v1",
            "tracking_version": "llm_paper_tracker_v4_v4_fill_gated_entry",
            "id": s["id"],
            "opened_at": now,
            "status": "pending_entry",
            "paper_entry_state": "waiting_v4_fill",
            "pending_entry_note": "Signal accepted; paper trade is not open until V4/exchange fill evidence is observed.",
            "symbol": s["symbol"],
            "timeframe": s["timeframe"],
            "side": s["side"],
            "entry": entry,
            "stop": safe_float(s["stop"]),
            "tp1": safe_float(s["tp1"]),
            "tp2": safe_float(s["tp2"]),
            "qty": qty,
            "notional": notional,
            "base_notional_usdt": safe_float(s.get("base_notional_usdt"), notional),
            "effective_notional_usdt": notional,
            "partial_tp1_pct": safe_float(s.get("partial_tp1_pct"), 0.5),
            "last_price": current_price(s["symbol"], quotes, entry),
            "confidence": s.get("confidence"),
            "risk_profile": s.get("risk_profile"),
            "initial_stop": safe_float(s["stop"]),
            "initial_risk_per_unit": risk_per_unit(s["side"], entry, safe_float(s["stop"])),
            "profit_lock_active": False,
            "lifecycle_cursor_ms": parse_epoch_ms(now) or int(time.time() * 1000),
            "source_signal_id": s["id"],
            "entry_style": s.get("entry_style"),
            "setup_type": s.get("setup_type"),
            "entry_timing_label": s.get("entry_timing_label"),
            "reason": s.get("reason"),
            "invalidation": s.get("invalidation"),
            "llm_profile_strength_contract": s.get("llm_profile_strength_contract"),
            "profile_strength_proof": s.get("profile_strength_proof"),
            "profile_strength_reason": s.get("profile_strength_reason"),
            "llm_structure_stop_contract": s.get("llm_structure_stop_contract"),
            "structure_stop_proof": s.get("structure_stop_proof"),
            "structure_stop_reason": s.get("structure_stop_reason"),
            "overbought_oversold_state": s.get("overbought_oversold_state"),
            "same_direction_chase_allowed": s.get("same_direction_chase_allowed"),
            "same_direction_chase_blocked_side": s.get("same_direction_chase_blocked_side"),
            "reversal_candidate_side": s.get("reversal_candidate_side"),
            "exhaustion_reversal_direction": s.get("exhaustion_reversal_direction"),
            "extreme_chase_guard_reasons": s.get("extreme_chase_guard_reasons"),
            "reaction_risk_entry_adjustment": s.get("reaction_risk_entry_adjustment"),
            "pending_entry_recheck_force": s.get("pending_entry_recheck_force"),
            "v4_reentry_after_cancel": s.get("v4_reentry_after_cancel"),
        }
        skill_order = create_skill_paper_order(s, safe_float((s.get("risk_sizing") or {}).get("risk_multiplier"), 0.0))
        if isinstance(skill_order, dict):
            pos["skill_paper_order"] = skill_order
            pos["paper_order_id"] = skill_order.get("paper_order_id")
            skill_orders_created += 1
        still_open.append(pos)
        open_keys.add(key)
        tf_open_counts[tf] = tf_open_counts.get(tf, 0) + 1
    save_positions(still_open)
    open_filled = [
        p for p in still_open
        if str(p.get("status") or "").lower() == "open"
        and str(p.get("paper_entry_state") or "").lower() != "waiting_v4_fill"
    ]
    pending_entries = [p for p in still_open if paper_entry_pending_status(p.get("status"))]
    waiting_fill = [
        p for p in still_open
        if str(p.get("paper_entry_state") or "").lower() == "waiting_v4_fill"
        and str(p.get("status") or "").lower() != "open"
    ]
    return {
        "open_count": len(still_open),
        "open_filled_count": len(open_filled),
        "pending_entry_count": len(pending_entries),
        "waiting_v4_fill_count": len(waiting_fill),
        "position_state_counts": {
            "filled_open": len(open_filled),
            "pending_entry_or_submitted": len(pending_entries),
            "waiting_v4_fill": len(waiting_fill),
            "tracked_total": len(still_open),
        },
        "closed_now": len(closed_now),
        "open_skips": open_skips,
        "open_by_timeframe": tf_open_counts,
        "candle_open_acceptance": config.get("candle_open_acceptance"),
        "skill_orders_created": skill_orders_created,
        "post_trade_journals_created": journals_created,
        "v4_entry_sync": v4_entry_sync,
        "v4_closed_import": v4_closed_import,
        "v4_open_import": v4_open_import,
        "missed_entry_watch": missed_watch_seed,
    }


def ensure_config() -> dict[str, Any]:
    ROOM.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    if not CONFIG.exists():
        write_json(CONFIG, DEFAULT_CONFIG)
    current = read_json(CONFIG, {})
    merged = deep_merge_dict(DEFAULT_CONFIG, current if isinstance(current, dict) else {})
    return merged


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--no-llm", action="store_true", help="Only build evidence and update existing paper marks.")
    args = ap.parse_args()
    config = ensure_config()
    if args.model:
        config["model"] = args.model
    started = now_iso()
    status = {"schema_version": "llm_signal_trader_status_v1", "status": "running", "started_at": started, "model": config.get("model"), "writes_to_live_system": False}
    write_json(STATUS, status)

    def mark_terminated(signum: int, _frame: Any) -> None:
        status.update({
            "status": "degraded",
            "finished_at": now_iso(),
            "error": f"terminated_by_signal_{signum}",
        })
        write_json(STATUS, status)
        raise SystemExit(128 + int(signum))

    signal.signal(signal.SIGTERM, mark_terminated)
    signal.signal(signal.SIGINT, mark_terminated)
    try:
        missed_watch_seed = seed_missed_entry_watch_from_lifecycle(config)
        evidence = build_features(config)
        evidence["missed_entry_watch"] = missed_watch_seed
        memory = build_decision_memory(config)
        mem_cfg = config.get("decision_memory") if isinstance(config.get("decision_memory"), dict) else {}
        if mem_cfg.get("inject_into_prompt", True):
            evidence["decision_memory"] = compact_memory_for_prompt(memory)
        write_json(EVIDENCE_LATEST, evidence)
        llm = {"schema_version": "llm_signal_engine_v1", "signals": [], "summary": "pre_llm_hot_path_probe"}
        signals: list[dict[str, Any]] = []
        watch_state = update_llm_watch_candidates(llm, evidence, config)

        # Hot path first: movement capture must not wait on slow LLM inference.
        # The same validator still decides whether the deterministic candidate is tradeable.
        if not args.no_llm and (evidence.get("candidates") or evidence.get("watch_scan_rows")):
            reversal_break_llm = build_watch_reversal_break_llm(evidence, config)
            reversal_break_signals = validate_signals(reversal_break_llm, evidence, config)
            llm["_watch_reversal_break_trigger"] = reversal_break_llm.get("_watch_reversal_break_trigger")
            if reversal_break_signals:
                signals = reversal_break_signals
                llm["summary"] = summarize_validated_signals("watch_reversal_break_trigger", signals, str(reversal_break_llm.get("summary") or ""))
                llm["market_bias"] = reversal_break_llm.get("market_bias") or llm.get("market_bias")
                llm["signals"] = signals
            if not signals:
                watch_llm = build_watch_trigger_llm(evidence, config)
                watch_signals = validate_signals(watch_llm, evidence, config)
                llm["_watch_candidate_state"] = {
                    "enabled": watch_state.get("enabled"),
                    "count": len(watch_state.get("items") or []),
                    "last_added": watch_state.get("last_added") or [],
                }
                llm["_watch_candidate_trigger"] = watch_llm.get("_watch_candidate_trigger")
                if watch_signals:
                    signals = watch_signals
                    llm["summary"] = summarize_validated_signals("watch_candidate_trigger", signals, str(watch_llm.get("summary") or ""))
                    llm["market_bias"] = watch_llm.get("market_bias") or llm.get("market_bias")
                    llm["signals"] = signals

        if args.no_llm:
            llm = {"schema_version": "llm_signal_engine_v1", "signals": [], "summary": "no_llm mark-only cycle"}
        elif not signals:
            try:
                llm = call_ollama(config, evidence)
                watch_state = update_llm_watch_candidates(llm, evidence, config)
                signals = validate_signals(llm, evidence, config)
            except TimeoutError as exc:
                llm = {
                    "schema_version": "llm_signal_engine_v1",
                    "market_bias": "unknown",
                    "summary": "ollama_timeout_no_trade_cycle_continued",
                    "signals": [],
                    "no_trade_reasons": [str(exc)],
                    "needed_telemetry": ["ollama_latency_or_model_health"],
                    "_ollama_timeout": True,
                    "_raw_model": config.get("model"),
                }
                signals = []
            except Exception as exc:
                llm = {
                    "schema_version": "llm_signal_engine_v1",
                    "market_bias": "unknown",
                    "summary": "ollama_error_no_trade_cycle_continued",
                    "signals": [],
                    "no_trade_reasons": [str(exc)[:240]],
                    "needed_telemetry": ["ollama_call_error"],
                    "_ollama_error": str(exc)[:500],
                    "_raw_model": config.get("model"),
                }
                signals = []
            if signals:
                llm["summary"] = summarize_validated_signals("llm_model", signals, str(llm.get("summary") or ""))
                llm["signals"] = signals
            if should_probe_reversal_break(signals) and (evidence.get("candidates") or evidence.get("watch_scan_rows")):
                reversal_break_llm = build_watch_reversal_break_llm(evidence, config)
                reversal_break_signals = validate_signals(reversal_break_llm, evidence, config)
                llm["_watch_reversal_break_trigger"] = reversal_break_llm.get("_watch_reversal_break_trigger")
                if reversal_break_signals:
                    signals = reversal_break_signals
                    llm["summary"] = summarize_validated_signals("watch_reversal_break_trigger", signals, str(reversal_break_llm.get("summary") or ""))
                    llm["market_bias"] = reversal_break_llm.get("market_bias") or llm.get("market_bias")
                    llm["signals"] = signals
            if not signals and (evidence.get("candidates") or evidence.get("watch_scan_rows")):
                watch_llm = build_watch_trigger_llm(evidence, config)
                watch_signals = validate_signals(watch_llm, evidence, config)
                llm["_watch_candidate_state"] = {
                    "enabled": watch_state.get("enabled"),
                    "count": len(watch_state.get("items") or []),
                    "last_added": watch_state.get("last_added") or [],
                }
                llm["_watch_candidate_trigger"] = watch_llm.get("_watch_candidate_trigger")
                if watch_signals:
                    signals = watch_signals
                    llm["summary"] = summarize_validated_signals("watch_candidate_trigger", signals, str(watch_llm.get("summary") or ""))
                    llm["market_bias"] = watch_llm.get("market_bias") or llm.get("market_bias")
                    llm["signals"] = signals
        if not signals and llm.get("_validation_rejections") and not llm.get("no_trade_reasons"):
            llm["no_trade_reasons"] = [
                f"validator_rejected:{r.get('symbol')}:{r.get('timeframe')}:{r.get('side')}:{r.get('reason')}:"
                + ",".join(str(x) for x in (r.get("risk_profile_reasons") or [])[:3])
                for r in (llm.get("_validation_rejections") or [])[:4]
            ]
        if not signals and not args.no_llm and evidence.get("candidates"):
            fallback_llm = build_lab_exploration_llm(llm, evidence, config)
            fallback_signals = validate_signals(fallback_llm, evidence, config)
            llm["_lab_exploration_fallback"] = fallback_llm.get("_lab_exploration_fallback")
            if fallback_signals:
                signals = fallback_signals
                llm["summary"] = summarize_validated_signals("lab_exploration_fallback", signals, str(fallback_llm.get("summary") or ""))
                llm["signals"] = signals
            else:
                append_jsonl(SKIP_EVENTS, {
                    "schema_version": "llm_lab_skip_event_v1",
                    "ts": now_iso(),
                    "cycle_started_at": started,
                    "reason": "llm_no_trade_and_exploration_no_candidate",
                    "candidate_count": len(evidence.get("candidates", [])),
                    "llm_summary": llm.get("summary"),
                    "llm_no_trade_reasons": llm.get("no_trade_reasons") or [],
                    "fallback": fallback_llm.get("_lab_exploration_fallback"),
                    "freshness_guard": evidence.get("freshness_guard"),
                })
        reversal_retest_watch = record_reversal_retest_watch(llm, config)
        critic = {"enabled": False, "status": "removed", "reason": "external_critic_removed_local_llm_only"}
        report = {
            "schema_version": "llm_signal_trader_latest_v1",
            "mode": "paper_only_no_execution",
            "generated_at": now_iso(),
            "model": config.get("model"),
            "market_bias": llm.get("market_bias", "unknown"),
            "summary": llm.get("summary", ""),
            "signals": signals,
            "skill_layer": {
                "available": SKILL_LAYER_AVAILABLE,
                "freshness_guard": evidence.get("freshness_guard"),
                "market_pack_summary": evidence.get("skill_market_pack_summary"),
            },
            "raw_llm_meta": {k: v for k, v in llm.items() if k.startswith("_") or k in ("no_trade_reasons", "needed_telemetry", "parse_error")},
            "decision_memory": {
                "enabled": bool(memory.get("enabled")),
                "memory_hash": memory.get("memory_hash"),
                "lookback_closed": memory.get("lookback_closed"),
                "win_rate": memory.get("win_rate"),
                "net_pnl": memory.get("net_pnl"),
            },
            "critic": critic,
            "reversal_retest_watch": reversal_retest_watch,
            "writes_to_live_system": False,
        }
        write_json(LATEST_SIGNALS, report)
        append_jsonl(SIGNAL_EVENTS, report)
        append_jsonl(SIGNAL_FUNNEL_EVENTS, {
            "schema_version": "llm_signal_funnel_event_v1",
            "generated_at": report.get("generated_at"),
            "model": report.get("model"),
            "candidate_count": len(evidence.get("candidates") or []),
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
                for row in ((report.get("skill_layer") or {}).get("market_pack_summary") or [])
                if isinstance(row, dict)
            ],
        })
        paper = update_paper_trades(signals, config, cycle_started_at=started, evidence=evidence)
        lifecycle_skill_audit = build_lifecycle_skill_audit(config)
        paper["lifecycle_skill_audit"] = lifecycle_skill_audit
        finished = now_iso()
        db_status = record_cycle_and_decisions(
            cycle_id=stable_hash({"started_at": started, "model": config.get("model"), "candidate_count": len(evidence.get("candidates", []))}),
            started_at=started,
            finished_at=finished,
            config=config,
            evidence=evidence,
            llm=llm,
            signals=signals,
            paper=paper,
            memory=memory,
            critic=critic,
        )
        status.update({"status": "ok", "finished_at": finished, "candidate_count": len(evidence.get("candidates", [])), "signal_count": len(signals), "decision_memory": {"enabled": bool(memory.get("enabled")), "memory_hash": memory.get("memory_hash"), "lookback_closed": memory.get("lookback_closed")}, "freshness_guard": evidence.get("freshness_guard"), "skill_layer_available": SKILL_LAYER_AVAILABLE, "critic_status": critic.get("status"), "db_status": db_status, **paper})
        write_json(STATUS, status)
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        err = str(exc)
        if len(err) > 500:
            err = err[:500] + "...<truncated>"
        status.update({"status": "degraded", "finished_at": now_iso(), "error": err})
        write_json(STATUS, status)
        print(json.dumps(status, ensure_ascii=False, indent=2), file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
