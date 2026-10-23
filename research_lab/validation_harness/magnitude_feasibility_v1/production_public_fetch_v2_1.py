from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import ssl
import zipfile
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

import httpx
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    funding_paths,
    sha256_file,
)

from .production_public_common_v2 import (
    FAPI_HOST,
    VISION_HOST,
    ResponseContractViolation,
    ResumeValidationError,
    UnresolvedSeriesFailure,
    canonical_json_bytes,
    canonical_sha256,
    load_json,
    parse_utc_ms,
    sha256_bytes,
)
from .production_public_common_v2_1 import (
    AERGO_COMPLETION_PLAN_REL,
    CARRY_MANIFEST_REL,
    EXPECTED_AERGO_COMPLETION,
    EXPECTED_FUNDING_SYMBOLS,
    EXPECTED_PRECOMPLETION_UNITS,
    EXPECTED_SELECTION_UNITS,
    EXPECTED_V2_FETCH_PLAN_FILE_SHA256,
    EXPECTED_V2_FETCH_PLAN_PAYLOAD_SHA256,
    FETCH_ROOT_REL,
    FUNDING_FETCH_REPORT_REL,
    INPUT_SNAPSHOT_REL,
    OBSERVED_EMPTY_SYMBOLS,
    RUN1_ATTEMPT_REL,
    V2_FETCH_ROOT_REL,
)
from .production_public_common_v2_1_1 import (
    load_v2_1_1_contract,
    verify_v2_1_1_implementation_seal,
)
from .production_public_fetch_v2 import (
    ArtifactStore,
    AsyncRateLimiter,
    CSV_COLUMNS,
    DayResult,
    DayUnit,
    PublicHttpClient,
    _atomic_write,
    _validate_kline_rows,
    _vision_paths,
    parse_published_checksum,
    validate_funding_page,
    validate_rest_kline,
)
from .production_public_merge_v2 import _load_http_marker, _read_jsonl


@dataclass(frozen=True)
class FundingResultV2_1:
    symbol: str
    page_requests: int
    rows: int
    duplicate_rows: int
    resumed_requests: int
    terminal: str
    observed_empty_rule_a: bool


VISION_OFFICIAL_CSV_COLUMNS = (
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "count",
    "taker_buy_volume",
    "taker_buy_quote_volume",
    "ignore",
)
ACCEPTED_VISION_HEADERS = frozenset(
    {CSV_COLUMNS, VISION_OFFICIAL_CSV_COLUMNS}
)
INHERITED_COMPLETION_PLAN_SEAL_SHA256 = (
    "66e56c3453d6d755bd061b3e381e0232379647c7025f9157411742dfcd701d19"
)


