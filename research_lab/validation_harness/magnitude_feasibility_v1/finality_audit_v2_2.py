from __future__ import annotations

import argparse
import asyncio
import io
import json
import ssl
import stat
import zipfile
from collections import Counter
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any, Mapping

import httpx
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    kline_paths,
    load_funding,
    load_klines,
    sha256_file,
)

from . import AS_OF_EXCLUSIVE_MS, DATA_START_MS
from .production_public_common_v2 import (
    FAPI_HOST,
    INPUT_SNAPSHOT_REL,
    STAMP,
    VISION_HOST,
    ResponseContractViolation,
    ResumeValidationError,
    UnresolvedSeriesFailure,
    canonical_json_bytes,
    canonical_sha256,
    load_json,
    load_yaml,
    parse_utc_ms,
    sha256_bytes,
    utc_now,
)
from .production_public_common_v2_1 import (
    CARRY_MANIFEST_REL,
    V2_FETCH_ROOT_REL,
)
from .production_public_common_v2_2 import (
    AUDIT_ROOT_REL,
    CONTRACT_REL,
    DAY_PLAN_REL,
    EXPECTED,
    EXPECTED_COUNTS,
    IMPLEMENTATION_SEAL_REL,
    OPERATOR_SEAL_REL,
    PATH_PARQUET_REL,
    RUN1_ATTEMPT_REL,
    load_v2_2_contract,
    verify_sealed_plans,
)
from .production_public_fetch_v2 import (
    ArtifactStore,
    AsyncRateLimiter,
    DayResult,
    DayUnit,
    PublicHttpClient,
    _atomic_write,
    _validate_kline_rows,
    _vision_paths,
    parse_published_checksum,
    validate_rest_kline,
)
from .production_public_fetch_v2_1 import parse_vision_archive_v2_1_1
from .production_public_merge_v2 import _load_http_marker


QUANTUM = Decimal("0.000000000001")
LEDGER_AMENDMENT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityLedgerAmendmentV2_2_1.yaml"
)
FAILED_LEDGER_IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityLedgerImplementationSealV2_2_1.json"
)
LEDGER_IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityLedgerImplementationSealV2_2_2.json"
)
LEDGER_SEAL_FAILURE_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityLedgerSealFailureV2_2_1.json"
)
LEDGER_AMENDMENT_REVIEW_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityLedgerAmendmentClaudeReviewV2_2_1.json"
)
FAILED_LEDGER_SEAL_REVIEW_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityLedgerSealClaudeReviewV2_2_1.json"
)
LEDGER_SEAL_REVIEW_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityLedgerSealIndependentReviewV2_2_2.json"
)
PREFETCH_IMPLEMENTATION_SEAL_SHA256 = (
    "8b9c86f02da48acc646ab41bf766483881e5990f529c3f0af4c50f7efdf8d063"
)
FETCH_REPORT_SHA256 = (
    "c7775591f1c083ec52fba23d6ac3ec8f60d3a48d24c1803a70906250252fd839"
)
FAILED_LEDGER_IMPLEMENTATION_SEAL_SHA256 = (
    "24912ceb3d66f0164a083dbaf40924bedc2d37c3c62dc253ec5d10031191f13e"
)
COMPARE_DECIMAL_FIELDS = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "taker_buy_base",
    "taker_buy_quote",
)
LEDGER_SCHEMA = pa.schema(
    [
        ("symbol", pa.string()),
        ("timeframe", pa.string()),
        ("open_time", pa.int64()),
        ("is_path", pa.bool_()),
        ("is_funding_mark", pa.bool_()),
        ("old_ohlcv", pa.string()),
        ("final_ohlcv", pa.string()),
        ("old_close_time", pa.int64()),
        ("final_close_time", pa.int64()),
        ("old_quote_volume", pa.string()),
        ("final_quote_volume", pa.string()),
        ("old_trade_count", pa.int64()),
        ("final_trade_count", pa.int64()),
        ("old_taker_buy_base", pa.string()),
        ("final_taker_buy_base", pa.string()),
        ("old_taker_buy_quote", pa.string()),
        ("final_taker_buy_quote", pa.string()),
        ("invariant_booleans", pa.string()),
        ("classification", pa.string()),
        ("source", pa.string()),
        ("request_id", pa.string()),
        ("raw_sha256", pa.string()),
        ("stamp", pa.string()),
    ]
)


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    payload = json.dumps(
        dict(value), indent=2, sort_keys=True
    ).encode("utf-8") + b"\n"
    if path.exists():
        if path.read_bytes() != payload:
            raise ResumeValidationError(f"artifact conflicts: {path}")
        return
    _atomic_write(path, payload)


def _canonical_decimal(value: Any) -> str:
    return format(
        Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_EVEN),
        "f",
    )


def _canonical_row(raw: Mapping[str, Any] | pd.Series) -> dict[str, Any]:
    return {
        **{
            field: _canonical_decimal(raw[field])
            for field in COMPARE_DECIMAL_FIELDS
        },
        "close_time": int(raw["close_time"]),
        "trade_count": int(raw["trade_count"]),
    }


