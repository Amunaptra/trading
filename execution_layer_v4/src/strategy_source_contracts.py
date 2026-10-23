from __future__ import annotations

from typing import Any


STRATEGY_CONTRACTS: dict[str, dict[str, str]] = {
    "sweep_reclaim_fvg_v1": {
        "strategy": "sweep_reclaim_fvg",
        "engine": "sweep_reclaim_fvg_1h",
        "timeframe": "1h",
        "entry_execution_model": "passive_retest_gtx",
    },
    "sweep_reclaim_fvg_v2": {
        "strategy": "sweep_reclaim_fvg",
        "engine": "sweep_reclaim_fvg_1h",
        "timeframe": "1h",
        "entry_execution_model": "passive_retest_gtx",
    },
    "breakout_acceptance_continuation_v1": {
        "strategy": "breakout_acceptance_continuation",
        "engine": "breakout_acceptance_continuation_1h",
        "timeframe": "1h",
        "entry_execution_model": "bounded_marketable_ioc",
    },
    "breakout_failure_range_reversal_v1": {
        "strategy": "breakout_failure_range_reversal",
        "engine": "breakout_failure_range_reversal_1h",
        "timeframe": "1h",
        "entry_execution_model": "bounded_marketable_ioc",
    },
    "regime_transition_impulse_15m_v1": {
        "strategy": "regime_transition_impulse",
        "engine": "regime_transition_impulse_15m",
        "timeframe": "15m",
        "entry_execution_model": "bounded_marketable_ioc",
    },
}


def strategy_contract(version: Any) -> dict[str, str] | None:
    return STRATEGY_CONTRACTS.get(str(version or ""))


def matches_strategy_lineage(plan: dict[str, Any]) -> bool:
    version = str(plan.get("strategy_version") or "")
    contract = strategy_contract(version)
    return bool(
        contract is not None
        and str(plan.get("strategy") or "") == contract["strategy"]
        and str(plan.get("strategy_source") or "") == version
    )


def matches_v4_strategy_contract(plan: dict[str, Any]) -> bool:
    contract = strategy_contract(plan.get("strategy_version"))
    return bool(
        contract is not None
        and matches_strategy_lineage(plan)
        and plan.get("_v4_source_channel") == "strategy_v4_source"
        and plan.get("v4_strategy_source") is True
        and str(plan.get("source_layer") or "") == "strategy_layer"
        and str(plan.get("producer") or "")
        == "strategy_layer/build_v4_queue_once.py"
        and str(plan.get("schema_version") or "") == "strategy_v4_plan_v1"
        and str(plan.get("engine") or "") == contract["engine"]
        and str(plan.get("timeframe") or "") == contract["timeframe"]
        and str(plan.get("entry_execution_model") or "")
        == contract["entry_execution_model"]
        and bool(str(plan.get("plan_id") or ""))
        and bool(str(plan.get("execution_identity") or ""))
        and int(plan.get("event_time_ms") or 0) > 0
    )
