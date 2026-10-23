from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .basis_forward_capture import canonical_bytes


def verify_capture_root(root: Path) -> dict[str, Any]:
    files = sorted(root.glob("date=*/basis_5m.jsonl"))
    previous_hash: str | None = None
    record_count = 0
    eligible_observations = 0
    ineligible_observations = 0
    first_close_ms = None
    last_close_ms = None
    last_hash = None
    for path in files:
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("schema_version") != "BasisForwardObservationV1":
                raise ValueError(f"unexpected schema at {path}:{line_number}")
            if record.get("runtime_authority") != "NONE":
                raise ValueError(f"runtime authority violation at {path}:{line_number}")
            claimed = record.pop("record_sha256")
            actual = hashlib.sha256(canonical_bytes(record)).hexdigest()
            if actual != claimed:
                raise ValueError(f"record hash mismatch at {path}:{line_number}")
            if record.get("previous_record_sha256") != previous_hash:
                raise ValueError(f"chain mismatch at {path}:{line_number}")
            observations = record.get("observations") or []
            symbols = [item.get("symbol") for item in observations]
            if len(observations) != int(record.get("symbols_expected") or -1) or len(symbols) != len(set(symbols)):
                raise ValueError(f"symbol cardinality mismatch at {path}:{line_number}")
            eligible = sum(1 for item in observations if item.get("eligible") is True)
            ineligible = len(observations) - eligible
            if eligible != record.get("symbols_eligible") or ineligible != record.get("symbols_ineligible"):
                raise ValueError(f"eligibility count mismatch at {path}:{line_number}")
            for item in observations:
                reasons = item.get("reason_codes") or []
                if bool(item.get("eligible")) == bool(reasons):
                    raise ValueError(f"eligibility/reason mismatch at {path}:{line_number}:{item.get('symbol')}")
            close_ms = int(record["observation_close_ms"])
            if last_close_ms is not None and close_ms <= last_close_ms:
                raise ValueError(f"non-increasing observation close at {path}:{line_number}")
            first_close_ms = close_ms if first_close_ms is None else first_close_ms
            last_close_ms = close_ms
            eligible_observations += eligible
            ineligible_observations += ineligible
            record_count += 1
            previous_hash = claimed
            last_hash = claimed
    return {
        "schema_version": "BasisForwardCaptureVerificationV1",
        "root": root.as_posix(),
        "files": len(files),
        "records": record_count,
        "eligible_observations": eligible_observations,
        "ineligible_observations": ineligible_observations,
        "first_observation_close_ms": first_close_ms,
        "last_observation_close_ms": last_close_ms,
        "last_record_sha256": last_hash,
        "verified": bool(files) and record_count > 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify basis forward capture schema and SHA-256 chain")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("data_lake/research/alpha_program_v1/perp_spot_basis_forward"),
    )
    args = parser.parse_args()
    result = verify_capture_root(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["verified"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