def _load_frozen_klines_with_taker(
    data_root: Path,
    symbol: str,
    timeframe: str,
    bounds: ExplicitBounds,
) -> pd.DataFrame:
    required = [
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "close_time",
        "quote_volume",
        "trade_count",
        "taker_buy_base",
        "taker_buy_quote",
        "symbol",
        "timeframe",
    ]
    frames: list[pd.DataFrame] = []
    for path in kline_paths(data_root, symbol, timeframe):
        parquet = pq.ParquetFile(path)
        available = set(parquet.schema_arrow.names)
        missing = set(required) - available
        if missing:
            raise ResponseContractViolation(
                f"frozen kline partition omits audit columns {sorted(missing)}: {path}"
            )
        frames.append(parquet.read(columns=required).to_pandas())
    if not frames:
        return pd.DataFrame(columns=required)
    frame = pd.concat(frames, ignore_index=True)
    for column in (
        "open",
        "high",
        "low",
        "close",
        "volume",
        "quote_volume",
        "trade_count",
        "taker_buy_base",
        "taker_buy_quote",
    ):
        frame[column] = pd.to_numeric(
            frame[column], errors="coerce"
        ).astype("float64")
    frame["open_time"] = pd.to_numeric(
        frame["open_time"], errors="coerce"
    ).astype("int64")
    frame["close_time"] = pd.to_numeric(
        frame["close_time"], errors="coerce"
    ).astype("int64")
    frame["symbol"] = frame["symbol"].astype(str)
    frame["timeframe"] = frame["timeframe"].astype(str)
    frame = frame[
        frame["open_time"].ge(bounds.start_ms)
        & frame["open_time"].lt(bounds.end_exclusive_ms)
        & frame["close_time"].lt(bounds.end_exclusive_ms)
    ].sort_values(["open_time", "close_time"])
    return frame.drop_duplicates(
        ["symbol", "timeframe", "open_time"], keep="last"
    ).reset_index(drop=True)


def classify_rows(
    old_raw: Mapping[str, Any] | pd.Series,
    final_raw: Mapping[str, Any] | pd.Series | None,
) -> tuple[str, dict[str, bool]]:
    if final_raw is None:
        return "PUBLIC_SOURCE_PATH_GAP", {"final_row_present": False}
    old = _canonical_row(old_raw)
    final = _canonical_row(final_raw)
    exact = all(old[key] == final[key] for key in old)
    if exact:
        return "FINAL_EXACT", {
            "final_row_present": True,
            "all_compared_fields_equal": True,
        }
    old_d = {key: Decimal(value) for key, value in old.items() if key != "trade_count"}
    final_d = {
        key: Decimal(value) for key, value in final.items() if key != "trade_count"
    }
    invariants = {
        "final_row_present": True,
        "open_equal": final["open"] == old["open"],
        "close_time_equal": final["close_time"] == old["close_time"],
        "high_contains_old": final_d["high"] >= old_d["high"],
        "low_contains_old": final_d["low"] <= old_d["low"],
        "old_close_inside_final_envelope": (
            final_d["low"] <= old_d["close"] <= final_d["high"]
        ),
        "volume_non_decreasing": final_d["volume"] >= old_d["volume"],
        "quote_volume_non_decreasing": (
            final_d["quote_volume"] >= old_d["quote_volume"]
        ),
        "trade_count_non_decreasing": (
            final["trade_count"] >= old["trade_count"]
        ),
        "taker_buy_base_non_decreasing": (
            final_d["taker_buy_base"] >= old_d["taker_buy_base"]
        ),
        "taker_buy_quote_non_decreasing": (
            final_d["taker_buy_quote"] >= old_d["taker_buy_quote"]
        ),
        "at_least_one_difference": True,
    }
    classification = (
        "PROVISIONAL_MONOTONIC"
        if all(invariants.values())
        else "SOURCE_CONFLICT_NON_MONOTONIC"
    )
    return classification, invariants


def parse_vision_archive_v2_2(
    body: bytes,
    unit: DayUnit,
    *,
    window_end_exclusive_ms: int,
    maximum_rows: int,
) -> list[list[Any]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile as exc:
        raise ResponseContractViolation("Vision response is not a valid zip") from exc
    members = archive.infolist()
    if len(members) != 1:
        raise ResponseContractViolation("Vision zip must contain one member")
    member = members[0]
    mode = (member.external_attr >> 16) & 0xFFFF
    name = member.filename
    if (
        member.is_dir()
        or stat.S_ISLNK(mode)
        or "/" in name
        or "\\" in name
        or Path(name).name != name
        or Path(name).suffix.lower() != ".csv"
    ):
        raise ResponseContractViolation("Vision zip member is not a regular CSV")
    return parse_vision_archive_v2_1_1(
        body,
        unit,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=maximum_rows,
    )


def verify_implementation_seal(
    root: Path, expected_sha256: str
) -> dict[str, Any]:
    path = root.resolve() / IMPLEMENTATION_SEAL_REL
    if sha256_file(path) != expected_sha256:
        raise ResumeValidationError("V2.2 implementation seal hash drift")
    seal = load_json(path)
    if (
        seal.get("schema_version")
        != "ProductionPublicFinalityAuditImplementationSealV2_2"
        or seal.get("status") != "FROZEN_BEFORE_FIRST_ADDITIONAL_REQUEST"
        or seal.get("authority") != "VALIDATION_ONLY"
        or seal.get("stamp") != STAMP
        or seal.get("operator_seal_sha256") != EXPECTED[OPERATOR_SEAL_REL]
    ):
        raise ResumeValidationError("V2.2 implementation seal status drift")
    unsigned = dict(seal)
    signature = unsigned.pop("signature", {})
    if signature.get("value") != canonical_sha256(unsigned):
        raise ResumeValidationError("V2.2 implementation signature drift")
    files = seal.get("files", {})
    required_files = {
        CONTRACT_REL.as_posix(),
        OPERATOR_SEAL_REL.as_posix(),
        PATH_PARQUET_REL.as_posix(),
        DAY_PLAN_REL.as_posix(),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_fetch_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2_1_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_fetch_v2_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_merge_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2_2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "finality_audit_v2_2.py"
        ),
    }
    missing = required_files - set(files)
    if missing:
        raise ResumeValidationError(
            f"V2.2 implementation seal omits required files: {sorted(missing)}"
        )
    for relative, digest in files.items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != digest:
            raise ResumeValidationError(
                f"V2.2 implementation file drift: {relative}"
            )
    return seal


