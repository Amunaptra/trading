from __future__ import annotations

import argparse
import json
from pathlib import Path

from .coverage import audit_file


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = audit_file(args.snapshot)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(args.output)
    print(json.dumps({
        "status": "OK",
        "bridge_ready": result["bridge_ready"],
        "valid_rows": result["valid_rows"],
        "required_new_field_count": len(result["required_new_fields"]),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
