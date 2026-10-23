from __future__ import annotations

import importlib.util
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_overlap_app", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def position(plan_hash: str, *, stale: bool) -> dict:
    return {
        "symbol": "BREVUSDT",
        "stale_exchange_read": stale,
        "plan_snapshot": {"plan_hash": plan_hash},
    }


def test_exact_canonical_close_suppresses_only_stale_matching_open_projection() -> None:
    matching = position("closed-plan", stale=True)
    fresh = position("fresh-plan", stale=False)
    other = position("other-plan", stale=True)

    visible, suppressed = APP.suppress_canonically_closed_stale_positions(
        [matching, fresh, other],
        [{"symbol": "BREVUSDT", "plan_hash": "closed-plan", "status": "closed"}],
    )

    assert visible == [fresh, other]
    assert suppressed == [{
        "symbol": "BREVUSDT",
        "plan_hash": "closed-plan",
        "reason": "canonical_close_matches_stale_open_projection",
    }]


def test_symbol_match_without_plan_hash_does_not_hide_a_position() -> None:
    stale = position("new-plan", stale=True)

    visible, suppressed = APP.suppress_canonically_closed_stale_positions(
        [stale],
        [{"symbol": "BREVUSDT", "plan_hash": "old-plan", "status": "closed"}],
    )

    assert visible == [stale]
    assert suppressed == []


def test_compact_closed_trade_retains_plan_hash_for_exact_reconciliation() -> None:
    compact = APP.compact_closed_trade({
        "symbol": "BREVUSDT",
        "plan_hash": "e9cead60",
        "internal_only": "drop-me",
    })

    assert compact == {"plan_hash": "e9cead60", "symbol": "BREVUSDT"}
