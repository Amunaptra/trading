from __future__ import annotations

import hashlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    load_funding,
    load_klines,
    sha256_file,
)

from . import AS_OF_EXCLUSIVE_MS, DATA_START_MS
from .production_public_common_v2 import (
    INPUT_SNAPSHOT_REL,
    STAMP,
    ProductionPublicV2Error,
    SourceAuthorityViolation,
    canonical_sha256,
    load_json,
    load_yaml,
)
from .production_public_common_v2_1 import CARRY_MANIFEST_REL


PLAN_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityAuditPlanV2_2.md"
)
CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityAuditContractV2_2.yaml"
)
CARD_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityAuditCardV2_2.yaml"
)
OPERATOR_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityAuditSealV2_2.json"
)
IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityAuditImplementationSealV2_2.json"
)
PATH_MANIFEST_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "finality_audit_v2_2/path_key_plan.json"
)
PATH_PARQUET_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "finality_audit_v2_2/path_key_plan.parquet"
)
DAY_PLAN_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "finality_audit_v2_2/utc_day_fetch_plan.json"
)
RUN1_ATTEMPT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run1/attempt_ledger.parquet"
)
RUN1_PAIRED_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run1/paired_outcomes.parquet"
)
AUDIT_ROOT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "finality_audit_v2_2"
)

EXPECTED = {
    PLAN_REL: "3612cb7d4ba260965925ba7583b082def390bc37fa13d91f0ddc6cbf887529b2",
    CONTRACT_REL: "863085a7273f3cfea39a9359bbb19b6fbb2c16b0844016ffb756eea4e81b9366",
    CARD_REL: "5fb1eb754359dcd2f1d59608e300c6e61228156a1720a2a17b9aaaec4840a19e",
    OPERATOR_SEAL_REL: "fa3dbce6a08a20f40db20d7502e8a2d501a9ec85def7bf7d3b8b48b62670ad0e",
    PATH_MANIFEST_REL: "b5e342a4c08a688b8d4e9c4be05d74661fa16ea88f977f84b0e0249bed1bcb5e",
    PATH_PARQUET_REL: "abdb896603e1793b9ec019b2dad117445cd216669b172e53e54378e260766b2c",
    DAY_PLAN_REL: "e1870ceb95240f6f4c8209cc9e5cd539684d93e1d9c26db226f180bb4f889958",
    RUN1_ATTEMPT_REL: "30741dcde5330e4047a1b886c01031699bbbb841834221fe9d1607862babda0f",
    RUN1_PAIRED_REL: "1c89cb14645bf15594bb7fc35e44731b151c1594acda71dbb919420017db0b10",
    CARRY_MANIFEST_REL: "96fd9939b9a0a92e80dcda6ac1ab994e4cc6a391640e3af4dc09d6087c0d57a3",
}
EXPECTED_PATH_PAYLOAD = (
    "8a7399e9a905716514b5862825c95e5b319111737d8fbea72a67275e9a2e48f4"
)
EXPECTED_PATH_ORDERED = (
    "0e47d3f24e7b13cbded79c94b1d94432f1c90f8c262670bc5392561aeef1d6af"
)
EXPECTED_DAY_PAYLOAD = (
    "a2d13d26554f12a4bec7de1df9afe83761ee2e3e0cdd13b719396c730e4cbd3d"
)
EXPECTED_COUNTS = {
    "included_attempts": 469460,
    "unique_path_keys": 1877840,
    "funding_mark_uses": 76180,
    "unique_funding_mark_keys": 36037,
    "funding_mark_keys_outside_path": 621,
    "total_unique_audit_keys": 1878461,
    "total_units": 31027,
    "reuse_units": 1280,
    "additional_units": 29747,
}


def _assert_hash(root: Path, relative: Path, expected: str) -> None:
    actual = sha256_file(root / relative)
    if actual != expected:
        raise ProductionPublicV2Error(
            f"V2.2 artifact drift {relative}: expected={expected} actual={actual}"
        )


def _verify_payload(value: dict[str, Any], expected: str, label: str) -> None:
    unsigned = dict(value)
    embedded = str(unsigned.pop("plan_payload_sha256", ""))
    if embedded != expected or canonical_sha256(unsigned) != expected:
        raise ProductionPublicV2Error(f"{label} canonical payload drift")