def verify_ledger_implementation_seal(
    root: Path, expected_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    path = root / LEDGER_IMPLEMENTATION_SEAL_REL
    if sha256_file(path) != expected_sha256:
        raise ResumeValidationError(
            "V2.2.2 ledger implementation seal hash drift"
        )
    seal = load_json(path)
    amendment = load_yaml(root / LEDGER_AMENDMENT_REL)
    review = load_json(root / LEDGER_AMENDMENT_REVIEW_REL)
    seal_review = load_json(root / LEDGER_SEAL_REVIEW_REL)
    audit_root = root / AUDIT_ROOT_REL
    day_markers = sum(
        1
        for _ in (audit_root / "markers" / "days").glob("*.complete.json")
    )
    http_markers = sum(
        1
        for _ in (audit_root / "markers" / "http").glob("*.complete.json")
    )
    if (
        seal.get("schema_version")
        != "ProductionPublicFinalityLedgerImplementationSealV2_2_2"
        or seal.get("status") != "FROZEN_AFTER_FETCH_BEFORE_LEDGER"
        or seal.get("authority") != "VALIDATION_ONLY"
        or seal.get("stamp") != STAMP
        or seal.get("prefetch_implementation_seal_sha256")
        != PREFETCH_IMPLEMENTATION_SEAL_SHA256
        or seal.get("fetch_report_sha256") != FETCH_REPORT_SHA256
        or seal.get("failed_ledger_implementation_seal_sha256")
        != FAILED_LEDGER_IMPLEMENTATION_SEAL_SHA256
        or seal.get("completed_fetch")
        != {
            "day_markers": 29747,
            "http_markers": 29751,
            "network_refetch": "FORBIDDEN",
        }
        or (day_markers, http_markers) != (29747, 29751)
        or seal.get("frozen_scope", {}).get("total_unique_audit_keys")
        != 1878461
        or seal.get("frozen_scope", {}).get("classification_rule_change")
        is not False
        or amendment.get("status")
        != "COUNTERSIGNED_OPERATOR_SCOPE_INHERITED"
        or review.get("verdict") != "PASS_LEDGER_AMENDMENT"
        or any(
            int(review.get("finding_counts", {}).get(level, -1)) != 0
            for level in ("blocker", "high", "medium", "low")
        )
        or seal_review.get("verdict") != "PASS_LEDGER_SEAL"
        or any(
            int(seal_review.get("finding_counts", {}).get(level, -1)) != 0
            for level in ("blocker", "high", "medium", "low")
        )
    ):
        raise ResumeValidationError(
            "V2.2.2 ledger implementation seal status drift"
        )
    unsigned = dict(seal)
    signature = unsigned.pop("signature", {})
    if signature.get("value") != canonical_sha256(unsigned):
        raise ResumeValidationError(
            "V2.2.2 ledger implementation signature drift"
        )
    files = seal.get("files", {})
    required = {
        LEDGER_AMENDMENT_REL.as_posix(),
        LEDGER_AMENDMENT_REVIEW_REL.as_posix(),
        LEDGER_SEAL_REVIEW_REL.as_posix(),
        FAILED_LEDGER_SEAL_REVIEW_REL.as_posix(),
        FAILED_LEDGER_IMPLEMENTATION_SEAL_REL.as_posix(),
        LEDGER_SEAL_FAILURE_REL.as_posix(),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "finality_audit_v2_2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "tests/test_finality_audit_v2_2.py"
        ),
        (
            "research_lab/validation_harness/alpha_discovery_v1/"
            "__init__.py"
        ),
        (
            "research_lab/validation_harness/alpha_discovery_v1/"
            "dataset_panel.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "__init__.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "coverage_merge.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "integrity.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2_1_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_fetch_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_fetch_v2_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_merge_v2.py"
        ),
        (
            AUDIT_ROOT_REL / "fetch_report.json"
        ).as_posix(),
        IMPLEMENTATION_SEAL_REL.as_posix(),
    }
    missing = required - set(files)
    if missing:
        raise ResumeValidationError(
            f"V2.2.2 ledger seal omits required files: {sorted(missing)}"
        )
    for relative, digest in files.items():
        file_path = root / relative
        if not file_path.is_file() or sha256_file(file_path) != digest:
            raise ResumeValidationError(
                f"V2.2.2 ledger implementation file drift: {relative}"
            )
    return seal


