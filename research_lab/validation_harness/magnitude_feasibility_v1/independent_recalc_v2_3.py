from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import struct
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq


STAMP = "NOT_PROMOTION_ELIGIBLE"
AUTHORITY = "VALIDATION_ONLY"
IDENTITY = ("cohort", "symbol", "decision_time")
STATE = (
    "cohort",
    "symbol",
    "decision_time",
    "included",
    "exclusion_reason",
    "market_regime",
)
EXPECTED_DIGESTS = {
    "attempt_identity": (
        "dcbb08ff52d4c5945be973dacee1a11f59c56d19418447eb7ed65a1e0932f9e0"
    ),
    "included_identity": (
        "c961cdf320436ad0bfca39e387b9d9b0c7c4cc4dfb20172fddb289ea9110e0de"
    ),
    "attempt_state": (
        "f4d85a8cfb0a9296ffab974148e0ff12dbe63bdd070d29fc98109de72843b544"
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def canonical_sha256(value: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    payload = json.dumps(value, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if path.exists() or temporary.exists():
        raise RuntimeError(f"independent recalc output exists: {path}")
    try:
        with temporary.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def sorted_table(table: pa.Table) -> pa.Table:
    indices = pc.sort_indices(
        table,
        sort_keys=[(field, "ascending") for field in IDENTITY],
    )
    return table.take(indices).combine_chunks()


def identity_rows(table: pa.Table) -> list[tuple[str, str, int]]:
    return [
        (
            str(row["cohort"]),
            str(row["symbol"]),
            int(row["decision_time"]),
        )
        for row in table.select(IDENTITY).to_pylist()
    ]


def ordered_digest(
    table: pa.Table,
    fields: Iterable[str],
    *,
    included_only: bool = False,
) -> str:
    view = table
    if included_only:
        view = view.filter(pc.equal(view["included"], True))
    view = sorted_table(view)
    digest = hashlib.sha256()
    for row in view.select(list(fields)).to_pylist():
        values = [row[field] for field in fields]
        values[2] = int(values[2])
        digest.update(canonical_bytes(values) + b"\n")
    return digest.hexdigest()


def table_change_mask(old: pa.Table, new: pa.Table) -> np.ndarray:
    old = sorted_table(old)
    new = sorted_table(new)
    if old.schema != new.schema:
        raise RuntimeError("Arrow schema or column-order drift")
    if identity_rows(old) != identity_rows(new):
        raise RuntimeError("identity alignment drift")
    changed = np.zeros(old.num_rows, dtype=bool)
    for field in old.schema:
        left = old[field.name].combine_chunks()
        right = new[field.name].combine_chunks()
        left_null = left.is_null().to_numpy(zero_copy_only=False)
        right_null = right.is_null().to_numpy(zero_copy_only=False)
        changed |= left_null != right_null
        valid = ~(left_null | right_null)
        if pa.types.is_floating(field.type):
            left_values = left.to_numpy(
                zero_copy_only=False, writable=True
            ).astype(np.float64, copy=False)
            right_values = right.to_numpy(
                zero_copy_only=False, writable=True
            ).astype(np.float64, copy=False)
            if (
                not np.isfinite(left_values[valid]).all()
                or not np.isfinite(right_values[valid]).all()
            ):
                raise RuntimeError(f"non-finite float in {field.name}")
            changed[valid] |= (
                left_values.view(np.uint64)[valid]
                != right_values.view(np.uint64)[valid]
            )
        else:
            equal = pc.fill_null(pc.equal(left, right), True)
            changed |= ~equal.to_numpy(zero_copy_only=False)
    return changed


def verify_overlay(root: Path) -> dict[str, Any]:
    package = (
        root
        / "research_lab/validation_harness/magnitude_feasibility_v1/"
        "correction_v2_3/correction_overlay.parquet"
    )
    ledger_path = (
        root
        / "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2/finality_ledger.parquet"
    )
    overlay = pq.read_table(package).to_pylist()
    ledger = [
        row
        for row in pq.read_table(ledger_path).to_pylist()
        if row["classification"] == "PROVISIONAL_MONOTONIC"
    ]
    if len(overlay) != 452 or len(ledger) != 452:
        raise RuntimeError("overlay population drift")
    overlay_by_key = {
        (row["symbol"], row["timeframe"], int(row["open_time"])): row
        for row in overlay
    }
    ledger_by_key = {
        (row["symbol"], row["timeframe"], int(row["open_time"])): row
        for row in ledger
    }
    if set(overlay_by_key) != set(ledger_by_key):
        raise RuntimeError("overlay key mismatch")
    decimal_fields = (
        "open",
        "high",
        "low",
        "close",
        "volume",
        "quote_volume",
        "taker_buy_base",
        "taker_buy_quote",
    )
    roles: Counter[str] = Counter()
    for key, final in overlay_by_key.items():
        source = ledger_by_key[key]
        final_ohlcv = json.loads(source["final_ohlcv"])
        expected = {
            **final_ohlcv,
            "quote_volume": source["final_quote_volume"],
            "taker_buy_base": source["final_taker_buy_base"],
            "taker_buy_quote": source["final_taker_buy_quote"],
        }
        for field in decimal_fields:
            if str(final[field]) != str(pa.scalar(expected[field]).as_py()):
                from decimal import Decimal

                if Decimal(str(final[field])) != Decimal(str(expected[field])):
                    raise RuntimeError(f"overlay field mismatch: {key} {field}")
        for field, ledger_field in (
            ("close_time", "final_close_time"),
            ("trade_count", "final_trade_count"),
        ):
            if int(final[field]) != int(source[ledger_field]):
                raise RuntimeError(f"overlay field mismatch: {key} {field}")
        for field in ("source", "request_id", "raw_sha256"):
            if final[field] != source[field]:
                raise RuntimeError(f"overlay provenance mismatch: {key} {field}")
        is_path = bool(source["is_path"])
        is_mark = bool(source["is_funding_mark"])
        role = "both" if is_path and is_mark else (
            "path_only" if is_path else "funding_mark_only"
        )
        roles[role] += 1
        if bool(final["is_path"]) != is_path or bool(
            final["is_funding_mark"]
        ) != is_mark:
            raise RuntimeError(f"overlay role mismatch: {key}")
    expected_roles = {"path_only": 206, "funding_mark_only": 243, "both": 3}
    if dict(roles) != expected_roles:
        raise RuntimeError(f"overlay role counts drift: {dict(roles)}")
    return {
        "rows": len(overlay),
        "role_counts": dict(roles),
        "key_and_field_equality": True,
    }


def side_metrics(table: pa.Table, cohort: str, side: str) -> dict[str, Any]:
    cohort_table = table.filter(pc.equal(table["cohort"], cohort))
    outcomes = [
        str(value)
        for value in cohort_table[f"{side}_outcome"].to_pylist()
    ]
    outcome_counts = dict(sorted(Counter(outcomes).items()))
    net = cohort_table[f"{side}_cost_net_usdt"].to_numpy(
        zero_copy_only=False
    ).astype(np.float64)
    stress = cohort_table[
        f"{side}_cost_stress_1_5x_net_usdt"
    ].to_numpy(zero_copy_only=False).astype(np.float64)
    if not np.isfinite(net).all() or not np.isfinite(stress).all():
        raise RuntimeError(f"non-finite economics: {cohort} {side}")
    gains = float(net[net > 0].sum(dtype=np.float64))
    losses = float(-net[net < 0].sum(dtype=np.float64))
    return {
        "n": int(len(net)),
        "outcomes": outcome_counts,
        "target_rate": (
            outcome_counts.get("target_first", 0) / len(net)
            if len(net)
            else 0.0
        ),
        "net_expectancy_usdt": float(net.mean()),
        "profit_factor": gains / losses if losses else math.inf,
        "stress_1_5x_expectancy_usdt": float(stress.mean()),
    }


def compare_metric(actual: Any, expected: Any, label: str) -> None:
    if isinstance(actual, float):
        if not math.isclose(actual, float(expected), rel_tol=0.0, abs_tol=1e-12):
            raise RuntimeError(
                f"metric mismatch: {label} actual={actual} expected={expected}"
            )
    elif actual != expected:
        raise RuntimeError(
            f"metric mismatch: {label} actual={actual} expected={expected}"
        )


def build(root: Path) -> tuple[Path, str]:
    root = root.resolve()
    old_root = (
        root
        / "research_lab/validation_harness/magnitude_feasibility_v1/"
        "outputs/run1"
    )
    new_root = (
        root
        / "research_lab/validation_harness/magnitude_feasibility_v1/"
        "outputs/run1_corrected_v2_3"
    )
    package = (
        root
        / "research_lab/validation_harness/magnitude_feasibility_v1/"
        "correction_v2_3"
    )
    paths = {
        "old_attempt": old_root / "attempt_ledger.parquet",
        "old_paired": old_root / "paired_outcomes.parquet",
        "new_attempt": new_root / "attempt_ledger.parquet",
        "new_paired": new_root / "paired_outcomes.parquet",
        "new_manifest": new_root / "dataset_manifest.json",
        "compute_report": new_root / "signed_report.json",
        "overlay": package / "correction_overlay.parquet",
        "exposure": package / "exposed_attempt_identities.parquet",
        "result_summary": package / "corrected_run_result_summary.json",
        "delta": package / "corrected_run_delta.json",
    }
    for path in paths.values():
        if not path.is_file():
            raise RuntimeError(f"required input missing: {path}")

    old_attempt = pq.read_table(paths["old_attempt"])
    new_attempt = pq.read_table(paths["new_attempt"])
    old_paired = pq.read_table(paths["old_paired"])
    new_paired = pq.read_table(paths["new_paired"])
    exposure = pq.read_table(paths["exposure"])
    exposure_rows = exposure.to_pylist()
    exposure_set = {
        (str(row["cohort"]), str(row["symbol"]), int(row["decision_time"]))
        for row in exposure_rows
    }
    role_counts = Counter(
        "both"
        if row["path_exposed"] and row["funding_mark_exposed"]
        else (
            "path_only"
            if row["path_exposed"]
            else "funding_mark_only"
        )
        for row in exposure_rows
    )
    if len(exposure_set) != 5050 or dict(role_counts) != {
        "path_only": 105,
        "funding_mark_only": 4842,
        "both": 103,
    }:
        raise RuntimeError("exposure population or role drift")

    digests = {
        "attempt_identity": ordered_digest(new_attempt, IDENTITY),
        "included_identity": ordered_digest(
            new_attempt, IDENTITY, included_only=True
        ),
        "attempt_state": ordered_digest(new_attempt, STATE),
    }
    old_digests = {
        "attempt_identity": ordered_digest(old_attempt, IDENTITY),
        "included_identity": ordered_digest(
            old_attempt, IDENTITY, included_only=True
        ),
        "attempt_state": ordered_digest(old_attempt, STATE),
    }
    if digests != EXPECTED_DIGESTS or old_digests != EXPECTED_DIGESTS:
        raise RuntimeError("attempt population digest drift")
    if new_attempt.num_rows != 727201:
        raise RuntimeError("attempt row count drift")
    included_count = int(
        pc.sum(pc.cast(new_attempt["included"], pa.int64())).as_py()
    )
    if included_count != 469460:
        raise RuntimeError("included row count drift")

    attempt_changed = table_change_mask(old_attempt, new_attempt)
    paired_changed = table_change_mask(old_paired, new_paired)
    old_attempt_sorted = sorted_table(old_attempt)
    old_paired_sorted = sorted_table(old_paired)
    changed_attempt_ids = {
        identity
        for identity, changed in zip(
            identity_rows(old_attempt_sorted), attempt_changed, strict=True
        )
        if changed
    }
    changed_pair_ids = {
        identity
        for identity, changed in zip(
            identity_rows(old_paired_sorted), paired_changed, strict=True
        )
        if changed
    }
    changed_union = changed_attempt_ids | changed_pair_ids
    outside = changed_union - exposure_set
    if outside:
        raise RuntimeError(
            f"changed identity outside exposure: {len(outside)}"
        )

    metrics = {
        cohort: {
            side: side_metrics(new_paired, cohort, side)
            for side in ("long", "short")
        }
        for cohort in ("15m_to_1h", "1h_to_4h")
    }
    conservative_pair = {}
    for cohort in ("15m_to_1h", "1h_to_4h"):
        attempts = int(
            pc.sum(pc.cast(pc.equal(new_attempt["cohort"], cohort), pa.int64()))
            .as_py()
        )
        pair_view = new_paired.filter(pc.equal(new_paired["cohort"], cohort))
        successes = int(
            pc.sum(pc.cast(pair_view["oracle_pair_success"], pa.int64())).as_py()
        )
        conservative_pair[cohort] = {
            "denominator": attempts,
            "successes": successes,
            "success_rate": successes / attempts,
        }

    summary = json.loads(paths["result_summary"].read_text(encoding="utf-8"))
    bindings = {
        "corrected_run_compute_report_file_sha256": sha256_file(
            paths["compute_report"]
        ),
        "corrected_attempt_ledger_file_sha256": sha256_file(
            paths["new_attempt"]
        ),
        "corrected_paired_outcomes_file_sha256": sha256_file(
            paths["new_paired"]
        ),
        "corrected_run_delta_file_sha256": sha256_file(paths["delta"]),
    }
    for key, actual in bindings.items():
        if summary.get(key) != actual:
            raise RuntimeError(f"result-summary binding drift: {key}")
    unsigned_summary = {
        key: value
        for key, value in summary.items()
        if key != "summary_payload_sha256"
    }
    if summary.get("summary_payload_sha256") != canonical_sha256(
        unsigned_summary
    ):
        raise RuntimeError("result-summary canonical digest drift")

    compute_report = json.loads(
        paths["compute_report"].read_text(encoding="utf-8")
    )
    for cohort, side_map in metrics.items():
        expected_side_map = compute_report["cohorts"][cohort]["side_results"]
        for side, actual_metrics in side_map.items():
            for key, actual in actual_metrics.items():
                compare_metric(
                    actual,
                    expected_side_map[side][key],
                    f"{cohort}.{side}.{key}",
                )
        compare_metric(
            conservative_pair[cohort]["success_rate"],
            compute_report["cohorts"][cohort][
                "oracle_pair_conservative"
            ]["success_rate"],
            f"{cohort}.oracle_pair_conservative.success_rate",
        )

    report: dict[str, Any] = {
        "schema_version": "ProductionPublicCorrectionIndependentRecalcV2_3",
        "status": "PASS_INDEPENDENT_RECALC",
        "authority": AUTHORITY,
        "stamp": STAMP,
        "independence": {
            "project_compute_report_or_evaluator_imported": False,
            "compute_report_read_after_raw_calculation_only": True,
            "implementation": "stdlib_numpy_pyarrow_raw_artifact_recalculation",
            "implementation_file_sha256": sha256_file(Path(__file__)),
        },
        "overlay": verify_overlay(root),
        "population": {
            "attempt_rows": new_attempt.num_rows,
            "included_rows": included_count,
            "digests": digests,
            "old_digests": old_digests,
        },
        "exposure": {
            "rows": len(exposure_set),
            "role_counts": dict(role_counts),
            "changed_attempt_or_pair_identities": len(changed_union),
            "changed_identities_outside_exposure": len(outside),
            "attempt_ledger_changed_identities": len(changed_attempt_ids),
            "paired_outcome_changed_identities": len(changed_pair_ids),
            "non_exposed_schema_null_and_ieee_parity": True,
        },
        "independent_metrics": metrics,
        "conservative_oracle_pair": conservative_pair,
        "result_summary_bindings": bindings,
        "input_file_sha256": {
            name: sha256_file(path) for name, path in paths.items()
        },
        "finding_counts": {
            "blocker": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
        },
        "verdict": "PASS_INDEPENDENT_RECALC",
    }
    report["signature"] = {
        "algorithm": "sha256_canonical_json_excluding_signature",
        "signer": "OpenAI Codex independent implementation",
        "value": canonical_sha256(report),
    }
    output = package / "independent_recalc.json"
    atomic_json(output, report)
    return output, sha256_file(output)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    path, digest = build(args.root)
    print(json.dumps({"path": str(path), "sha256": digest}, indent=2))


if __name__ == "__main__":
    main()