def load_v2_2_contract(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    for relative, expected in EXPECTED.items():
        _assert_hash(root, relative, expected)
    contract = load_yaml(root / CONTRACT_REL)
    seal = load_json(root / OPERATOR_SEAL_REL)
    if (
        contract.get("authority") != "VALIDATION_ONLY"
        or contract.get("stamp") != STAMP
        or seal.get("status")
        != "OPERATOR_SEALED_FOR_ONE_OFFLINE_FINALITY_AUDIT"
        or seal.get("authority") != "VALIDATION_ONLY"
        or seal.get("stamp") != STAMP
    ):
        raise ProductionPublicV2Error("V2.2 governance status drift")
    unsigned = dict(seal)
    signature = unsigned.pop("signature", {})
    if signature.get("seal_payload_sha256") != canonical_sha256(unsigned):
        raise ProductionPublicV2Error("V2.2 operator signature drift")
    if contract["source_authority"]["fapi_rest"]["host"] != "fapi.binance.com":
        raise SourceAuthorityViolation("V2.2 REST authority drift")
    if (
        contract["source_authority"]["binance_vision"]["host"]
        != "data.binance.vision"
    ):
        raise SourceAuthorityViolation("V2.2 Vision authority drift")
    path_manifest = load_json(root / PATH_MANIFEST_REL)
    day_plan = load_json(root / DAY_PLAN_REL)
    _verify_payload(path_manifest, EXPECTED_PATH_PAYLOAD, "path plan")
    _verify_payload(day_plan, EXPECTED_DAY_PAYLOAD, "day plan")
    return contract, seal


def ordered_key_digest(frame: pd.DataFrame) -> str:
    digest = hashlib.sha256()
    for row in frame.itertuples(index=False):
        digest.update(
            (
                f"{row.symbol}|{row.timeframe}|{int(row.open_time)}|"
                f"{int(row.is_path)}|{int(row.is_funding_mark)}\n"
            ).encode("utf-8")
        )
    return digest.hexdigest()


def derive_frozen_population(
    root: Path,
) -> tuple[pd.DataFrame, set[tuple[str, str, str]], dict[str, Any]]:
    root = root.resolve()
    attempts = pd.read_parquet(root / RUN1_ATTEMPT_REL)
    identity = attempts[["cohort", "symbol", "decision_time"]]
    if len(attempts) != 727201 or identity.duplicated().any():
        raise ProductionPublicV2Error("run1 attempt identity drift")
    included = attempts[attempts["included"].astype(bool)].copy()
    if len(included) != EXPECTED_COUNTS["included_attempts"]:
        raise ProductionPublicV2Error("run1 included population drift")

    path_parts: list[pd.DataFrame] = []
    rules = (
        ("15m_to_1h", "15m", 900_000, 3_600_000),
        ("1h_to_4h", "1h", 3_600_000, 14_400_000),
    )
    for cohort, timeframe, step_ms, _ in rules:
        base = included.loc[
            included["cohort"].eq(cohort), ["symbol", "decision_time"]
        ]
        repeated = base.loc[base.index.repeat(4)].reset_index(drop=True)
        repeated["timeframe"] = timeframe
        repeated["open_time"] = (
            repeated["decision_time"].astype("int64")
            + 1
            + np.tile(np.arange(4, dtype="int64"), len(base)) * step_ms
        )
        repeated["is_path"] = True
        repeated["is_funding_mark"] = False
        path_parts.append(
            repeated[
                [
                    "symbol",
                    "timeframe",
                    "open_time",
                    "is_path",
                    "is_funding_mark",
                ]
            ]
        )
    path_frame = (
        pd.concat(path_parts, ignore_index=True)
        .drop_duplicates(["symbol", "timeframe", "open_time"])
        .reset_index(drop=True)
    )

    source_root = root / INPUT_SNAPSHOT_REL
    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    mark_keys: set[tuple[str, str, int]] = set()
    mark_uses: Counter[str] = Counter()
    for cohort, _, _, horizon_ms in rules:
        cohort_rows = included[included["cohort"].eq(cohort)]
        for symbol, group in cohort_rows.groupby("symbol", sort=False):
            funding = load_funding(source_root, str(symbol), bounds).frame
            if funding.empty:
                continue
            one_hour = load_klines(
                source_root, str(symbol), "1h", bounds
            ).frame
            funding_times = funding["timestamp"].to_numpy(dtype="int64")
            close_times = one_hour["close_time"].to_numpy(dtype="int64")
            open_times = one_hour["open_time"].to_numpy(dtype="int64")
            for decision_time in group["decision_time"].astype("int64"):
                entry = int(decision_time) + 1
                lo = int(np.searchsorted(funding_times, entry, side="right"))
                hi = int(
                    np.searchsorted(
                        funding_times, entry + horizon_ms - 1, side="right"
                    )
                )
                for event_time in funding_times[lo:hi]:
                    index = int(
                        np.searchsorted(
                            close_times, int(event_time), side="right"
                        )
                        - 1
                    )
                    if index < 0:
                        raise ProductionPublicV2Error(
                            "frozen funding mark has no as-of 1h close"
                        )
                    mark_uses[cohort] += 1
                    mark_keys.add(
                        (str(symbol), "1h", int(open_times[index]))
                    )

    mark_frame = pd.DataFrame(
        sorted(mark_keys),
        columns=["symbol", "timeframe", "open_time"],
    )
    mark_frame["is_path"] = False
    mark_frame["is_funding_mark"] = True
    key_frame = (
        pd.concat([path_frame, mark_frame], ignore_index=True)
        .groupby(
            ["symbol", "timeframe", "open_time"], as_index=False
        )[["is_path", "is_funding_mark"]]
        .max()
        .sort_values(["symbol", "timeframe", "open_time"])
        .reset_index(drop=True)
    )
    key_frame = key_frame.astype(
        {
            "symbol": "string",
            "timeframe": "string",
            "open_time": "int64",
            "is_path": "bool",
            "is_funding_mark": "bool",
        }
    )
    path_set = set(
        zip(
            path_frame["symbol"].astype(str),
            path_frame["timeframe"].astype(str),
            path_frame["open_time"].astype("int64"),
        )
    )
    day_units = {
        (
            str(row.symbol),
            str(row.timeframe),
            datetime.fromtimestamp(
                int(row.open_time) / 1000, tz=timezone.utc
            )
            .date()
            .isoformat(),
        )
        for row in key_frame.itertuples(index=False)
    }
    counts = {
        "included_attempts": len(included),
        "unique_path_keys": len(path_frame),
        "funding_mark_uses": sum(mark_uses.values()),
        "funding_mark_uses_by_cohort": dict(sorted(mark_uses.items())),
        "unique_funding_mark_keys": len(mark_keys),
        "funding_mark_keys_outside_path": len(mark_keys - path_set),
        "total_unique_audit_keys": len(key_frame),
    }
    return key_frame, day_units, counts


def verify_sealed_plans(root: Path) -> dict[str, Any]:
    root = root.resolve()
    load_v2_2_contract(root)
    sealed = pd.read_parquet(root / PATH_PARQUET_REL)
    expected_columns = [
        "symbol",
        "timeframe",
        "open_time",
        "is_path",
        "is_funding_mark",
    ]
    if list(sealed.columns) != expected_columns or len(sealed) != 1878461:
        raise ProductionPublicV2Error("sealed path parquet schema/count drift")
    if ordered_key_digest(sealed) != EXPECTED_PATH_ORDERED:
        raise ProductionPublicV2Error("sealed path ordered digest drift")

    derived, derived_days, counts = derive_frozen_population(root)
    if ordered_key_digest(derived) != EXPECTED_PATH_ORDERED:
        raise ProductionPublicV2Error("independent population digest mismatch")
    if not derived.equals(sealed.astype(derived.dtypes.to_dict())):
        raise ProductionPublicV2Error("independent population differs from seal")
    for key in (
        "included_attempts",
        "unique_path_keys",
        "funding_mark_uses",
        "unique_funding_mark_keys",
        "funding_mark_keys_outside_path",
        "total_unique_audit_keys",
    ):
        if counts[key] != EXPECTED_COUNTS[key]:
            raise ProductionPublicV2Error(f"population count drift: {key}")

    plan = load_json(root / DAY_PLAN_REL)
    units = plan.get("units", [])
    planned = {
        (str(x["symbol"]), str(x["timeframe"]), str(x["utc_day"]))
        for x in units
    }
    if planned != derived_days or len(units) != len(planned):
        raise ProductionPublicV2Error("UTC-day plan identity drift")
    actions = Counter(str(x["source_action"]) for x in units)
    if actions != {
        "FETCH_ADDITIONAL": 29747,
        "REUSE_VERIFIED_V2_1_1": 1280,
    }:
        raise ProductionPublicV2Error("UTC-day source-action drift")
    return {
        "schema_version": "ProductionPublicFinalityPlanVerificationV2_2",
        "stamp": STAMP,
        "path_ordered_content_sha256": EXPECTED_PATH_ORDERED,
        "path_key_plan_payload_sha256": EXPECTED_PATH_PAYLOAD,
        "utc_day_plan_payload_sha256": EXPECTED_DAY_PAYLOAD,
        "counts": counts,
        "day_unit_count": len(planned),
        "source_actions": dict(sorted(actions.items())),
        "verdict": "PASS",
    }
