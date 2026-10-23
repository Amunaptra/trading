"""CLI for an explicit local CPC-successor snapshot JSONL."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .replay import evaluate_snapshots, read_jsonl


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument(
        "--policy",
        type=Path,
        default=Path("research_lab/config/cpc_successor_measurement_policy_v1.json"),
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    report = evaluate_snapshots(read_jsonl(args.input), policy)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(args.output)
    print(json.dumps({"status": "OK", "output": str(args.output), **report["counts"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
