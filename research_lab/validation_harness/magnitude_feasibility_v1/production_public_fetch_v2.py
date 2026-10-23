from __future__ import annotations

import argparse
import asyncio
import csv
import gzip
import io
import json
import math
import os
import re
import ssl
import time
import zipfile
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable, Mapping, Sequence
from urllib.parse import urlsplit

import httpx
import pandas as pd

from .production_public_common_v2 import (
    FETCH_ROOT_REL,
    FAPI_HOST,
    RUN1_ATTEMPT_REL,
    STAMP,
    TIMEFRAME_MS,
    VISION_HOST,
    ResponseContractViolation,
    ResumeValidationError,
    SourceAuthorityViolation,
    UnresolvedSeriesFailure,
    canonical_json_bytes,
    canonical_sha256,
    load_frozen_contract,
    parse_utc_ms,
    sha256_bytes,
    sha256_file,
    utc_now,
    verify_implementation_seal,
)


CSV_COLUMNS = (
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
    "ignore",
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VISION_CHECKSUM_RE = re.compile(r"^([0-9a-fA-F]{64})(?:\s+\*?(.+))?$")


@dataclass(frozen=True, order=True)
class DayUnit:
    symbol: str
    timeframe: str
    utc_day: str

    @property
    def day_start_ms(self) -> int:
        return int(
            datetime.strptime(self.utc_day, "%Y-%m-%d")
            .replace(tzinfo=timezone.utc)
            .timestamp()
            * 1000
        )

    @property
    def day_end_exclusive_ms(self) -> int:
        return self.day_start_ms + 24 * 60 * 60 * 1000

    def payload(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class HttpArtifact:
    request_id: str
    source_host: str
    source_path: str
    request_params: dict[str, str]
    status: int
    body: bytes
    response_sha256: str
    raw_path: Path
    resumed: bool


@dataclass(frozen=True)
class DayResult:
    symbol: str
    timeframe: str
    utc_day: str
    source: str
    rows: int
    rest_status: int
    vision_status: int | None
    resumed: bool


@dataclass(frozen=True)
class FundingResult:
    symbol: str
    page_requests: int
    rows: int
    duplicate_rows: int
    resumed_requests: int
    terminal: str


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if temp.exists():
        raise ResumeValidationError(f"stale atomic temp file: {temp}")
    try:
        with temp.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _assert_url_authority(url: str, expected_host: str) -> None:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != expected_host
        or parsed.port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise SourceAuthorityViolation(f"unexpected source authority: {url}")


def _request_identity(
    source_host: str, source_path: str, params: Mapping[str, str]
) -> dict[str, Any]:
    return {
        "source_host": source_host,
        "source_path": source_path,
        "request_params": dict(sorted(params.items())),
    }


def _day_identity(unit: DayUnit) -> str:
    return canonical_sha256(unit.payload())


def derive_day_units(
    gap_attempts: pd.DataFrame,
    magnitude_contract: Mapping[str, Any],
) -> list[DayUnit]:
    units: set[DayUnit] = set()
    for cohort, group in gap_attempts.groupby("cohort", sort=True):
        config = magnitude_contract["cohorts"][str(cohort)]
        timeframe = str(config["path_bar"])
        bar_ms = int(config["horizon_ms"]) // int(config["holding_bars"])
        for row in group[["symbol", "decision_time"]].itertuples(index=False):
            entry_time = int(row.decision_time) + 1
            for offset in range(int(config["holding_bars"])):
                open_time = entry_time + offset * bar_ms
                day = datetime.fromtimestamp(
                    open_time / 1000, tz=timezone.utc
                ).strftime("%Y-%m-%d")
                units.add(DayUnit(str(row.symbol), timeframe, day))
                # Funding valuation uses the last closed 1h mark proxy as-of
                # each held event, including for the 15m outcome cohort.
                units.add(DayUnit(str(row.symbol), "1h", day))
    return sorted(units)


def build_fetch_plan(root: Path, contract: Mapping[str, Any]) -> dict[str, Any]:
    root = root.resolve()
    attempts_path = root / RUN1_ATTEMPT_REL
    frozen = contract["frozen_inputs"]
    if sha256_file(attempts_path) != frozen["run1_attempt_ledger_sha256"]:
        raise ResponseContractViolation("run1 attempt ledger drift")
    attempts = pd.read_parquet(attempts_path)
    if len(attempts) != int(frozen["attempt_rows"]):
        raise ResponseContractViolation("run1 attempt row-count drift")
    identity = attempts[["cohort", "symbol", "decision_time"]].copy()
    if identity.duplicated().any():
        raise ResponseContractViolation("run1 attempt identity is not unique")

    magnitude = json.loads(
        (
            root
            / "docs/arch/magnitude_feasibility_v1/"
            "MagnitudeFeasibilityContractV1.yaml"
        ).read_text(encoding="utf-8")
    )
    gap_attempts = attempts[
        attempts["exclusion_reason"]
        .astype("string")
        .fillna("")
        .eq("path_gap_or_invalid")
    ].copy()
    ordered_units = derive_day_units(gap_attempts, magnitude)
    symbols = sorted(str(value) for value in attempts["symbol"].unique())
    plan = {
        "schema_version": "ProductionPublicCoverageFetchPlanV2",
        "stamp": STAMP,
        "contract_sha256": sha256_file(
            root
            / "docs/arch/magnitude_feasibility_v1/"
            "ProductionPublicCoverageRepairContractV2.yaml"
        ),
        "run1_attempt_ledger_sha256": frozen["run1_attempt_ledger_sha256"],
        "attempt_rows": len(attempts),
        "path_gap_attempt_rows": len(gap_attempts),
        "selection_unit_rule": [
            "symbol",
            "timeframe",
            "UTC_day",
        ],
        "selection_units": [unit.payload() for unit in ordered_units],
        "selection_unit_count": len(ordered_units),
        "funding_symbols": symbols,
        "funding_symbol_count": len(symbols),
    }
    plan["plan_payload_sha256"] = canonical_sha256(plan)
    return plan


class AsyncRateLimiter:
    def __init__(
        self,
        rate: int,
        *,
        period_seconds: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if rate <= 0:
            raise ValueError("rate must be positive")
        self.rate = rate
        self.period = period_seconds
        self.clock = clock
        self.sleep = sleep
        self.starts: deque[float] = deque()
        self.lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self.lock:
            while True:
                now = self.clock()
                while self.starts and now - self.starts[0] >= self.period:
                    self.starts.popleft()
                if len(self.starts) < self.rate:
                    self.starts.append(now)
                    return
                await self.sleep(self.period - (now - self.starts[0]))


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.raw_root = self.root / "raw"
        self.marker_root = self.root / "markers"
        self.ledger_path = self.root / "request_ledger.jsonl"
        self.run_meta_path = self.root / "run_meta.json"
        self.plan_path = self.root / "fetch_plan.json"
        self._ledger_lock = asyncio.Lock()

    def initialize(self, run_meta: Mapping[str, Any], plan: Mapping[str, Any]) -> None:
        for path, payload, label in (
            (self.run_meta_path, dict(run_meta), "run_meta"),
            (self.plan_path, dict(plan), "fetch_plan"),
        ):
            encoded = canonical_json_bytes(payload) + b"\n"
            if path.exists():
                if path.read_bytes() != encoded:
                    raise ResumeValidationError(f"{label} mismatch")
            else:
                _atomic_write(path, encoded)

    def _paths(self, request_id: str, kind: str) -> tuple[Path, Path]:
        suffix = ".zip" if kind == "vision_archive" else ".bin.gz"
        raw = self.raw_root / kind / f"{request_id}{suffix}"
        marker = self.marker_root / "http" / f"{request_id}.complete.json"
        return raw, marker

    def load_http(
        self,
        *,
        identity: Mapping[str, Any],
        kind: str,
    ) -> HttpArtifact | None:
        request_id = canonical_sha256(identity)
        raw_path, marker_path = self._paths(request_id, kind)
        if not marker_path.exists():
            return None
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        if marker.get("request_id") != request_id:
            raise ResumeValidationError("HTTP marker request_id mismatch")
        if marker.get("request") != dict(identity):
            raise ResumeValidationError("HTTP marker request mismatch")
        raw_rel = Path(str(marker.get("raw_path", "")))
        if raw_rel.is_absolute() or ".." in raw_rel.parts:
            raise ResumeValidationError("HTTP marker raw path escapes fetch root")
        if raw_rel != raw_path.relative_to(self.root):
            raise ResumeValidationError("HTTP marker raw path mismatch")
        if not raw_path.is_file():
            raise ResumeValidationError("HTTP marker raw artifact missing")
        stored = raw_path.read_bytes()
        if kind == "vision_archive":
            body = stored
        else:
            try:
                body = gzip.decompress(stored)
            except (OSError, EOFError, gzip.BadGzipFile) as exc:
                raise ResumeValidationError("HTTP raw artifact is corrupt") from exc
        response_sha = sha256_bytes(body)
        if response_sha != marker.get("response_sha256"):
            raise ResumeValidationError("HTTP raw artifact hash mismatch")
        return HttpArtifact(
            request_id=request_id,
            source_host=str(identity["source_host"]),
            source_path=str(identity["source_path"]),
            request_params=dict(identity["request_params"]),
            status=int(marker["http_status"]),
            body=body,
            response_sha256=response_sha,
            raw_path=raw_path,
            resumed=True,
        )

    def commit_http(
        self,
        *,
        identity: Mapping[str, Any],
        kind: str,
        status: int,
        body: bytes,
        final_url_host: str,
    ) -> HttpArtifact:
        request_id = canonical_sha256(identity)
        raw_path, marker_path = self._paths(request_id, kind)
        stored = body if kind == "vision_archive" else gzip.compress(
            body, compresslevel=9, mtime=0
        )
        if raw_path.exists():
            current = raw_path.read_bytes()
            if current != stored:
                raise ResumeValidationError("HTTP raw artifact conflicts")
        else:
            _atomic_write(raw_path, stored)
        response_sha = sha256_bytes(body)
        marker = {
            "schema_version": "ProductionPublicHttpMarkerV2",
            "stamp": STAMP,
            "kind": kind,
            "request_id": request_id,
            "request": dict(identity),
            "http_status": status,
            "final_url_host": final_url_host,
            "response_sha256": response_sha,
            "raw_path": raw_path.relative_to(self.root).as_posix(),
            "fetched_at_utc": utc_now(),
        }
        encoded = canonical_json_bytes(marker) + b"\n"
        if marker_path.exists():
            if marker_path.read_bytes() != encoded:
                raise ResumeValidationError("HTTP marker conflicts")
        else:
            _atomic_write(marker_path, encoded)
        return HttpArtifact(
            request_id=request_id,
            source_host=str(identity["source_host"]),
            source_path=str(identity["source_path"]),
            request_params=dict(identity["request_params"]),
            status=status,
            body=body,
            response_sha256=response_sha,
            raw_path=raw_path,
            resumed=False,
        )

    def store_failed_http(
        self,
        *,
        identity: Mapping[str, Any],
        kind: str,
        attempt: int,
        status: int | None,
        body: bytes,
    ) -> Path:
        request_id = canonical_sha256(identity)
        response_sha = sha256_bytes(body)
        status_label = "transport" if status is None else str(status)
        path = (
            self.root
            / "failed_attempts"
            / kind
            / (
                f"{request_id}.attempt-{attempt:02d}."
                f"http-{status_label}.{response_sha}.bin.gz"
            )
        )
        payload = gzip.compress(body, compresslevel=9, mtime=0)
        if path.exists():
            if path.read_bytes() != payload:
                raise ResumeValidationError("failed HTTP artifact conflicts")
        else:
            _atomic_write(path, payload)
        return path

    async def append_ledger(self, record: Mapping[str, Any]) -> None:
        payload = canonical_json_bytes(dict(record)) + b"\n"
        async with self._ledger_lock:
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            with self.ledger_path.open("ab") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())

    async def append_validated(
        self,
        artifact: HttpArtifact,
        *,
        row_count: int,
        outcome: str,
    ) -> None:
        await self.append_ledger(
            {
                "request_id": artifact.request_id,
                "source_host": artifact.source_host,
                "source_path": artifact.source_path,
                "request_params": artifact.request_params,
                "final_url_host": artifact.source_host,
                "fetched_at_utc": utc_now(),
                "attempt": 0 if artifact.resumed else 1,
                "http_status": artifact.status,
                "response_sha256": artifact.response_sha256,
                "raw_path": artifact.raw_path.relative_to(
                    self.root
                ).as_posix(),
                "row_count": row_count,
                "outcome": outcome,
            }
        )

    def day_marker_path(self, unit: DayUnit) -> Path:
        return self.marker_root / "days" / f"{_day_identity(unit)}.complete.json"

    def load_day(self, unit: DayUnit) -> DayResult | None:
        path = self.day_marker_path(unit)
        if not path.exists():
            return None
        marker = json.loads(path.read_text(encoding="utf-8"))
        if marker.get("unit") != unit.payload():
            raise ResumeValidationError("day marker identity mismatch")
        source = str(marker.get("source"))
        required_fields = {
            "rest": ("rest_request_id",),
            "vision": (
                "rest_request_id",
                "vision_request_id",
                "checksum_request_id",
            ),
            "path_gap": ("rest_request_id", "vision_request_id"),
        }
        if source not in required_fields:
            raise ResumeValidationError("day marker source is invalid")
        artifacts: dict[str, HttpArtifact] = {}
        for field in required_fields[source]:
            request_id = str(marker.get(field, ""))
            marker_path = (
                self.marker_root / "http" / f"{request_id}.complete.json"
            )
            if not marker_path.is_file():
                raise ResumeValidationError(
                    f"day marker HTTP evidence missing: {field}"
                )
            http_marker = json.loads(marker_path.read_text(encoding="utf-8"))
            artifact = self.load_http(
                identity=http_marker["request"],
                kind=str(http_marker["kind"]),
            )
            if artifact is None or artifact.request_id != request_id:
                raise ResumeValidationError(
                    f"day marker HTTP evidence drift: {field}"
                )
            artifacts[field] = artifact
        if artifacts["rest_request_id"].status not in {200, 400}:
            raise ResumeValidationError("day REST evidence status drift")
        if source == "vision" and artifacts["vision_request_id"].status != 200:
            raise ResumeValidationError("day Vision evidence status drift")
        if source == "vision" and artifacts["checksum_request_id"].status != 200:
            raise ResumeValidationError("day checksum evidence status drift")
        if source == "path_gap" and artifacts["vision_request_id"].status != 404:
            raise ResumeValidationError("day path-gap evidence status drift")
        return DayResult(
            symbol=unit.symbol,
            timeframe=unit.timeframe,
            utc_day=unit.utc_day,
            source=source,
            rows=int(marker["rows"]),
            rest_status=int(marker["rest_status"]),
            vision_status=(
                int(marker["vision_status"])
                if marker.get("vision_status") is not None
                else None
            ),
            resumed=True,
        )

    def commit_day(
        self,
        unit: DayUnit,
        *,
        source: str,
        rows: int,
        rest: HttpArtifact,
        vision: HttpArtifact | None,
        checksum: HttpArtifact | None,
        published_checksum: str | None,
    ) -> DayResult:
        marker = {
            "schema_version": "ProductionPublicDayMarkerV2",
            "stamp": STAMP,
            "unit": unit.payload(),
            "source": source,
            "rows": rows,
            "rest_status": rest.status,
            "rest_request_id": rest.request_id,
            "vision_status": vision.status if vision else None,
            "vision_request_id": vision.request_id if vision else None,
            "checksum_request_id": checksum.request_id if checksum else None,
            "published_checksum": published_checksum,
        }
        path = self.day_marker_path(unit)
        encoded = canonical_json_bytes(marker) + b"\n"
        if path.exists():
            if path.read_bytes() != encoded:
                raise ResumeValidationError("day marker conflicts")
        else:
            _atomic_write(path, encoded)
        return DayResult(
            symbol=unit.symbol,
            timeframe=unit.timeframe,
            utc_day=unit.utc_day,
            source=source,
            rows=rows,
            rest_status=rest.status,
            vision_status=vision.status if vision else None,
            resumed=False,
        )


class PublicHttpClient:
    def __init__(
        self,
        *,
        session: httpx.AsyncClient,
        store: ArtifactStore,
        limiter: AsyncRateLimiter,
        max_concurrency: int,
        timeout_seconds: int,
        max_attempts: int,
        retry_backoff_seconds: Sequence[float],
        retry_http_status: Iterable[int],
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.session = session
        self.store = store
        self.limiter = limiter
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.retry_backoff_seconds = tuple(retry_backoff_seconds)
        self.retry_http_status = frozenset(int(x) for x in retry_http_status)
        self.sleep = sleep
        if len(self.retry_backoff_seconds) < self.max_attempts:
            raise ValueError("retry backoff schedule is shorter than max_attempts")

    async def get(
        self,
        *,
        source_host: str,
        source_path: str,
        params: Mapping[str, str],
        kind: str,
        accepted_statuses: Iterable[int],
    ) -> HttpArtifact:
        if source_host not in {FAPI_HOST, VISION_HOST}:
            raise SourceAuthorityViolation(
                f"source host is not allowed: {source_host}"
            )
        if source_host == FAPI_HOST and source_path not in {
            "/fapi/v1/klines",
            "/fapi/v1/fundingRate",
        }:
            raise SourceAuthorityViolation(
                f"fapi path is not allowed: {source_path}"
            )
        if source_host == VISION_HOST and not source_path.startswith(
            "/data/futures/um/daily/klines/"
        ):
            raise SourceAuthorityViolation(
                f"Vision path is not allowed: {source_path}"
            )
        identity = _request_identity(source_host, source_path, params)
        cached = self.store.load_http(identity=identity, kind=kind)
        accepted = frozenset(int(x) for x in accepted_statuses)
        if cached is not None:
            if cached.status not in accepted:
                raise ResumeValidationError("cached HTTP status is no longer accepted")
            await self._ledger(cached, attempt=0, outcome="resumed_verified")
            return cached
        url = f"https://{source_host}{source_path}"
        _assert_url_authority(url, source_host)
        last_error: BaseException | None = None
        for attempt in range(1, self.max_attempts + 1):
            await self.limiter.acquire()
            status: int | None = None
            body: bytes | None = None
            final_host: str | None = None
            try:
                async with self.semaphore:
                    response = await self.session.get(
                        url,
                        params=dict(params),
                        timeout=self.timeout_seconds,
                        follow_redirects=False,
                    )
                    status = int(response.status_code)
                    final_url = str(response.url)
                    final_parts = urlsplit(final_url)
                    final_host = final_parts.hostname
                    _assert_url_authority(final_url, source_host)
                    if final_parts.path != source_path:
                        raise SourceAuthorityViolation(
                            "final response path differs from request path"
                        )
                    if response.history:
                        raise SourceAuthorityViolation("redirect history is forbidden")
                    body = response.content
                if 300 <= status < 400:
                    raise SourceAuthorityViolation(
                        f"redirect response is forbidden: HTTP {status}"
                    )
                if status in accepted:
                    artifact = self.store.commit_http(
                        identity=identity,
                        kind=kind,
                        status=status,
                        body=body,
                        final_url_host=str(final_host),
                    )
                    await self._ledger(
                        artifact, attempt=attempt, outcome="committed"
                    )
                    return artifact
                await self.store.append_ledger(
                    {
                        **identity,
                        "request_id": canonical_sha256(identity),
                        "final_url_host": final_host,
                        "fetched_at_utc": utc_now(),
                        "attempt": attempt,
                        "http_status": status,
                        "response_sha256": sha256_bytes(body),
                        "raw_path": self.store.store_failed_http(
                            identity=identity,
                            kind=kind,
                            attempt=attempt,
                            status=status,
                            body=body,
                        )
                        .relative_to(self.store.root)
                        .as_posix(),
                        "row_count": None,
                        "outcome": (
                            "transient_http_failure"
                            if status in self.retry_http_status
                            else "unresolved_http_failure"
                        ),
                    }
                )
                if status not in self.retry_http_status:
                    raise UnresolvedSeriesFailure(
                        f"HTTP {status} for {source_host}{source_path}"
                    )
                last_error = UnresolvedSeriesFailure(f"HTTP {status}")
            except (SourceAuthorityViolation, ResponseContractViolation) as exc:
                failure_path = (
                    self.store.store_failed_http(
                        identity=identity,
                        kind=kind,
                        attempt=attempt,
                        status=status,
                        body=body,
                    )
                    if body is not None
                    else None
                )
                await self.store.append_ledger(
                    {
                        **identity,
                        "request_id": canonical_sha256(identity),
                        "final_url_host": final_host,
                        "fetched_at_utc": utc_now(),
                        "attempt": attempt,
                        "http_status": status,
                        "response_sha256": (
                            sha256_bytes(body) if body is not None else None
                        ),
                        "raw_path": (
                            failure_path.relative_to(
                                self.store.root
                            ).as_posix()
                            if failure_path is not None
                            else None
                        ),
                        "row_count": None,
                        "outcome": (
                            "fatal_source_authority_violation"
                            if isinstance(exc, SourceAuthorityViolation)
                            else "fatal_response_contract_violation"
                        ),
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
                raise
            except (httpx.HTTPError, asyncio.TimeoutError) as exc:
                last_error = exc
                await self.store.append_ledger(
                    {
                        **identity,
                        "request_id": canonical_sha256(identity),
                        "final_url_host": final_host,
                        "fetched_at_utc": utc_now(),
                        "attempt": attempt,
                        "http_status": status,
                        "response_sha256": (
                            sha256_bytes(body) if body is not None else None
                        ),
                        "raw_path": None,
                        "row_count": None,
                        "outcome": "transient_transport_failure",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
            if attempt < self.max_attempts:
                await self.sleep(self.retry_backoff_seconds[attempt - 1])
        raise UnresolvedSeriesFailure(
            f"request exhausted retries: {source_host}{source_path}: {last_error}"
        )

    async def _ledger(
        self, artifact: HttpArtifact, *, attempt: int, outcome: str
    ) -> None:
        await self.store.append_ledger(
            {
                "request_id": artifact.request_id,
                "source_host": artifact.source_host,
                "source_path": artifact.source_path,
                "request_params": artifact.request_params,
                "final_url_host": artifact.source_host,
                "fetched_at_utc": utc_now(),
                "attempt": attempt,
                "http_status": artifact.status,
                "response_sha256": artifact.response_sha256,
                "raw_path": artifact.raw_path.relative_to(
                    self.store.root
                ).as_posix(),
                "row_count": None,
                "outcome": outcome,
            }
        )


def _finite(value: Any) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ResponseContractViolation("non-numeric market-data value") from exc
    if not math.isfinite(parsed):
        raise ResponseContractViolation("non-finite market-data value")
    return parsed


def _validate_kline_rows(
    payload: Any,
    *,
    day_start_ms: int,
    day_end_exclusive_ms: int,
    window_end_exclusive_ms: int,
    maximum_rows: int,
) -> list[list[Any]]:
    if not isinstance(payload, list):
        raise ResponseContractViolation("kline response must be an array")
    if len(payload) > maximum_rows:
        raise ResponseContractViolation("kline day exceeds maximum_rows")
    seen: dict[int, bytes] = {}
    rows: list[list[Any]] = []
    last_key: int | None = None
    for raw in payload:
        if not isinstance(raw, list) or len(raw) < 11:
            raise ResponseContractViolation("short kline row")
        try:
            open_time = int(raw[0])
            close_time = int(raw[6])
            trade_count = int(raw[8])
        except (TypeError, ValueError) as exc:
            raise ResponseContractViolation("invalid kline scalar") from exc
        if not day_start_ms <= open_time < day_end_exclusive_ms:
            raise ResponseContractViolation("kline outside requested UTC day")
        if close_time >= window_end_exclusive_ms or close_time <= open_time:
            raise ResponseContractViolation("kline close_time is invalid")
        open_, high, low, close = (_finite(raw[i]) for i in (1, 2, 3, 4))
        if min(open_, high, low, close) <= 0:
            raise ResponseContractViolation("non-positive OHLC")
        if high < max(open_, close, low) or low > min(open_, close, high):
            raise ResponseContractViolation("invalid OHLC envelope")
        for index in (5, 7, 9, 10):
            if _finite(raw[index]) < 0:
                raise ResponseContractViolation("negative volume")
        if trade_count < 0:
            raise ResponseContractViolation("negative trade_count")
        encoded = canonical_json_bytes(raw)
        if open_time in seen:
            if seen[open_time] != encoded:
                raise ResponseContractViolation("conflicting kline duplicate")
            continue
        if last_key is not None and open_time <= last_key:
            raise ResponseContractViolation("kline rows are out of order")
        seen[open_time] = encoded
        rows.append(raw)
        last_key = open_time
    return rows


def validate_rest_kline(
    artifact: HttpArtifact,
    unit: DayUnit,
    *,
    window_end_exclusive_ms: int,
    maximum_rows: int,
) -> tuple[list[list[Any]], bool]:
    if artifact.status == 400:
        try:
            payload = json.loads(artifact.body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ResponseContractViolation("REST 400 body is not JSON") from exc
        code = payload.get("code") if isinstance(payload, dict) else None
        if code not in {-1121, -1122}:
            raise UnresolvedSeriesFailure(
                f"REST 400 is not Vision-eligible: code={code}"
            )
        return [], True
    if artifact.status != 200:
        raise UnresolvedSeriesFailure(
            f"unexpected REST kline status: {artifact.status}"
        )
    try:
        payload = json.loads(artifact.body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResponseContractViolation("REST kline body is not JSON") from exc
    rows = _validate_kline_rows(
        payload,
        day_start_ms=unit.day_start_ms,
        day_end_exclusive_ms=unit.day_end_exclusive_ms,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=maximum_rows,
    )
    return rows, not rows


def _vision_paths(unit: DayUnit) -> tuple[str, str]:
    filename = (
        f"{unit.symbol}-{unit.timeframe}-{unit.utc_day}.zip"
    )
    archive = (
        f"/data/futures/um/daily/klines/{unit.symbol}/"
        f"{unit.timeframe}/{filename}"
    )
    return archive, f"{archive}.CHECKSUM"


def parse_vision_archive(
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
        raise ResponseContractViolation("Vision zip must contain exactly one member")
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
        raise ResponseContractViolation("Vision CSV is not UTF-8") from exc
    csv_rows = list(csv.reader(io.StringIO(text)))
    if csv_rows and tuple(csv_rows[0]) == CSV_COLUMNS:
        csv_rows = csv_rows[1:]
    normalized: list[list[Any]] = []
    for row in csv_rows:
        if len(row) != len(CSV_COLUMNS):
            raise ResponseContractViolation("Vision CSV row has wrong column count")
        normalized.append(row)
    return _validate_kline_rows(
        normalized,
        day_start_ms=unit.day_start_ms,
        day_end_exclusive_ms=unit.day_end_exclusive_ms,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=maximum_rows,
    )


def parse_published_checksum(body: bytes, expected_filename: str) -> str:
    try:
        text = body.decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise ResponseContractViolation("Vision checksum is not ASCII") from exc
    match = VISION_CHECKSUM_RE.fullmatch(text)
    if not match:
        raise ResponseContractViolation("Vision checksum format is invalid")
    filename = match.group(2)
    if filename is not None and Path(filename).name != expected_filename:
        raise ResponseContractViolation("Vision checksum filename mismatch")
    return match.group(1).lower()


def validate_funding_page(
    artifact: HttpArtifact,
    *,
    start_ms: int,
    end_exclusive_ms: int,
) -> tuple[list[dict[str, Any]], int]:
    if artifact.status != 200:
        raise UnresolvedSeriesFailure(
            f"funding request returned HTTP {artifact.status}"
        )
    try:
        payload = json.loads(artifact.body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResponseContractViolation("funding body is not JSON") from exc
    if not isinstance(payload, list):
        raise ResponseContractViolation("funding response must be an array")
    seen: dict[int, bytes] = {}
    rows: list[dict[str, Any]] = []
    duplicates = 0
    last_key: int | None = None
    for raw in payload:
        if not isinstance(raw, dict):
            raise ResponseContractViolation("funding row must be an object")
        if "fundingTime" not in raw or "fundingRate" not in raw:
            raise ResponseContractViolation("funding row missing fields")
        try:
            timestamp = int(raw["fundingTime"])
        except (TypeError, ValueError) as exc:
            raise ResponseContractViolation("funding timestamp is invalid") from exc
        _finite(raw["fundingRate"])
        if not start_ms <= timestamp < end_exclusive_ms:
            raise ResponseContractViolation("funding event outside requested bounds")
        encoded = canonical_json_bytes(raw)
        if timestamp in seen:
            if seen[timestamp] != encoded:
                raise ResponseContractViolation("conflicting funding duplicate")
            duplicates += 1
            continue
        if last_key is not None and timestamp <= last_key:
            raise ResponseContractViolation("funding rows are out of order")
        seen[timestamp] = encoded
        rows.append(raw)
        last_key = timestamp
    return rows, duplicates


async def fetch_day(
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
    rest_path = "/fapi/v1/klines"
    params = {
        "symbol": unit.symbol,
        "interval": unit.timeframe,
        "startTime": str(unit.day_start_ms),
        "endTime": str(unit.day_end_exclusive_ms - 1),
        "limit": "1000",
    }
    rest = await client.get(
        source_host=FAPI_HOST,
        source_path=rest_path,
        params=params,
        kind="rest_kline",
        accepted_statuses=(200, 400),
    )
    rows, vision_eligible = validate_rest_kline(
        rest,
        unit,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=int(contract["rest_kline_day_validation"]["maximum_rows"]),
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
    rows = parse_vision_archive(
        vision.body,
        unit,
        window_end_exclusive_ms=window_end_exclusive_ms,
        maximum_rows=int(contract["rest_kline_day_validation"]["maximum_rows"]),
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


async def fetch_funding_symbol(
    client: PublicHttpClient,
    symbol: str,
    contract: Mapping[str, Any],
    *,
    window_start_ms: int,
    window_end_exclusive_ms: int,
) -> FundingResult:
    rule = contract["rest_funding_pagination"]
    cursor = window_start_ms
    page_requests = 0
    total_rows = 0
    total_duplicates = 0
    resumed = 0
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
        rows, duplicates = validate_funding_page(
            artifact,
            start_ms=cursor,
            end_exclusive_ms=window_end_exclusive_ms,
        )
        await client.store.append_validated(
            artifact,
            row_count=len(rows),
            outcome="validated_funding_page",
        )
        page_requests += 1
        total_rows += len(rows)
        total_duplicates += duplicates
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
        probe_params = {
            "symbol": symbol,
            "startTime": str(next_cursor),
            "endTime": str(window_end_exclusive_ms - 1),
            "limit": "1",
        }
        probe = await client.get(
            source_host=FAPI_HOST,
            source_path="/fapi/v1/fundingRate",
            params=probe_params,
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
            outcome="validated_funding_probe",
        )
        page_requests += 1
        total_rows += len(probe_rows)
        total_duplicates += probe_duplicates
        resumed += int(probe.resumed)
        if not probe_rows:
            terminal = "short_page_empty_probe"
            break
        cursor = next_cursor
    if total_rows == 0:
        raise UnresolvedSeriesFailure(f"funding series is empty: {symbol}")
    return FundingResult(
        symbol=symbol,
        page_requests=page_requests,
        rows=total_rows,
        duplicate_rows=total_duplicates,
        resumed_requests=resumed,
        terminal=terminal,
    )


async def fetch_all(
    root: Path, *, implementation_seal_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    contract = load_frozen_contract(root)
    verify_implementation_seal(root, implementation_seal_sha256)
    plan = build_fetch_plan(root, contract)
    fetch_root = root / FETCH_ROOT_REL
    store = ArtifactStore(fetch_root)
    run_meta = {
        "schema_version": "ProductionPublicCoverageFetchRunMetaV2",
        "stamp": STAMP,
        "contract_sha256": sha256_file(
            root
            / "docs/arch/magnitude_feasibility_v1/"
            "ProductionPublicCoverageRepairContractV2.yaml"
        ),
        "implementation_seal_sha256": implementation_seal_sha256,
        "plan_payload_sha256": plan["plan_payload_sha256"],
        "window": contract["window"],
        "source_hosts": [FAPI_HOST, VISION_HOST],
    }
    store.initialize(run_meta, plan)
    start_ms = parse_utc_ms(contract["window"]["start_inclusive"])
    end_ms = parse_utc_ms(contract["window"]["end_exclusive"])
    policy = contract["request_policy"]
    timeout = httpx.Timeout(float(policy["timeout_seconds"]))
    limits = httpx.Limits(
        max_connections=int(policy["max_concurrency"]),
        max_keepalive_connections=int(policy["max_concurrency"]),
    )
    headers = {"User-Agent": str(policy["user_agent"])}
    day_results: list[DayResult] = []
    funding_results: list[FundingResult] = []
    result_lock = asyncio.Lock()
    async with httpx.AsyncClient(
        timeout=timeout,
        limits=limits,
        headers=headers,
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

        async def run_day(unit: DayUnit) -> None:
            result = await fetch_day(
                client,
                store,
                unit,
                contract,
                window_end_exclusive_ms=end_ms,
            )
            async with result_lock:
                day_results.append(result)

        async def run_funding(symbol: str) -> None:
            result = await fetch_funding_symbol(
                client,
                symbol,
                contract,
                window_start_ms=start_ms,
                window_end_exclusive_ms=end_ms,
            )
            async with result_lock:
                funding_results.append(result)

        async with asyncio.TaskGroup() as group:
            for payload in plan["selection_units"]:
                group.create_task(run_day(DayUnit(**payload)))
            for symbol in plan["funding_symbols"]:
                group.create_task(run_funding(str(symbol)))

    if len(day_results) != int(plan["selection_unit_count"]):
        raise UnresolvedSeriesFailure("incomplete kline day result set")
    if len(funding_results) != int(plan["funding_symbol_count"]):
        raise UnresolvedSeriesFailure("incomplete funding result set")
    report = {
        "schema_version": "ProductionPublicCoverageFetchReportV2",
        "stamp": STAMP,
        "contract_sha256": run_meta["contract_sha256"],
        "implementation_seal_sha256": implementation_seal_sha256,
        "plan_payload_sha256": plan["plan_payload_sha256"],
        "selection_units": len(day_results),
        "rest_days": sum(result.source == "rest" for result in day_results),
        "vision_days": sum(result.source == "vision" for result in day_results),
        "path_gap_days": sum(
            result.source == "path_gap" for result in day_results
        ),
        "funding_symbols": len(funding_results),
        "unresolved_series_failures": 0,
        "day_results": [
            {
                key: value
                for key, value in asdict(result).items()
                if key != "resumed"
            }
            for result in sorted(
                day_results,
                key=lambda item: (
                    item.symbol,
                    item.timeframe,
                    item.utc_day,
                ),
            )
        ],
        "funding_results": [
            {
                key: value
                for key, value in asdict(result).items()
                if key != "resumed_requests"
            }
            for result in sorted(funding_results, key=lambda item: item.symbol)
        ],
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    report_path = fetch_root / "fetch_report.json"
    encoded = json.dumps(report, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    if report_path.exists():
        if report_path.read_bytes() != encoded:
            raise ResumeValidationError("fetch report conflicts")
    else:
        _atomic_write(report_path, encoded)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--implementation-seal-sha256")
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    contract = load_frozen_contract(root)
    if args.plan_only:
        print(json.dumps(build_fetch_plan(root, contract), indent=2, sort_keys=True))
        return
    if not args.implementation_seal_sha256:
        parser.error("--implementation-seal-sha256 is required for network fetch")
    report = asyncio.run(
        fetch_all(
            root,
            implementation_seal_sha256=args.implementation_seal_sha256,
        )
    )
    print(
        json.dumps(
            {
                "selection_units": report["selection_units"],
                "funding_symbols": report["funding_symbols"],
                "unresolved_series_failures": 0,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
