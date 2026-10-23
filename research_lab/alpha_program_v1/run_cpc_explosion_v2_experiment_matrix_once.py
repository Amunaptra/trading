"""Build the local-only CPC EXPLOSION V2 experiment-matrix read models."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from .cpc_explosion_v2_experiment_matrix import run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--enabled", action="store_true")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    if not args.enabled:
        return 0
    payload = run(
        args.root,
        now_ms=time.time_ns() // 1_000_000,
        config_path=args.config,
        output_dir=args.output_dir,
    )
    return 0 if payload.get("health_state") in {"HEALTHY", "DISABLED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