def verify_reuse(root: Path) -> dict[str, Any]:
    root = root.resolve()
    contract, _ = load_v2_2_contract(root)
    plan = load_json(root / DAY_PLAN_REL)
    reuse_keys = {
        (x["symbol"], x["timeframe"], x["utc_day"])
        for x in plan["units"]
        if x["source_action"] == "REUSE_VERIFIED_V2_1_1"
    }
    if len(reuse_keys) != EXPECTED_COUNTS["reuse_units"]:
        raise ResumeValidationError("V2.2 reuse count drift")
    carry = load_json(root / CARRY_MANIFEST_REL)
    artifacts = {
        str(x["path"]): str(x["sha256"]) for x in carry["artifacts"]
    }
    units = {
        (
            x["unit"]["symbol"],
            x["unit"]["timeframe"],
            x["unit"]["utc_day"],
        ): x
        for x in carry["units"]
    }
    if not reuse_keys.issubset(units):
        raise ResumeValidationError("V2.2 reuse unit missing from carry")
    fetch_root = root / V2_FETCH_ROOT_REL
    source_counts: Counter[str] = Counter()
    artifact_count = 0
    for key in sorted(reuse_keys):
        item = units[key]
        marker_path = root / item["day_marker_path"]
        relative = marker_path.relative_to(root).as_posix()
        if (
            artifacts.get(relative) != sha256_file(marker_path)
            or sha256_file(marker_path) != item["day_marker_sha256"]
        ):
            raise ResumeValidationError(f"reuse day marker drift: {key}")
        _rows_from_marker(
            fetch_root,
            marker_path,
            str(key[1]),
        )
        marker = load_json(marker_path)
        request_ids = [
            str(marker[field])
            for field in (
                "rest_request_id",
                "vision_request_id",
                "checksum_request_id",
            )
            if marker.get(field)
        ]
        if request_ids != item["request_ids"]:
            raise ResumeValidationError(f"reuse request identity drift: {key}")
        source_counts[str(marker["source"])] += 1
        for request_id in request_ids:
            http_path = (
                fetch_root
                / "markers"
                / "http"
                / f"{request_id}.complete.json"
            )
            http_marker = load_json(http_path)
            raw_path = fetch_root / str(http_marker["raw_path"])
            for artifact_path in (http_path, raw_path):
                rel = artifact_path.relative_to(root).as_posix()
                if artifacts.get(rel) != sha256_file(artifact_path):
                    raise ResumeValidationError(
                        f"reuse artifact hash drift: {rel}"
                    )
                artifact_count += 1
    return {
        "schema_version": "ProductionPublicFinalityReuseVerificationV2_2",
        "stamp": STAMP,
        "unit_count": len(reuse_keys),
        "source_counts": dict(sorted(source_counts.items())),
        "artifact_revalidations": artifact_count,
        "verdict": "PASS",
    }


async def _fetch_day(
    client: PublicHttpClient,
    store: ArtifactStore,
    unit: DayUnit,
    contract: Mapping[str, Any],
) -> DayResult:
    cached = store.load_day(unit)
    if cached is not None:
        # Resume is accepted only after raw bytes and day semantics revalidate.
        _rows_from_marker(
            store.root, store.day_marker_path(unit), unit.timeframe
        )
        return cached
    params = {
        "symbol": unit.symbol,
        "interval": unit.timeframe,
        "startTime": str(unit.day_start_ms),
        "endTime": str(unit.day_end_exclusive_ms - 1),
        "limit": "1000",
    }
    rest = await client.get(
        source_host=FAPI_HOST,
        source_path="/fapi/v1/klines",
        params=params,
        kind="rest_kline",
        accepted_statuses=(200, 400),
    )
    maximum_rows = int(
        contract["row_validation"]["maximum_rows_per_day"][unit.timeframe]
    )
    rows, vision_eligible = validate_rest_kline(
        rest,
        unit,
        window_end_exclusive_ms=AS_OF_EXCLUSIVE_MS,
        maximum_rows=maximum_rows,
    )
    await store.append_validated(
        rest,
        row_count=len(rows),
        outcome=(
            "validated_vision_eligible"
            if vision_eligible
            else "validated_rest_authoritative"
        ),
    )
    if not vision_eligible:
        return store.commit_day(
            unit,
            source="rest",
            rows=len(rows),
            rest=rest,
            vision=None,
            checksum=None,
            published_checksum=None,
        )
    archive_path, checksum_path = _vision_paths(unit)
    vision = await client.get(
        source_host=VISION_HOST,
        source_path=archive_path,
        params={},
        kind="vision_archive",
        accepted_statuses=(200, 404),
    )
    if vision.status == 404:
        await store.append_validated(
            vision,
            row_count=0,
            outcome="validated_vision_absent_path_gap",
        )
        return store.commit_day(
            unit,
            source="path_gap",
            rows=0,
            rest=rest,
            vision=vision,
            checksum=None,
            published_checksum=None,
        )
    checksum = await client.get(
        source_host=VISION_HOST,
        source_path=checksum_path,
        params={},
        kind="vision_checksum",
        accepted_statuses=(200,),
    )
    published = parse_published_checksum(
        checksum.body, Path(archive_path).name
    )
    if sha256_bytes(vision.body) != published:
        raise ResponseContractViolation("Vision archive checksum mismatch")
    rows = parse_vision_archive_v2_2(
        vision.body,
        unit,
        window_end_exclusive_ms=AS_OF_EXCLUSIVE_MS,
        maximum_rows=maximum_rows,
    )
    await store.append_validated(
        checksum, row_count=1, outcome="validated_vision_checksum"
    )
    await store.append_validated(
        vision,
        row_count=len(rows),
        outcome="validated_vision_authoritative",
    )
    return store.commit_day(
        unit,
        source="vision",
        rows=len(rows),
        rest=rest,
        vision=vision,
        checksum=checksum,
        published_checksum=published,
    )


