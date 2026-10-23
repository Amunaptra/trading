"""Run one read-only EXPLOSION telemetry cycle (disabled unless ``--enabled``).

Zero authority: writes only ``research_lab/runtime/cpc_explosion_telemetry_*``
and ``data_lake/research/cpc_explosion_telemetry_v1/``.  Intended cadence is one
invocation per 5 minutes on the boundary (cron ``*/5``); the runner sleeps out the
remainder of the ``fetch.settle_ms`` window (10 s in the shipped config) so the
evaluated bar is final.  Extra invocations are idempotent.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from .cpc_explosion_telemetry import load_config
from .cpc_explosion_telemetry_service import DEFAULT_CONFIG, run_once, settle_wait_seconds


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--enabled", action="store_true")
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args()
    if args.enabled:
        try:
            config = load_config(args.config or args.root.resolve() / DEFAULT_CONFIG)
            time.sleep(settle_wait_seconds(time.time_ns() // 1_000_000, config["fetch"]["settle_ms"]))
        except Exception:
            pass                        # run_once reports config problems in the status file
    return 0 if run_once(args.root, enabled=args.enabled, config_path=args.config) else 1


if __name__ == "__main__":
    raise SystemExit(main())