def parse_vision_archive_v2_1_1(
    body: bytes,
    unit: DayUnit,
    *,
    window_end_exclusive_ms: int,
    maximum_rows: int,
) -> list[list[Any]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile as exc:
        raise ResponseContractViolation(
            "Vision response is not a valid zip"
        ) from exc
    members = archive.infolist()
    if len(members) != 1:
        raise ResponseContractViolation(
            "Vision zip must contain exactly one member"
        )
    member = members[0]
    member_path = Path(member.filename)
    if (
        member.is_dir()
        or member_path.name != member.filename
        or member_path.suffix.lower() != ".csv"
    ):
        raise ResponseContractViolation("Vision zip member path is invalid")
    try:
        text = archive.read(member).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ResponseContractViolation(
            "Vision CSV is not UTF-8"
        ) from exc
    csv_rows = list(csv.reader(io.StringIO(text)))
    if csv_rows and tuple(csv_rows[0]) in ACCEPTED_VISION_HEADERS:
        csv_rows = csv_rows[1:]
    normalized: list[list[Any]] = []
    for row in csv_rows:
        if len(row) != len(CSV_COLUMNS):
            raise ResponseContractViolation(
                "Vision CSV row has wrong column count"
            )
        normalized.append(row)
    return _validate_kline_rows(
        normalized,
        day_start_ms=unit.day_start_ms,
        day_end_exclusive_ms=unit.day_end_exclusive_ms,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=maximum_rows,
    )


async def fetch_day_v2_1_1(
    client: PublicHttpClient,
    store: ArtifactStore,
    unit: DayUnit,
    contract: Mapping[str, Any],
    *,
    window_end_exclusive_ms: int,
) -> DayResult:
    cached = store.load_day(unit)
    if cached is not None:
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
    rows, vision_eligible = validate_rest_kline(
        rest,
        unit,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=int(
            contract["rest_kline_day_validation"]["maximum_rows"]
        ),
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
    rows = parse_vision_archive_v2_1_1(
        vision.body,
        unit,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=int(
            contract["rest_kline_day_validation"]["maximum_rows"]
        ),
    )
    await store.append_validated(
        checksum,
        row_count=1,
        outcome="validated_vision_checksum",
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


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    payload = (
        json.dumps(dict(value), indent=2, sort_keys=True).encode("utf-8")
        + b"\n"
    )
    if path.exists():
        if path.read_bytes() != payload:
            raise ResumeValidationError(f"artifact conflicts: {path}")
        return
    _atomic_write(path, payload)


def load_sealed_plan(root: Path) -> dict[str, Any]:
    path = root.resolve() / V2_FETCH_ROOT_REL / "fetch_plan.json"
    if sha256_file(path) != EXPECTED_V2_FETCH_PLAN_FILE_SHA256:
        raise ResumeValidationError("V2 fetch-plan whole-file hash drift")
    plan = load_json(path)
    payload = dict(plan)
    expected = str(payload.pop("plan_payload_sha256", ""))
    if (
        expected != EXPECTED_V2_FETCH_PLAN_PAYLOAD_SHA256
        or canonical_sha256(payload) != expected
    ):
        raise ResumeValidationError("V2 fetch-plan payload drift")
    if (
        int(plan.get("selection_unit_count", -1))
        != EXPECTED_SELECTION_UNITS
        or int(plan.get("funding_symbol_count", -1))
        != EXPECTED_FUNDING_SYMBOLS
    ):
        raise ResumeValidationError("V2 fetch-plan count drift")
    return plan


def verify_observed_empty_preconditions(root: Path) -> None:
    attempts = pd.read_parquet(
        root / RUN1_ATTEMPT_REL,
        columns=["cohort", "symbol", "included", "exclusion_reason"],
    )
    selected = attempts[attempts["symbol"].isin(OBSERVED_EMPTY_SYMBOLS)]
    expected_counts = {"15m_to_1h": 5040, "1h_to_4h": 1260}
    actual_counts = selected.groupby("cohort").size().to_dict()
    if (
        len(selected) != 6300
        or actual_counts != expected_counts
        or int(selected["included"].sum()) != 0
    ):
        raise ResponseContractViolation(
            "observed-empty run1 precondition drift"
        )
    expected_reasons = {
        ("15m_to_1h", "path_gap_or_invalid"): 4496,
        ("15m_to_1h", "funding_cadence_unknown"): 544,
        ("1h_to_4h", "path_gap_or_invalid"): 1120,
        ("1h_to_4h", "funding_cadence_unknown"): 140,
    }
    actual_reasons = {
        (str(cohort), str(reason)): int(count)
        for (cohort, reason), count in selected.groupby(
            ["cohort", "exclusion_reason"], dropna=False
        ).size().items()
    }
    if actual_reasons != expected_reasons:
        raise ResponseContractViolation(
            "observed-empty run1 exclusion-reason drift"
        )
    snapshot = root / INPUT_SNAPSHOT_REL
    for symbol in OBSERVED_EMPTY_SYMBOLS:
        if funding_paths(snapshot, symbol):
            raise ResponseContractViolation(
                f"observed-empty snapshot funding exists: {symbol}"
            )


def _unit_key(payload: Mapping[str, Any]) -> tuple[str, str, str]:
    return (
        str(payload["symbol"]),
        str(payload["timeframe"]),
        str(payload["utc_day"]),
    )


def marker_state(
    root: Path,
    plan: Mapping[str, Any],
    *,
    completion_units: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    fetch_root = root.resolve() / V2_FETCH_ROOT_REL
    expected = {
        _unit_key(payload): dict(payload)
        for payload in plan["selection_units"]
    }
    present: dict[tuple[str, str, str], Path] = {}
    for path in sorted((fetch_root / "markers" / "days").glob("*.complete.json")):
        marker = load_json(path)
        payload = marker.get("unit")
        if not isinstance(payload, dict):
            raise ResumeValidationError("day marker unit is invalid")
        key = _unit_key(payload)
        if key in present:
            raise ResumeValidationError(f"duplicate day marker: {key}")
        if (
            key not in expected
            or path.name != f"{canonical_sha256(payload)}.complete.json"
        ):
            raise ResumeValidationError(f"unplanned day marker: {key}")
        present[key] = path
    missing = sorted(set(expected) - set(present))
    extra = sorted(set(present) - set(expected))
    if extra:
        raise ResumeValidationError(f"extra day markers: {extra[:3]}")
    counts = Counter((symbol, timeframe) for symbol, timeframe, _ in missing)
    exact_missing = {
        ("AERGOUSDT", "15m"): EXPECTED_AERGO_COMPLETION["15m"],
        ("AERGOUSDT", "1h"): EXPECTED_AERGO_COMPLETION["1h"],
    }
    state = "COMPLETE" if not missing else "PRECOMPLETION"
    if missing and completion_units is not None:
        completion_keys = {_unit_key(payload) for payload in completion_units}
        if (
            len(completion_keys) != sum(EXPECTED_AERGO_COMPLETION.values())
            or not completion_keys.issubset(expected)
            or any(key[0] != "AERGOUSDT" for key in completion_keys)
            or not set(missing).issubset(completion_keys)
            or not (set(expected) - completion_keys).issubset(present)
            or not set(present).issubset(set(expected))
        ):
            raise ResumeValidationError(
                "partial marker state escapes sealed completion plan"
            )
        state = (
            "PRECOMPLETION"
            if len(missing) == len(completion_keys)
            else "BOUNDED_PARTIAL"
        )
    elif state == "PRECOMPLETION":
        if (
            len(present) != EXPECTED_PRECOMPLETION_UNITS
            or len(missing) != sum(EXPECTED_AERGO_COMPLETION.values())
            or dict(counts) != exact_missing
        ):
            raise ResumeValidationError(
                "day-marker complement is not the sealed 98-unit AERGO set"
            )
    elif len(present) != EXPECTED_SELECTION_UNITS:
        raise ResumeValidationError("completed day-marker count drift")
    return {
        "state": state,
        "present": present,
        "missing": missing,
        "expected": expected,
    }


def validate_completion_plan(
    result: Mapping[str, Any],
    plan: Mapping[str, Any],
    *,
    implementation_seal_sha256: str,
) -> dict[str, Any]:
    validated = dict(result)
    payload = dict(validated)
    expected = str(payload.pop("plan_payload_sha256", ""))
    if canonical_sha256(payload) != expected:
        raise ResumeValidationError("AERGO completion-plan hash drift")
    units = validated.get("units", [])
    counts = Counter(
        (str(unit["symbol"]), str(unit["timeframe"])) for unit in units
    )
    if (
        validated.get("schema_version") != "BoundedAergoCompletionPlanV2_1"
        or validated.get("stamp") != "NOT_PROMOTION_ELIGIBLE"
        or validated.get("implementation_seal_sha256")
        not in {
            implementation_seal_sha256,
            INHERITED_COMPLETION_PLAN_SEAL_SHA256,
        }
        or validated.get("v2_fetch_plan_file_sha256")
        != EXPECTED_V2_FETCH_PLAN_FILE_SHA256
        or len(units) != 98
        or dict(counts)
        != {
            ("AERGOUSDT", "15m"): 51,
            ("AERGOUSDT", "1h"): 47,
        }
        or not {_unit_key(unit) for unit in units}.issubset(
            {_unit_key(unit) for unit in plan["selection_units"]}
        )
    ):
        raise ResumeValidationError("AERGO completion-plan scope drift")
    return validated


def load_or_create_completion_plan(
    root: Path,
    plan: Mapping[str, Any],
    state: Mapping[str, Any],
    *,
    implementation_seal_sha256: str,
) -> dict[str, Any]:
    path = root / AERGO_COMPLETION_PLAN_REL
    if path.exists():
        result = load_json(path)
    else:
        if state["state"] != "PRECOMPLETION":
            raise ResumeValidationError(
                "AERGO completion plan missing outside precompletion state"
            )
        result = {
            "schema_version": "BoundedAergoCompletionPlanV2_1",
            "stamp": "NOT_PROMOTION_ELIGIBLE",
            "implementation_seal_sha256": implementation_seal_sha256,
            "v2_fetch_plan_file_sha256": (
                EXPECTED_V2_FETCH_PLAN_FILE_SHA256
            ),
            "units": [
                state["expected"][key] for key in sorted(state["missing"])
            ],
        }
        result["plan_payload_sha256"] = canonical_sha256(result)
        _atomic_json(path, result)
    return validate_completion_plan(
        result,
        plan,
        implementation_seal_sha256=implementation_seal_sha256,
    )


def _http_client(
    session: httpx.AsyncClient,
    store: ArtifactStore,
    policy: Mapping[str, Any],
) -> PublicHttpClient:
    return PublicHttpClient(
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


async def complete_aergo_klines(
    root: Path, *, implementation_seal_sha256: str
) -> list[DayResult]:
    root = root.resolve()
    contract, _ = load_v2_1_1_contract(root)
    verify_v2_1_1_implementation_seal(root, implementation_seal_sha256)
    plan = load_sealed_plan(root)
    completion_path = root / AERGO_COMPLETION_PLAN_REL
    if completion_path.exists():
        existing_plan = validate_completion_plan(
            load_json(completion_path),
            plan,
            implementation_seal_sha256=implementation_seal_sha256,
        )
        state = marker_state(
            root, plan, completion_units=existing_plan.get("units", [])
        )
    else:
        state = marker_state(root, plan)
    if state["state"] == "COMPLETE":
        return []
    completion_plan = load_or_create_completion_plan(
        root,
        plan,
        state,
        implementation_seal_sha256=implementation_seal_sha256,
    )
    state = marker_state(
        root, plan, completion_units=completion_plan["units"]
    )
    preexisting_day_hashes = {
        path.relative_to(root).as_posix(): sha256_file(path)
        for path in state["present"].values()
    }
    units = [DayUnit(**state["expected"][key]) for key in state["missing"]]
    if (
        not units
        or len(units) > 98
        or any(unit.symbol != "AERGOUSDT" for unit in units)
    ):
        raise ResumeValidationError("bounded completion scope drift")
    fetch_root = root / V2_FETCH_ROOT_REL
    store = ArtifactStore(fetch_root)
    policy = contract["request_policy"]
    timeout = httpx.Timeout(float(policy["timeout_seconds"]))
    limits = httpx.Limits(
        max_connections=int(policy["max_concurrency"]),
        max_keepalive_connections=int(policy["max_concurrency"]),
    )
    results: list[DayResult] = []
    lock = asyncio.Lock()
    async with httpx.AsyncClient(
        timeout=timeout,
        limits=limits,
        headers={"User-Agent": str(policy["user_agent"])},
        follow_redirects=False,
        verify=ssl.create_default_context(),
    ) as session:
        client = _http_client(session, store, policy)

        async def run_one(unit: DayUnit) -> None:
            result = await fetch_day_v2_1_1(
                client,
                store,
                unit,
                contract,
                window_end_exclusive_ms=parse_utc_ms(
                    contract["window"]["end_exclusive"]
                ),
            )
            async with lock:
                results.append(result)

        async with asyncio.TaskGroup() as group:
            for unit in units:
                group.create_task(run_one(unit))
    final = marker_state(
        root, plan, completion_units=completion_plan["units"]
    )
    if final["state"] != "COMPLETE" or len(results) != len(units):
        raise UnresolvedSeriesFailure("bounded AERGO completion is incomplete")
    for relative, expected in preexisting_day_hashes.items():
        if sha256_file(root / relative) != expected:
            raise ResumeValidationError(
                f"pre-existing day marker mutated: {relative}"
            )
    return sorted(
        results, key=lambda item: (item.symbol, item.timeframe, item.utc_day)
    )


def _validate_day_semantics(
    fetch_root: Path,
    path: Path,
    *,
    end_ms: int,
    maximum_rows: int,
) -> tuple[dict[str, Any], list[str]]:
    marker = load_json(path)
    payload = marker.get("unit")
    if (
        not isinstance(payload, dict)
        or path.name.split(".")[0] != canonical_sha256(payload)
    ):
        raise ResponseContractViolation("day marker identity drift")
    unit = DayUnit(**payload)
    source = str(marker.get("source"))
    request_ids = [
        str(marker[field])
        for field in (
            "rest_request_id",
            "vision_request_id",
            "checksum_request_id",
        )
        if marker.get(field)
    ]
    rest_marker, rest_body = _load_http_marker(
        fetch_root, str(marker["rest_request_id"])
    )
    rest = type(
        "RestArtifact",
        (),
        {"status": int(rest_marker["http_status"]), "body": rest_body},
    )()
    rest_rows, vision_eligible = validate_rest_kline(
        rest,
        unit,
        window_end_exclusive_ms=end_ms,
        maximum_rows=maximum_rows,
    )
    if source == "rest":
        if vision_eligible or len(rest_rows) != int(marker["rows"]):
            raise ResponseContractViolation("REST day semantic drift")
    else:
        if not vision_eligible:
            raise ResponseContractViolation("Vision eligibility drift")
        vision_marker, vision_body = _load_http_marker(
            fetch_root, str(marker["vision_request_id"])
        )
        if source == "path_gap":
            if (
                int(vision_marker["http_status"]) != 404
                or int(marker["rows"]) != 0
                or marker.get("checksum_request_id")
            ):
                raise ResponseContractViolation("path-gap semantic drift")
        elif source == "vision":
            checksum_marker, checksum_body = _load_http_marker(
                fetch_root, str(marker["checksum_request_id"])
            )
            archive_name = Path(
                str(vision_marker["request"]["source_path"])
            ).name
            published = parse_published_checksum(
                checksum_body, archive_name
            )
            rows = parse_vision_archive_v2_1_1(
                vision_body,
                unit,
                window_end_exclusive_ms=end_ms,
                maximum_rows=maximum_rows,
            )
            if (
                int(vision_marker["http_status"]) != 200
                or int(checksum_marker["http_status"]) != 200
                or published != marker.get("published_checksum")
                or sha256_bytes(vision_body) != published
                or len(rows) != int(marker["rows"])
            ):
                raise ResponseContractViolation("Vision day semantic drift")
        else:
            raise ResponseContractViolation("day source drift")
    return marker, request_ids


def build_kline_carry_manifest(
    root: Path, *, implementation_seal_sha256: str
) -> tuple[Path, str]:
    root = root.resolve()
    contract, _ = load_v2_1_1_contract(root)
    verify_v2_1_1_implementation_seal(root, implementation_seal_sha256)
    plan = load_sealed_plan(root)
    completion_path = root / AERGO_COMPLETION_PLAN_REL
    completion_units = None
    if completion_path.exists():
        completion_units = validate_completion_plan(
            load_json(completion_path),
            plan,
            implementation_seal_sha256=implementation_seal_sha256,
        )["units"]
    completion_plan = load_or_create_completion_plan(
        root,
        plan,
        marker_state(
            root,
            plan,
            completion_units=completion_units,
        ),
        implementation_seal_sha256=implementation_seal_sha256,
    )
    state = marker_state(
        root, plan, completion_units=completion_plan["units"]
    )
    if state["state"] != "COMPLETE":
        raise ResumeValidationError("carry-forward requires 18706 day markers")
    fetch_root = root / V2_FETCH_ROOT_REL
    destination = root / CARRY_MANIFEST_REL
    ledger_destination = destination.parent / "kline_request_ledger.jsonl"
    end_ms = parse_utc_ms(contract["window"]["end_exclusive"])
    maximum_rows = int(
        contract["rest_kline_day_validation"]["maximum_rows"]
    )
    artifacts: dict[str, dict[str, Any]] = {}
    request_ids: set[str] = set()
    sources: Counter[str] = Counter()
    units: list[dict[str, Any]] = []
    for path in sorted(state["present"].values()):
        marker, ids = _validate_day_semantics(
            fetch_root, path, end_ms=end_ms, maximum_rows=maximum_rows
        )
        sources[str(marker["source"])] += 1
        request_ids.update(ids)
        units.append(
            {
                "unit": marker["unit"],
                "source": marker["source"],
                "rows": int(marker["rows"]),
                "day_marker_path": path.relative_to(root).as_posix(),
                "day_marker_sha256": sha256_file(path),
                "request_ids": ids,
            }
        )
        artifacts[path.relative_to(root).as_posix()] = {
            "sha256": sha256_file(path),
            "kind": "day_marker",
        }
    for request_id in sorted(request_ids):
        marker_path = fetch_root / "markers" / "http" / (
            f"{request_id}.complete.json"
        )
        marker, _ = _load_http_marker(fetch_root, request_id)
        if marker.get("kind") == "rest_funding":
            raise ResponseContractViolation(
                "funding HTTP marker entered kline carry-forward"
            )
        raw_path = fetch_root / str(marker["raw_path"])
        for artifact_path, kind in (
            (marker_path, str(marker["kind"])),
            (raw_path, f"{marker['kind']}_raw"),
        ):
            artifacts[artifact_path.relative_to(root).as_posix()] = {
                "sha256": sha256_file(artifact_path),
                "kind": kind,
            }
    ledger = _read_jsonl(fetch_root / "request_ledger.jsonl")
    projected = [
        row for row in ledger if str(row.get("request_id")) in request_ids
    ]
    if not projected or any(
        row.get("source_path") == "/fapi/v1/fundingRate"
        for row in projected
    ):
        raise ResponseContractViolation("kline ledger projection drift")
    ledger_payload = b"".join(
        canonical_json_bytes(row) + b"\n" for row in projected
    )
    if ledger_destination.exists():
        if ledger_destination.read_bytes() != ledger_payload:
            raise ResumeValidationError("kline ledger projection conflicts")
    else:
        _atomic_write(ledger_destination, ledger_payload)
    manifest = {
        "schema_version": "ProductionPublicKlineCarryForwardManifestV2_1",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "implementation_seal_sha256": implementation_seal_sha256,
        "source_root": V2_FETCH_ROOT_REL.as_posix(),
        "fetch_plan_file_sha256": EXPECTED_V2_FETCH_PLAN_FILE_SHA256,
        "fetch_plan_payload_sha256": EXPECTED_V2_FETCH_PLAN_PAYLOAD_SHA256,
        "bounded_completion_plan": {
            "path": AERGO_COMPLETION_PLAN_REL.as_posix(),
            "sha256": sha256_file(root / AERGO_COMPLETION_PLAN_REL),
            "unit_count": 98,
        },
        "selection_unit_count": len(units),
        "source_counts": dict(sorted(sources.items())),
        "request_id_count": len(request_ids),
        "funding_artifact_count": 0,
        "ledger_projection": {
            "path": ledger_destination.relative_to(root).as_posix(),
            "sha256": sha256_file(ledger_destination),
            "row_count": len(projected),
            "funding_row_count": 0,
        },
        "artifacts": [
            {"path": path, **details}
            for path, details in sorted(artifacts.items())
        ],
        "units": units,
    }
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    _atomic_json(destination, manifest)
    return destination, sha256_file(destination)


async def fetch_funding_symbol_v2_1(
    client: PublicHttpClient,
    symbol: str,
    contract: Mapping[str, Any],
    *,
    window_start_ms: int,
    window_end_exclusive_ms: int,
) -> FundingResultV2_1:
    rule = contract["rest_funding_pagination"]
    cursor = window_start_ms
    page_requests = total_rows = duplicates = resumed = 0
    terminal = ""
    while True:
        if page_requests >= int(rule["maximum_pages_per_symbol"]):
            raise ResponseContractViolation(
                f"funding maximum pages exceeded: {symbol}"
            )
        params = {
            "symbol": symbol,
            "startTime": str(cursor),
            "endTime": str(window_end_exclusive_ms - 1),
            "limit": str(rule["limit"]),
        }
        artifact = await client.get(
            source_host=FAPI_HOST,
            source_path="/fapi/v1/fundingRate",
            params=params,
            kind="rest_funding",
            accepted_statuses=(200,),
        )
        rows, duplicate_count = validate_funding_page(
            artifact,
            start_ms=cursor,
            end_exclusive_ms=window_end_exclusive_ms,
        )
        await client.store.append_validated(
            artifact,
            row_count=len(rows),
            outcome="validated_funding_page_v2_1",
        )
        page_requests += 1
        total_rows += len(rows)
        duplicates += duplicate_count
        resumed += int(artifact.resumed)
        if not rows:
            terminal = "empty_response"
            break
        next_cursor = int(rows[-1]["fundingTime"]) + 1
        if next_cursor <= cursor:
            raise ResponseContractViolation("funding cursor did not advance")
        if next_cursor >= window_end_exclusive_ms:
            terminal = "end_bound_reached"
            break
        if len(rows) == int(rule["limit"]):
            cursor = next_cursor
            continue
        if page_requests >= int(rule["maximum_pages_per_symbol"]):
            raise ResponseContractViolation(
                f"funding maximum pages exceeded by probe: {symbol}"
            )
        probe = await client.get(
            source_host=FAPI_HOST,
            source_path="/fapi/v1/fundingRate",
            params={
                "symbol": symbol,
                "startTime": str(next_cursor),
                "endTime": str(window_end_exclusive_ms - 1),
                "limit": "1",
            },
            kind="rest_funding",
            accepted_statuses=(200,),
        )
        probe_rows, probe_duplicates = validate_funding_page(
            probe,
            start_ms=next_cursor,
            end_exclusive_ms=window_end_exclusive_ms,
        )
        await client.store.append_validated(
            probe,
            row_count=len(probe_rows),
            outcome="validated_funding_probe_v2_1",
        )
        page_requests += 1
        total_rows += len(probe_rows)
        duplicates += probe_duplicates
        resumed += int(probe.resumed)
        if not probe_rows:
            terminal = "short_page_empty_probe"
            break
        cursor = next_cursor
    observed_empty = total_rows == 0
    if observed_empty and (
        symbol not in OBSERVED_EMPTY_SYMBOLS
        or page_requests != 1
        or terminal != "empty_response"
    ):
        raise UnresolvedSeriesFailure(
            f"unsealed funding series is empty: {symbol}"
        )
    return FundingResultV2_1(
        symbol=symbol,
        page_requests=page_requests,
        rows=total_rows,
        duplicate_rows=duplicates,
        resumed_requests=resumed,
        terminal=(
            "observed_empty_rule_A_uncovered" if observed_empty else terminal
        ),
        observed_empty_rule_a=observed_empty,
    )


async def fetch_all_funding(
    root: Path, *, implementation_seal_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    contract, _ = load_v2_1_1_contract(root)
    verify_v2_1_1_implementation_seal(root, implementation_seal_sha256)
    verify_observed_empty_preconditions(root)
    plan = load_sealed_plan(root)
    carry_path = root / CARRY_MANIFEST_REL
    carry = load_json(carry_path)
    if (
        int(carry.get("selection_unit_count", -1))
        != EXPECTED_SELECTION_UNITS
        or int(carry.get("funding_artifact_count", -1)) != 0
    ):
        raise ResponseContractViolation("carry-forward manifest drift")
    fetch_root = root / FETCH_ROOT_REL
    store = ArtifactStore(fetch_root)
    funding_plan = {
        "schema_version": "ProductionPublicFundingFetchPlanV2_1",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "funding_symbols": plan["funding_symbols"],
        "funding_symbol_count": EXPECTED_FUNDING_SYMBOLS,
        "carry_manifest_sha256": sha256_file(carry_path),
        "v2_fetch_plan_file_sha256": EXPECTED_V2_FETCH_PLAN_FILE_SHA256,
    }
    funding_plan["plan_payload_sha256"] = canonical_sha256(funding_plan)
    run_meta = {
        "schema_version": "ProductionPublicFundingFetchRunMetaV2_1",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "implementation_seal_sha256": implementation_seal_sha256,
        "plan_payload_sha256": funding_plan["plan_payload_sha256"],
        "source_hosts": [FAPI_HOST],
        "old_v2_funding_reuse": "FORBIDDEN",
    }
    store.initialize(run_meta, funding_plan)
    policy = contract["request_policy"]
    results: list[FundingResultV2_1] = []
    lock = asyncio.Lock()
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(float(policy["timeout_seconds"])),
        limits=httpx.Limits(
            max_connections=int(policy["max_concurrency"]),
            max_keepalive_connections=int(policy["max_concurrency"]),
        ),
        headers={"User-Agent": "trading-research-ProductionPublicCoverageRepairV2_1"},
        follow_redirects=False,
        verify=ssl.create_default_context(),
    ) as session:
        client = _http_client(session, store, policy)

        async def run_one(symbol: str) -> None:
            result = await fetch_funding_symbol_v2_1(
                client,
                symbol,
                contract,
                window_start_ms=parse_utc_ms(
                    contract["window"]["start_inclusive"]
                ),
                window_end_exclusive_ms=parse_utc_ms(
                    contract["window"]["end_exclusive"]
                ),
            )
            async with lock:
                results.append(result)

        async with asyncio.TaskGroup() as group:
            for symbol in plan["funding_symbols"]:
                group.create_task(run_one(str(symbol)))
    if len(results) != EXPECTED_FUNDING_SYMBOLS:
        raise UnresolvedSeriesFailure("incomplete V2.1 funding result set")
    empty = {row.symbol for row in results if row.observed_empty_rule_a}
    if empty != OBSERVED_EMPTY_SYMBOLS:
        raise UnresolvedSeriesFailure(
            f"observed-empty symbol set drift: {sorted(empty)}"
        )
    report = {
        "schema_version": "ProductionPublicFundingFetchReportV2_1",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "implementation_seal_sha256": implementation_seal_sha256,
        "plan_payload_sha256": funding_plan["plan_payload_sha256"],
        "carry_manifest_sha256": sha256_file(carry_path),
        "funding_symbols": len(results),
        "observed_empty_symbols": sorted(empty),
        "unresolved_series_failures": 0,
        "old_v2_funding_reuse": "FORBIDDEN",
        "results": [
            {key: value for key, value in asdict(row).items()}
            for row in sorted(results, key=lambda item: item.symbol)
        ],
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    _atomic_json(root / FUNDING_FETCH_REPORT_REL, report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--implementation-seal-sha256", required=True)
    parser.add_argument(
        "command",
        choices=("complete-klines", "build-carry-manifest", "fetch-funding"),
    )
    args = parser.parse_args()
    if args.command == "complete-klines":
        result = asyncio.run(
            complete_aergo_klines(
                args.root,
                implementation_seal_sha256=args.implementation_seal_sha256,
            )
        )
        print(json.dumps({"completed_units": len(result)}, sort_keys=True))
        return
    if args.command == "build-carry-manifest":
        path, digest = build_kline_carry_manifest(
            args.root,
            implementation_seal_sha256=args.implementation_seal_sha256,
        )
        print(json.dumps({"path": str(path), "sha256": digest}, sort_keys=True))
        return
    report = asyncio.run(
        fetch_all_funding(
            args.root,
            implementation_seal_sha256=args.implementation_seal_sha256,
        )
    )
    print(
        json.dumps(
            {
                "funding_symbols": report["funding_symbols"],
                "observed_empty_symbols": report["observed_empty_symbols"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