def _assert_fetch_not_finalized(audit_root: Path) -> None:
    if (audit_root / "fetch_report.json").exists():
        raise ResumeValidationError(
            "V2.2 fetch is finalized; network refetch is forbidden"
        )


async def fetch_additional(
    root: Path, *, implementation_seal_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    contract, _ = load_v2_2_contract(root)
    verify_implementation_seal(root, implementation_seal_sha256)
    plan = load_json(root / DAY_PLAN_REL)
    additional = [
        DayUnit(x["symbol"], x["timeframe"], x["utc_day"])
        for x in plan["units"]
        if x["source_action"] == "FETCH_ADDITIONAL"
    ]
    if len(additional) != EXPECTED_COUNTS["additional_units"]:
        raise ResumeValidationError("additional fetch plan drift")
    audit_root = root / AUDIT_ROOT_REL
    _assert_fetch_not_finalized(audit_root)
    store = ArtifactStore(audit_root)
    operator_seal = load_json(root / OPERATOR_SEAL_REL)
    run_meta = {
        "schema_version": "ProductionPublicFinalityAuditRunMetaV2_2",
        "stamp": STAMP,
        "implementation_seal_sha256": implementation_seal_sha256,
        "operator_seal_sha256": EXPECTED[OPERATOR_SEAL_REL],
        "created_at_utc": operator_seal["sealed_at_utc"],
    }
    fetch_plan = {
        "schema_version": "ProductionPublicFinalityAdditionalFetchPlanV2_2",
        "stamp": STAMP,
        "utc_day_plan_sha256": EXPECTED[DAY_PLAN_REL],
        "selection_units": [x.payload() for x in additional],
        "selection_unit_count": len(additional),
    }
    fetch_plan["plan_payload_sha256"] = canonical_sha256(fetch_plan)
    store.initialize(run_meta, fetch_plan)
    expected_ids = {canonical_sha256(x.payload()) for x in additional}
    existing = {
        x.name.split(".")[0]
        for x in (audit_root / "markers" / "days").glob("*.complete.json")
    }
    if not existing.issubset(expected_ids):
        raise ResumeValidationError("unplanned V2.2 day marker")

    policy = contract["request_policy"]
    timeout = httpx.Timeout(float(policy["timeout_seconds"]))
    limits = httpx.Limits(
        max_connections=int(policy["max_concurrency"]),
        max_keepalive_connections=int(policy["max_concurrency"]),
    )
    results: list[DayResult] = []
    async with httpx.AsyncClient(
        timeout=timeout,
        limits=limits,
        headers={"User-Agent": "gravity-v2.2-finality-audit/1.0"},
        follow_redirects=False,
        verify=ssl.create_default_context(),
    ) as session:
        client = PublicHttpClient(
            session=session,
            store=store,
            limiter=AsyncRateLimiter(
                int(policy["global_max_requests_per_second"])
            ),
            max_concurrency=int(policy["max_concurrency"]),
            timeout_seconds=int(policy["timeout_seconds"]),
            max_attempts=int(policy["max_attempts"]),
            retry_backoff_seconds=policy["retry_backoff_seconds"],
            retry_http_status=policy["retry_http_status"],
        )
        for offset in range(0, len(additional), 512):
            batch = additional[offset : offset + 512]
            batch_results: list[DayResult] = []

            async def run_one(unit: DayUnit) -> None:
                batch_results.append(
                    await _fetch_day(client, store, unit, contract)
                )

            async with asyncio.TaskGroup() as group:
                for unit in batch:
                    group.create_task(run_one(unit))
            results.extend(batch_results)

    final_ids = {
        x.name.split(".")[0]
        for x in (audit_root / "markers" / "days").glob("*.complete.json")
    }
    if final_ids != expected_ids:
        raise UnresolvedSeriesFailure("V2.2 additional fetch incomplete")
    referenced_http_ids: set[str] = set()
    for path in (audit_root / "markers" / "days").glob("*.complete.json"):
        marker = load_json(path)
        referenced_http_ids.update(
            str(marker[field])
            for field in (
                "rest_request_id",
                "vision_request_id",
                "checksum_request_id",
            )
            if marker.get(field)
        )
    actual_http_ids = {
        path.name.split(".")[0]
        for path in (audit_root / "markers" / "http").glob("*.complete.json")
    }
    if actual_http_ids != referenced_http_ids:
        raise ResumeValidationError(
            "unreferenced or missing V2.2 HTTP marker"
        )
    counts = Counter(result.source for result in results)
    report = {
        "schema_version": "ProductionPublicFinalityFetchReportV2_2",
        "stamp": STAMP,
        "implementation_seal_sha256": implementation_seal_sha256,
        "selection_unit_count": len(additional),
        "source_counts": dict(sorted(counts.items())),
        "resumed_units": sum(int(x.resumed) for x in results),
        "completed_at_utc": utc_now(),
        "verdict": (
            "MEASUREMENT_BUILD_INCOMPLETE"
            if counts.get("path_gap", 0)
            else "PASS_FETCH_COMPLETE"
        ),
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    _atomic_json(audit_root / "fetch_report.json", report)
    return report


def _rows_from_marker(
    fetch_root: Path,
    marker_path: Path,
    timeframe: str,
) -> tuple[dict[int, dict[str, Any]], dict[str, str]]:
    marker = load_json(marker_path)
    unit = DayUnit(**marker["unit"])
    maximum_rows = 96 if timeframe == "15m" else 24
    rest_marker, rest_body = _load_http_marker(
        fetch_root, str(marker["rest_request_id"])
    )
    rest = type(
        "RestArtifact",
        (),
        {"status": int(rest_marker["http_status"]), "body": rest_body},
    )()
    rest_rows, eligible = validate_rest_kline(
        rest,
        unit,
        window_end_exclusive_ms=AS_OF_EXCLUSIVE_MS,
        maximum_rows=maximum_rows,
    )
    if marker["source"] == "rest":
        if eligible or len(rest_rows) != int(marker["rows"]):
            raise ResponseContractViolation("REST day semantic drift")
        rows = rest_rows
        authority = rest_marker
        request_id = str(marker["rest_request_id"])
    elif marker["source"] == "vision":
        if not eligible:
            raise ResponseContractViolation("Vision source lacks eligibility")
        vision_marker, vision_body = _load_http_marker(
            fetch_root, str(marker["vision_request_id"])
        )
        checksum_marker, checksum_body = _load_http_marker(
            fetch_root, str(marker["checksum_request_id"])
        )
        published = parse_published_checksum(
            checksum_body,
            Path(vision_marker["request"]["source_path"]).name,
        )
        if (
            int(vision_marker["http_status"]) != 200
            or int(checksum_marker["http_status"]) != 200
            or sha256_bytes(vision_body) != published
            or published != marker.get("published_checksum")
        ):
            raise ResponseContractViolation("Vision checksum drift")
        rows = parse_vision_archive_v2_2(
            vision_body,
            unit,
            window_end_exclusive_ms=AS_OF_EXCLUSIVE_MS,
            maximum_rows=maximum_rows,
        )
        if len(rows) != int(marker["rows"]):
            raise ResponseContractViolation("Vision day row-count drift")
        authority = vision_marker
        request_id = str(marker["vision_request_id"])
    elif marker["source"] == "path_gap":
        if not eligible:
            raise ResponseContractViolation("path-gap lacks Vision eligibility")
        vision_marker, _ = _load_http_marker(
            fetch_root, str(marker["vision_request_id"])
        )
        if (
            int(vision_marker["http_status"]) != 404
            or int(marker["rows"]) != 0
            or marker.get("checksum_request_id")
        ):
            raise ResponseContractViolation("path-gap day semantic drift")
        rows = []
        authority = vision_marker
        request_id = str(marker["vision_request_id"])
    else:
        raise ResponseContractViolation("unknown day source")
    mapped = {
        int(row[0]): {
            "open_time": int(row[0]),
            "open": row[1],
            "high": row[2],
            "low": row[3],
            "close": row[4],
            "volume": row[5],
            "close_time": int(row[6]),
            "quote_volume": row[7],
            "trade_count": int(row[8]),
            "taker_buy_base": row[9],
            "taker_buy_quote": row[10],
        }
        for row in rows
    }
    return mapped, {
        "source": str(marker["source"]),
        "request_id": request_id,
        "raw_sha256": str(authority["response_sha256"]),
    }


def _day_marker_maps(root: Path) -> dict[tuple[str, str, str], tuple[Path, Path]]:
    plan = load_json(root / DAY_PLAN_REL)
    carry = load_json(root / CARRY_MANIFEST_REL)
    carry_units = {
        (
            x["unit"]["symbol"],
            x["unit"]["timeframe"],
            x["unit"]["utc_day"],
        ): root / x["day_marker_path"]
        for x in carry["units"]
    }
    result: dict[tuple[str, str, str], tuple[Path, Path]] = {}
    audit_root = root / AUDIT_ROOT_REL
    for item in plan["units"]:
        key = (item["symbol"], item["timeframe"], item["utc_day"])
        if item["source_action"] == "REUSE_VERIFIED_V2_1_1":
            result[key] = (root / V2_FETCH_ROOT_REL, carry_units[key])
        else:
            unit = DayUnit(*key)
            result[key] = (
                audit_root,
                audit_root
                / "markers"
                / "days"
                / f"{canonical_sha256(unit.payload())}.complete.json",
            )
    return result


def _ledger_record(
    key: Any,
    old: Mapping[str, Any],
    final: Mapping[str, Any] | None,
    provenance: Mapping[str, str],
) -> dict[str, Any]:
    classification, invariants = classify_rows(old, final)
    old_c = _canonical_row(old)
    final_c = _canonical_row(final) if final is not None else None

    def ohlcv(row: dict[str, Any] | None) -> str | None:
        if row is None:
            return None
        return canonical_json_bytes(
            {name: row[name] for name in ("open", "high", "low", "close", "volume")}
        ).decode("utf-8")

    return {
        "symbol": str(key.symbol),
        "timeframe": str(key.timeframe),
        "open_time": int(key.open_time),
        "is_path": bool(key.is_path),
        "is_funding_mark": bool(key.is_funding_mark),
        "old_ohlcv": ohlcv(old_c),
        "final_ohlcv": ohlcv(final_c),
        "old_close_time": old_c["close_time"],
        "final_close_time": (
            final_c["close_time"] if final_c is not None else None
        ),
        "old_quote_volume": old_c["quote_volume"],
        "final_quote_volume": (
            final_c["quote_volume"] if final_c is not None else None
        ),
        "old_trade_count": old_c["trade_count"],
        "final_trade_count": (
            final_c["trade_count"] if final_c is not None else None
        ),
        "old_taker_buy_base": old_c["taker_buy_base"],
        "final_taker_buy_base": (
            final_c["taker_buy_base"] if final_c is not None else None
        ),
        "old_taker_buy_quote": old_c["taker_buy_quote"],
        "final_taker_buy_quote": (
            final_c["taker_buy_quote"] if final_c is not None else None
        ),
        "invariant_booleans": canonical_json_bytes(invariants).decode("utf-8"),
        "classification": classification,
        "source": provenance["source"],
        "request_id": provenance["request_id"],
        "raw_sha256": provenance["raw_sha256"],
        "stamp": STAMP,
    }


def build_finality_ledger(
    root: Path, *, implementation_seal_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    load_v2_2_contract(root)
    verify_ledger_implementation_seal(
        root, implementation_seal_sha256
    )
    verify_reuse(root)
    keys = pd.read_parquet(root / PATH_PARQUET_REL)
    marker_maps = _day_marker_maps(root)
    if any(not marker.is_file() for _, marker in marker_maps.values()):
        raise UnresolvedSeriesFailure("required day marker missing")
    audit_root = root / AUDIT_ROOT_REL
    ledger_path = audit_root / "finality_ledger.parquet"
    if ledger_path.exists():
        raise ResumeValidationError("finality ledger already exists")
    writer = pq.ParquetWriter(
        ledger_path, LEDGER_SCHEMA, compression="zstd"
    )
    counts: Counter[str] = Counter()
    try:
        for (symbol, timeframe), group in keys.groupby(
            ["symbol", "timeframe"], sort=True
        ):
            old = _load_frozen_klines_with_taker(
                root / INPUT_SNAPSHOT_REL,
                str(symbol),
                str(timeframe),
                ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS),
            ).set_index("open_time", drop=False)
            if not old.index.is_unique:
                raise ResponseContractViolation(
                    f"frozen old-row index is not unique: {symbol} {timeframe}"
                )
            records: list[dict[str, Any]] = []
            for utc_day, day_keys in group.assign(
                utc_day=pd.to_datetime(
                    group["open_time"], unit="ms", utc=True
                ).dt.strftime("%Y-%m-%d")
            ).groupby("utc_day", sort=True):
                fetch_root, marker_path = marker_maps[
                    (str(symbol), str(timeframe), str(utc_day))
                ]
                final_rows, provenance = _rows_from_marker(
                    fetch_root, marker_path, str(timeframe)
                )
                for key in day_keys.itertuples(index=False):
                    if int(key.open_time) not in old.index:
                        raise ResponseContractViolation(
                            f"frozen old row missing: {symbol} {timeframe} {key.open_time}"
                        )
                    record = _ledger_record(
                        key,
                        old.loc[int(key.open_time)],
                        final_rows.get(int(key.open_time)),
                        provenance,
                    )
                    counts[record["classification"]] += 1
                    records.append(record)
            if records:
                writer.write_table(
                    pa.Table.from_pylist(records, schema=LEDGER_SCHEMA)
                )
    finally:
        writer.close()
    if sum(counts.values()) != EXPECTED_COUNTS["total_unique_audit_keys"]:
        raise ResponseContractViolation("finality ledger population incomplete")

    exposure_path = _build_exposure(root, ledger_path)
    fatal = counts["SOURCE_CONFLICT_NON_MONOTONIC"]
    gaps = counts["PUBLIC_SOURCE_PATH_GAP"]
    verdict = (
        "SOURCE_CONFLICT"
        if fatal
        else (
            "MEASUREMENT_BUILD_INCOMPLETE"
            if gaps
            else "PASS_FINALITY_MEASURED"
        )
    )
    summary = {
        "schema_version": "ProductionPublicFinalitySummaryV2_2",
        "stamp": STAMP,
        "implementation_seal_sha256": implementation_seal_sha256,
        "total_unique_audit_keys": sum(counts.values()),
        "classification_counts": dict(sorted(counts.items())),
        "finality_ledger_sha256": sha256_file(ledger_path),
        "included_attempt_exposure_sha256": sha256_file(exposure_path),
        "corrected_snapshot_created": False,
        "economic_outcome_calculated": False,
        "verdict": verdict,
    }
    summary["summary_payload_sha256"] = canonical_sha256(summary)
    summary_path = audit_root / "finality_summary.json"
    _atomic_json(summary_path, summary)
    signed = {
        "schema_version": "ProductionPublicFinalitySignedReportV2_2",
        "stamp": STAMP,
        "authority": "VALIDATION_ONLY",
        "promotion_eligible": False,
        "summary_path": summary_path.relative_to(root).as_posix(),
        "summary_sha256": sha256_file(summary_path),
        "verdict": verdict,
        "created_at_utc": utc_now(),
    }
    signed["signature"] = {
        "algorithm": "sha256_canonical_json_excluding_signature",
        "signer": "OpenAI Codex",
        "value": canonical_sha256(signed),
    }
    _atomic_json(audit_root / "signed_report.json", signed)
    return summary


def _build_exposure(root: Path, ledger_path: Path) -> Path:
    classes = pd.read_parquet(
        ledger_path,
        columns=["symbol", "timeframe", "open_time", "classification"],
    )
    attempts = pd.read_parquet(root / RUN1_ATTEMPT_REL)
    attempts = attempts[attempts["included"].astype(bool)][
        ["cohort", "symbol", "decision_time"]
    ].copy()
    rules = {
        "15m_to_1h": ("15m", 900_000, 3_600_000),
        "1h_to_4h": ("1h", 3_600_000, 14_400_000),
    }
    links: list[pd.DataFrame] = []
    for cohort, (timeframe, step_ms, _) in rules.items():
        base = attempts[attempts["cohort"].eq(cohort)].copy()
        repeated = base.loc[base.index.repeat(4)].reset_index(drop=True)
        repeated["timeframe"] = timeframe
        repeated["open_time"] = (
            repeated["decision_time"].astype("int64")
            + 1
            + np.tile(np.arange(4, dtype="int64"), len(base)) * step_ms
        )
        repeated["role"] = "path"
        links.append(repeated)

    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    mark_links: list[dict[str, Any]] = []
    for cohort, (_, _, horizon_ms) in rules.items():
        cohort_rows = attempts[attempts["cohort"].eq(cohort)]
        for symbol, group in cohort_rows.groupby("symbol", sort=False):
            funding = load_funding(
                root / INPUT_SNAPSHOT_REL, str(symbol), bounds
            ).frame
            if funding.empty:
                continue
            one_hour = load_klines(
                root / INPUT_SNAPSHOT_REL, str(symbol), "1h", bounds
            ).frame
            funding_times = funding["timestamp"].to_numpy(dtype="int64")
            close_times = one_hour["close_time"].to_numpy(dtype="int64")
            open_times = one_hour["open_time"].to_numpy(dtype="int64")
            for row in group.itertuples(index=False):
                entry = int(row.decision_time) + 1
                lo = np.searchsorted(funding_times, entry, side="right")
                hi = np.searchsorted(
                    funding_times, entry + horizon_ms - 1, side="right"
                )
                seen: set[int] = set()
                for event_time in funding_times[lo:hi]:
                    index = int(
                        np.searchsorted(
                            close_times, int(event_time), side="right"
                        )
                        - 1
                    )
                    open_time = int(open_times[index])
                    if open_time in seen:
                        continue
                    seen.add(open_time)
                    mark_links.append(
                        {
                            "cohort": cohort,
                            "symbol": str(symbol),
                            "decision_time": int(row.decision_time),
                            "timeframe": "1h",
                            "open_time": open_time,
                            "role": "funding_mark",
                        }
                    )
    if mark_links:
        links.append(pd.DataFrame(mark_links))
    linked = pd.concat(links, ignore_index=True).merge(
        classes,
        on=["symbol", "timeframe", "open_time"],
        how="left",
        validate="many_to_one",
    )
    if linked["classification"].isna().any():
        raise ResponseContractViolation("attempt exposure has missing class")
    grouped = (
        linked.groupby(
            ["cohort", "symbol", "decision_time", "role", "classification"]
        )
        .size()
        .unstack(["role", "classification"], fill_value=0)
    )
    grouped.columns = [
        f"{role.lower()}__{classification.lower()}_count"
        for role, classification in grouped.columns
    ]
    exposure = grouped.reset_index()
    exposure["stamp"] = STAMP
    path = root / AUDIT_ROOT_REL / "included_attempt_exposure.parquet"
    exposure.to_parquet(path, index=False, compression="zstd")
    return path


def prepare(root: Path) -> dict[str, Any]:
    root = root.resolve()
    audit_root = root / AUDIT_ROOT_REL
    audit_root.mkdir(parents=True, exist_ok=True)
    plan_report = verify_sealed_plans(root)
    reuse_report = verify_reuse(root)
    _atomic_json(audit_root / "sealed_plan_verification.json", plan_report)
    _atomic_json(audit_root / "reuse_verification.json", reuse_report)
    return {"plan": plan_report, "reuse": reuse_report}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=["prepare", "fetch-additional", "build-ledger"],
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--implementation-seal-sha256")
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare(args.root)
    else:
        if not args.implementation_seal_sha256:
            parser.error("--implementation-seal-sha256 is required")
        if args.command == "fetch-additional":
            result = asyncio.run(
                fetch_additional(
                    args.root,
                    implementation_seal_sha256=args.implementation_seal_sha256,
                )
            )
        else:
            result = build_finality_ledger(
                args.root,
                implementation_seal_sha256=args.implementation_seal_sha256,
            )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
