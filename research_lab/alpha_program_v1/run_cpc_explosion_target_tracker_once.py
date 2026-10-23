"""Refresh open EXPLOSION target paths without rescanning the full symbol universe.

Zero authority: this process reads Public Binance market data and writes only the
EXPLOSION target-path research ledger/read model.  It never creates observations,
signals, CPC candidates, V4 plans or exchange orders.  Intended cadence is once per
minute after the closed 1-minute candle settle margin.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from .cpc_explosion_target_path_service import run_tracking_only
from .cpc_explosion_telemetry_input import LiveSources

SKIPPED_EXIT = 75


def settle_wait_seconds(now_ms: int, settle_ms: int = 5_000) -> float:
    phase = int(now_ms) % 60_000
    return max(0, settle_ms - phase) / 1000.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--enabled", action="store_true")
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args()
    if not args.enabled:
        return 0
    time.sleep(settle_wait_seconds(time.time_ns() // 1_000_000))
    try:
        job = run_tracking_only(
            args.root, LiveSources(), clock=lambda: time.time_ns() // 1_000_000,
            config_path=args.config,
        )
    except Exception:
        return 1
    state = job.get("state")
    if state in {"NO_BASELINE", "SKIPPED_MAIN_CYCLE_ACTIVE"}:
        # A scheduled minute tick overlapping the 5-minute owner is expected,
        # not a failure.  The host wrapper uses this distinct code to avoid
        # needlessly copying unchanged read models over the bounded bridge.
        return SKIPPED_EXIT
    return 1 if state in {"INVALID_BASELINE"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
