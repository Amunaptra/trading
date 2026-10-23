"""Materialize and project one read-only CPC entry-quality telemetry cycle."""
from __future__ import annotations

import argparse
from pathlib import Path

from .cpc_entry_quality_forward_context import capture_portfolio_risk_snapshot
from .cpc_entry_quality_telemetry_input import DEFAULT_OUTPUT, build_input_bundle, write_if_changed
from .cpc_entry_quality_telemetry_service import run_once


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--enabled", action="store_true")
    args = parser.parse_args()
    if not args.enabled:
        return 0 if run_once(args.root, enabled=False) else 1
    root = args.root.resolve()
    try:
        capture = capture_portfolio_risk_snapshot(root)
    except Exception as exc:
        capture = {"status": "DEGRADED", "reason": f"{type(exc).__name__}:{exc}"}
    bundle = build_input_bundle(root, context_capture=capture)
    write_if_changed(root / DEFAULT_OUTPUT, bundle)
    return 0 if run_once(root, enabled=True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
