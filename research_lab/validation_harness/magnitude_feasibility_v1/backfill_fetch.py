from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import json
import os
import re
import ssl
import time
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable, Mapping, Sequence
from urllib.parse import urlsplit

import aiohttp

from .integrity import verify_implementation_seal


CONTRACT_SHA256 = (
    "8e11b31f03261ddd9a486bb2c88bed90a2cd99d6fd0457a7b103ce944bb92c87"
)
CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRepairContractV1.yaml"
)
DEMO_BASE_URL = "https://demo-fapi.binance.com"
DEMO_HOST = "demo-fapi.binance.com"
TIMEFRAME_MS = {"15m": 15 * 60 * 1000, "1h": 60 * 60 * 1000}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class BackfillFetchError(RuntimeError):
    pass


class SourceAuthorityViolation(BackfillFetchError):
    pass


class ResponseContractViolation(BackfillFetchError):
    pass


class ResumeValidationError(BackfillFetchError):
    pass


class UnresolvedSeriesFailure(BackfillFetchError):
    pass


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class RequestSpec:
    endpoint: str
    symbol: str
    timeframe: str | None
    start_time: int
    end_time: int
    limit: int

    def __post_init__(self) -> None:
        if self.endpoint not in {"/fapi/v1/klines", "/fapi/v1/fundingRate"}:
            raise ValueError(f"unsupported endpoint: {self.endpoint}")
        if not self.symbol:
            raise ValueError("symbol is required")
        if self.endpoint.endswith("/klines") and self.timeframe not in TIMEFRAME_MS:
            raise ValueError(f"unsupported kline timeframe: {self.timeframe}")
        if self.endpoint.endswith("/fundingRate") and self.timeframe is not None:
            raise ValueError("funding request timeframe must be None")
        if self.start_time > self.end_time:
            raise ValueError("start_time must not exceed end_time")
        if self.limit <= 0:
            raise ValueError("limit must be positive")

    def identity_payload(self) -> dict[str, Any]:
        return {
            "endpoint": self.endpoint,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "startTime": self.start_time,
            "endTime": self.end_time,
            "limit": self.limit,
        }

    @property
    def request_id(self) -> str:
        return sha256_bytes(canonical_json_bytes(self.identity_payload()))

    def query_params(self) -> dict[str, str]:
        params = {
            "symbol": self.symbol,
            "startTime": str(self.start_time),
            "endTime": str(self.end_time),
            "limit": str(self.limit),
        }
        if self.timeframe is not None:
            params["interval"] = self.timeframe
        return params


@dataclass(frozen=True)
class ValidatedPage:
    rows: tuple[Any, ...]
    raw_row_count: int
    duplicate_count: int
    first_key: int | None
    last_key: int | None

    @property
    def empty(self) -> bool:
        return self.raw_row_count == 0


@dataclass(frozen=True)
class StoredPage:
    spec: RequestSpec
    validated: ValidatedPage
    response_sha256: str
    raw_path: Path
    resumed: bool


@dataclass(frozen=True)
class SeriesResult:
    endpoint: str
    symbol: str
    timeframe: str | None
    page_requests: int
    data_pages: int
    raw_rows: int
    unique_rows: int
    duplicate_rows: int
    resumed_pages: int
    terminal: str


def assert_demo_url(url: str) -> None:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != DEMO_HOST
        or parsed.port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise SourceAuthorityViolation(f"non-demo transport authority: {url}")


def _row_key(spec: RequestSpec, row: Any) -> tuple[int, int | None]:
    if spec.endpoint.endswith("/klines"):
        if not isinstance(row, list) or len(row) < 11:
            raise ResponseContractViolation("kline row must be an array of length >= 11")
        try:
            return int(row[0]), int(row[6])
        except (TypeError, ValueError) as exc:
            raise ResponseContractViolation("invalid kline event times") from exc
    if not isinstance(row, dict):
        raise ResponseContractViolation("funding row must be an object")
    if "fundingTime" not in row or "fundingRate" not in row:
        raise ResponseContractViolation("funding row missing required fields")
    try:
        return int(row["fundingTime"]), None
    except (TypeError, ValueError) as exc:
        raise ResponseContractViolation("invalid funding event time") from exc


def validate_page(
    raw_body: bytes,
    spec: RequestSpec,
    *,
    window_end_exclusive_ms: int,
) -> ValidatedPage:
    try:
        payload = json.loads(raw_body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResponseContractViolation("response is not valid JSON") from exc
    if not isinstance(payload, list):
        raise ResponseContractViolation("response must be a JSON array")

    seen: dict[int, bytes] = {}
    rows: list[Any] = []
    keys: list[int] = []
    duplicate_count = 0
    for row in payload:
        key, close_time = _row_key(spec, row)
        if key < spec.start_time or key > spec.end_time:
            raise ResponseContractViolation(
                f"event key outside requested bounds: {key}"
            )
        if close_time is not None and close_time >= window_end_exclusive_ms:
            raise ResponseContractViolation(
                f"kline is not closed before window end: {close_time}"
            )
        encoded = canonical_json_bytes(row)
        previous = seen.get(key)
        if previous is not None:
            if previous != encoded:
                raise ResponseContractViolation(
                    f"conflicting duplicate event key: {key}"
                )
            duplicate_count += 1
            continue
        seen[key] = encoded
        if keys and key <= keys[-1]:
            raise ResponseContractViolation("response event keys are out of order")
        keys.append(key)
        rows.append(row)

    return ValidatedPage(
        rows=tuple(rows),
        raw_row_count=len(payload),
        duplicate_count=duplicate_count,
        first_key=keys[0] if keys else None,
        last_key=keys[-1] if keys else None,
    )


def next_page_start(spec: RequestSpec, page: ValidatedPage) -> int:
    if page.last_key is None:
        raise ResponseContractViolation("empty page has no next-page cursor")
    increment = (
        TIMEFRAME_MS[str(spec.timeframe)]
        if spec.endpoint.endswith("/klines")
        else 1
    )
    result = page.last_key + increment
    if result <= spec.start_time:
        raise ResponseContractViolation("page cursor did not advance")
    return result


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


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.raw_root = self.root / "raw"
        self.marker_root = self.root / "markers"
        self.failure_root = self.root / "failed_attempts"
        self.run_meta_path = self.root / "run_meta.json"
        self.ledger_path = self.root / "request_ledger.jsonl"
        self._ledger_lock = asyncio.Lock()

    def initialize_run_meta(self, run_meta: Mapping[str, Any]) -> None:
        expected = canonical_json_bytes(dict(run_meta))
        if self.run_meta_path.exists():
            try:
                current = canonical_json_bytes(
                    json.loads(self.run_meta_path.read_bytes())
                )
            except (OSError, json.JSONDecodeError) as exc:
                raise ResumeValidationError("run_meta is unreadable") from exc
            if current != expected:
                raise ResumeValidationError("cross-contract run_meta mismatch")
            return
        _atomic_write(self.run_meta_path, expected + b"\n")

    def _paths(self, spec: RequestSpec) -> tuple[Path, Path]:
        endpoint_name = "klines" if spec.endpoint.endswith("/klines") else "funding"
        raw = self.raw_root / endpoint_name / f"{spec.request_id}.json.gz"
        marker = self.marker_root / endpoint_name / f"{spec.request_id}.complete.json"
        return raw, marker

    def load_completed(
        self,
        spec: RequestSpec,
        *,
        window_end_exclusive_ms: int,
    ) -> StoredPage | None:
        raw_path, marker_path = self._paths(spec)
        if not marker_path.exists():
            return None
        try:
            marker = json.loads(marker_path.read_bytes())
        except (OSError, json.JSONDecodeError) as exc:
            raise ResumeValidationError("completion marker is unreadable") from exc
        if marker.get("request_id") != spec.request_id:
            raise ResumeValidationError("completion marker request_id mismatch")
        if marker.get("request") != spec.identity_payload():
            raise ResumeValidationError("completion marker request mismatch")
        marker_raw = Path(str(marker.get("raw_path", "")))
        if marker_raw.is_absolute() or ".." in marker_raw.parts:
            raise ResumeValidationError("completion marker raw_path escapes overlay")
        expected_raw = raw_path.relative_to(self.root)
        if marker_raw != expected_raw:
            raise ResumeValidationError("completion marker raw_path mismatch")
        if not raw_path.is_file():
            raise ResumeValidationError("completed raw response is missing")
        try:
            raw_body = gzip.decompress(raw_path.read_bytes())
        except (OSError, EOFError, gzip.BadGzipFile) as exc:
            raise ResumeValidationError("completed raw response is corrupt") from exc
        response_sha = sha256_bytes(raw_body)
        if response_sha != marker.get("response_sha256"):
            raise ResumeValidationError("completed raw response hash mismatch")
        validated = validate_page(
            raw_body,
            spec,
            window_end_exclusive_ms=window_end_exclusive_ms,
        )
        if validated.raw_row_count != marker.get("row_count"):
            raise ResumeValidationError("completion marker row_count mismatch")
        return StoredPage(
            spec=spec,
            validated=validated,
            response_sha256=response_sha,
            raw_path=raw_path,
            resumed=True,
        )

    def commit_page(
        self,
        spec: RequestSpec,
        raw_body: bytes,
        validated: ValidatedPage,
        *,
        response_meta: Mapping[str, Any],
    ) -> StoredPage:
        raw_path, marker_path = self._paths(spec)
        response_sha = sha256_bytes(raw_body)
        compressed = gzip.compress(raw_body, compresslevel=9, mtime=0)
        if raw_path.exists():
            try:
                current = gzip.decompress(raw_path.read_bytes())
            except (OSError, EOFError, gzip.BadGzipFile) as exc:
                raise ResumeValidationError("orphan raw response is corrupt") from exc
            if sha256_bytes(current) != response_sha:
                raise ResumeValidationError("orphan raw response conflicts with retry")
        else:
            _atomic_write(raw_path, compressed)

        marker = {
            "schema_version": "DataCoverageRepairPageMarkerV1",
            "request_id": spec.request_id,
            "request": spec.identity_payload(),
            "response_sha256": response_sha,
            "raw_path": raw_path.relative_to(self.root).as_posix(),
            "row_count": validated.raw_row_count,
            "duplicate_count": validated.duplicate_count,
            **dict(response_meta),
        }
        marker_bytes = canonical_json_bytes(marker) + b"\n"
        if marker_path.exists():
            if marker_path.read_bytes() != marker_bytes:
                raise ResumeValidationError("completion marker conflicts with retry")
        else:
            _atomic_write(marker_path, marker_bytes)
        return StoredPage(
            spec=spec,
            validated=validated,
            response_sha256=response_sha,
            raw_path=raw_path,
            resumed=False,
        )

    def store_failed_body(
        self,
        spec: RequestSpec,
        attempt: int,
        raw_body: bytes,
    ) -> Path:
        response_sha = sha256_bytes(raw_body)
        path = (
            self.failure_root
            / f"{spec.request_id}.attempt-{attempt:02d}.{response_sha}.json.gz"
        )
        payload = gzip.compress(raw_body, compresslevel=9, mtime=0)
        if path.exists():
            if path.read_bytes() != payload:
                raise ResumeValidationError("failed-attempt artifact conflict")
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
        self._rate = rate
        self._period = period_seconds
        self._clock = clock
        self._sleep = sleep
        self._starts: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = self._clock()
                while self._starts and now - self._starts[0] >= self._period:
                    self._starts.popleft()
                if len(self._starts) < self._rate:
                    self._starts.append(now)
                    return
                await self._sleep(self._period - (now - self._starts[0]))


class BackfillFetcher:
    def __init__(
        self,
        *,
        session: Any,
        store: ArtifactStore,
        window_end_exclusive_ms: int,
        rate_limiter: AsyncRateLimiter | None = None,
        max_concurrency: int = 4,
        timeout_seconds: int = 20,
        max_attempts: int = 5,
        retry_backoff_seconds: Sequence[float] = (1, 2, 4, 8, 16),
        retry_http_status: Iterable[int] = (418, 429, 500, 502, 503, 504),
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.session = session
        self.store = store
        self.window_end_exclusive_ms = window_end_exclusive_ms
        self.rate_limiter = rate_limiter or AsyncRateLimiter(4)
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.retry_backoff_seconds = tuple(retry_backoff_seconds)
        self.retry_http_status = frozenset(retry_http_status)
        self.sleep = sleep
        if len(self.retry_backoff_seconds) < self.max_attempts:
            raise ValueError("retry backoff schedule is shorter than max_attempts")

    def _ledger_record(
        self,
        spec: RequestSpec,
        *,
        attempt: int,
        http_status: int | None,
        final_url_host: str | None,
        response_sha256: str | None,
        raw_path: str | None,
        row_count: int | None,
        outcome: str,
        error: str | None = None,
    ) -> dict[str, Any]:
        return {
            "request_id": spec.request_id,
            "endpoint": spec.endpoint,
            "symbol": spec.symbol,
            "timeframe": spec.timeframe,
            "startTime": spec.start_time,
            "endTime": spec.end_time,
            "limit": spec.limit,
            "attempt": attempt,
            "http_status": http_status,
            "final_url_host": final_url_host,
            "fetched_at_utc": utc_now(),
            "response_sha256": response_sha256,
            "raw_path": raw_path,
            "row_count": row_count,
            "outcome": outcome,
            "error": error,
        }

    async def fetch_request(self, spec: RequestSpec) -> StoredPage:
        cached = self.store.load_completed(
            spec,
            window_end_exclusive_ms=self.window_end_exclusive_ms,
        )
        if cached is not None:
            await self.store.append_ledger(
                self._ledger_record(
                    spec,
                    attempt=0,
                    http_status=200,
                    final_url_host=DEMO_HOST,
                    response_sha256=cached.response_sha256,
                    raw_path=cached.raw_path.relative_to(
                        self.store.root
                    ).as_posix(),
                    row_count=cached.validated.raw_row_count,
                    outcome="resumed_verified",
                )
            )
            return cached

        url = f"{DEMO_BASE_URL}{spec.endpoint}"
        assert_demo_url(url)
        last_error: BaseException | None = None
        for attempt in range(1, self.max_attempts + 1):
            await self.rate_limiter.acquire()
            status: int | None = None
            host: str | None = None
            raw_body: bytes | None = None
            try:
                async with self.semaphore:
                    async with self.session.get(
                        url,
                        params=spec.query_params(),
                        allow_redirects=False,
                        ssl=True,
                        timeout=self.timeout_seconds,
                    ) as response:
                        status = int(response.status)
                        final_url = str(response.url)
                        host = urlsplit(final_url).hostname
                        assert_demo_url(final_url)
                        if getattr(response, "history", ()):
                            raise SourceAuthorityViolation("redirect history is forbidden")
                        raw_body = await response.read()
                        response_sha = sha256_bytes(raw_body)
                        if 300 <= status < 400:
                            raise SourceAuthorityViolation(
                                f"redirect response is forbidden: HTTP {status}"
                            )
                        if status == 200:
                            validated = validate_page(
                                raw_body,
                                spec,
                                window_end_exclusive_ms=self.window_end_exclusive_ms,
                            )
                            meta = {
                                "http_status": status,
                                "final_url_host": host,
                                "fetched_at_utc": utc_now(),
                            }
                            stored = self.store.commit_page(
                                spec,
                                raw_body,
                                validated,
                                response_meta=meta,
                            )
                            await self.store.append_ledger(
                                self._ledger_record(
                                    spec,
                                    attempt=attempt,
                                    http_status=status,
                                    final_url_host=host,
                                    response_sha256=response_sha,
                                    raw_path=stored.raw_path.relative_to(
                                        self.store.root
                                    ).as_posix(),
                                    row_count=validated.raw_row_count,
                                    outcome="committed",
                                )
                            )
                            return stored

                        failure_path = self.store.store_failed_body(
                            spec, attempt, raw_body
                        )
                        await self.store.append_ledger(
                            self._ledger_record(
                                spec,
                                attempt=attempt,
                                http_status=status,
                                final_url_host=host,
                                response_sha256=response_sha,
                                raw_path=failure_path.relative_to(
                                    self.store.root
                                ).as_posix(),
                                row_count=None,
                                outcome=(
                                    "transient_http_failure"
                                    if status in self.retry_http_status
                                    else "fatal_http_failure"
                                ),
                                error=f"HTTP {status}",
                            )
                        )
                        if status not in self.retry_http_status:
                            raise UnresolvedSeriesFailure(
                                f"non-retryable HTTP {status} for {spec.request_id}"
                            )
                        last_error = UnresolvedSeriesFailure(f"HTTP {status}")
            except (SourceAuthorityViolation, ResponseContractViolation) as exc:
                failure_path: Path | None = None
                response_sha: str | None = None
                if raw_body is not None:
                    response_sha = sha256_bytes(raw_body)
                    failure_path = self.store.store_failed_body(
                        spec, attempt, raw_body
                    )
                await self.store.append_ledger(
                    self._ledger_record(
                        spec,
                        attempt=attempt,
                        http_status=status,
                        final_url_host=host,
                        response_sha256=response_sha,
                        raw_path=(
                            failure_path.relative_to(self.store.root).as_posix()
                            if failure_path is not None
                            else None
                        ),
                        row_count=None,
                        outcome=(
                            "fatal_source_authority_violation"
                            if isinstance(exc, SourceAuthorityViolation)
                            else "fatal_response_contract_violation"
                        ),
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                await self.store.append_ledger(
                    self._ledger_record(
                        spec,
                        attempt=attempt,
                        http_status=None,
                        final_url_host=None,
                        response_sha256=None,
                        raw_path=None,
                        row_count=None,
                        outcome="transient_transport_failure",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
            if attempt < self.max_attempts:
                await self.sleep(self.retry_backoff_seconds[attempt - 1])

        raise UnresolvedSeriesFailure(
            f"request exhausted retries: {spec.request_id}: {last_error}"
        )

    async def fetch_series(
        self,
        *,
        endpoint: str,
        symbol: str,
        timeframe: str | None,
        start_time: int,
        end_exclusive: int,
        limit: int,
        maximum_pages: int,
    ) -> SeriesResult:
        cursor = start_time
        page_requests = 0
        data_pages = 0
        raw_rows = 0
        unique_rows = 0
        duplicate_rows = 0
        resumed_pages = 0
        terminal = ""

        while True:
            if page_requests >= maximum_pages:
                raise ResponseContractViolation("maximum page count exceeded")
            spec = RequestSpec(
                endpoint=endpoint,
                symbol=symbol,
                timeframe=timeframe,
                start_time=cursor,
                end_time=end_exclusive - 1,
                limit=limit,
            )
            page = await self.fetch_request(spec)
            page_requests += 1
            data_pages += 1
            raw_rows += page.validated.raw_row_count
            unique_rows += len(page.validated.rows)
            duplicate_rows += page.validated.duplicate_count
            resumed_pages += int(page.resumed)
            if page.validated.empty:
                terminal = "empty_response"
                break

            next_start = next_page_start(spec, page.validated)
            if next_start >= end_exclusive:
                terminal = "end_bound_reached"
                break
            if page.validated.raw_row_count == limit:
                cursor = next_start
                continue

            if page_requests >= maximum_pages:
                raise ResponseContractViolation("maximum page count exceeded by probe")
            probe_spec = RequestSpec(
                endpoint=endpoint,
                symbol=symbol,
                timeframe=timeframe,
                start_time=next_start,
                end_time=end_exclusive - 1,
                limit=1,
            )
            probe = await self.fetch_request(probe_spec)
            page_requests += 1
            resumed_pages += int(probe.resumed)
            if probe.validated.empty:
                terminal = "short_page_empty_probe"
                break
            cursor = next_start

        return SeriesResult(
            endpoint=endpoint,
            symbol=symbol,
            timeframe=timeframe,
            page_requests=page_requests,
            data_pages=data_pages,
            raw_rows=raw_rows,
            unique_rows=unique_rows,
            duplicate_rows=duplicate_rows,
            resumed_pages=resumed_pages,
            terminal=terminal,
        )


def _parse_utc_ms(value: str) -> int:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("window timestamp must be timezone-aware")
    return int(parsed.timestamp() * 1000)


def _load_and_verify_contract(root: Path) -> dict[str, Any]:
    path = root / CONTRACT_REL
    actual = sha256_file(path)
    if actual != CONTRACT_SHA256:
        raise BackfillFetchError(
            f"DataCoverageRepairContractV1 drift: expected={CONTRACT_SHA256} "
            f"actual={actual}"
        )
    contract = json.loads(path.read_text(encoding="utf-8"))
    if contract.get("status") != "FROZEN_BEFORE_BUILD":
        raise BackfillFetchError("coverage repair contract is not frozen")
    if contract.get("authority") != "operator-approved demo-only offline measurement build":
        raise BackfillFetchError("coverage repair authority drift")
    if contract["boundaries"]["source_base_url"] != DEMO_BASE_URL:
        raise SourceAuthorityViolation("contract source base URL drift")
    return contract


async def fetch_all(
    root: Path,
    *,
    implementation_seal_sha256: str,
) -> list[SeriesResult]:
    root = root.resolve()
    contract = _load_and_verify_contract(root)
    seal_sha = implementation_seal_sha256.lower()
    if not SHA256_RE.fullmatch(seal_sha):
        raise ValueError("implementation_seal_sha256 must be 64 lowercase hex chars")
    verify_implementation_seal(root, seal_sha)

    symbol_path = root / contract["frozen_inputs"]["symbol_set_path"]
    if sha256_file(symbol_path) != contract["frozen_inputs"]["symbol_set_file_sha256"]:
        raise BackfillFetchError("backfill symbol-set file hash drift")
    symbol_payload = json.loads(symbol_path.read_text(encoding="utf-8"))
    if (
        symbol_payload.get("payload_sha256")
        != contract["frozen_inputs"]["symbol_set_payload_sha256"]
    ):
        raise BackfillFetchError("backfill symbol-set payload hash drift")
    symbols = symbol_payload.get("symbols")
    if not isinstance(symbols, list) or len(symbols) != contract["frozen_inputs"]["symbol_count"]:
        raise BackfillFetchError("backfill symbol-set count drift")

    overlay = (root / contract["boundaries"]["overlay_root"]).resolve()
    try:
        overlay.relative_to(root)
    except ValueError as exc:
        raise BackfillFetchError("overlay root escapes workspace") from exc
    store = ArtifactStore(overlay)
    run_meta = {
        "contract_sha256": CONTRACT_SHA256,
        "implementation_seal_sha256": seal_sha,
        "symbol_set_sha256": contract["frozen_inputs"]["symbol_set_file_sha256"],
        "window": contract["window"],
        "base_url": DEMO_BASE_URL,
    }
    store.initialize_run_meta(run_meta)

    start_ms = _parse_utc_ms(contract["window"]["start_inclusive"])
    end_ms = _parse_utc_ms(contract["window"]["end_exclusive"])
    policy = contract["request_policy"]
    timeout = aiohttp.ClientTimeout(total=policy["timeout_seconds"])
    tls_context = ssl.create_default_context()
    connector = aiohttp.TCPConnector(
        ssl=tls_context,
        limit=policy["max_concurrency"],
    )
    headers = {"User-Agent": policy["user_agent"]}
    results: list[SeriesResult] = []
    result_lock = asyncio.Lock()

    async with aiohttp.ClientSession(
        timeout=timeout,
        connector=connector,
        headers=headers,
        raise_for_status=False,
    ) as session:
        limiter = AsyncRateLimiter(policy["global_max_requests_per_second"])
        fetcher = BackfillFetcher(
            session=session,
            store=store,
            window_end_exclusive_ms=end_ms,
            rate_limiter=limiter,
            max_concurrency=policy["max_concurrency"],
            timeout_seconds=policy["timeout_seconds"],
            max_attempts=policy["max_attempts"],
            retry_backoff_seconds=policy["retry_backoff_seconds"],
            retry_http_status=policy["retry_http_status"],
        )

        async def run_one(
            endpoint: str,
            symbol: str,
            timeframe: str | None,
            limit: int,
            maximum_pages: int,
        ) -> None:
            result = await fetcher.fetch_series(
                endpoint=endpoint,
                symbol=symbol,
                timeframe=timeframe,
                start_time=start_ms,
                end_exclusive=end_ms,
                limit=limit,
                maximum_pages=maximum_pages,
            )
            async with result_lock:
                results.append(result)

        async with asyncio.TaskGroup() as group:
            kline = contract["endpoints"]["klines"]
            funding = contract["endpoints"]["funding"]
            for symbol in symbols:
                for timeframe in kline["timeframes"]:
                    group.create_task(
                        run_one(
                            kline["path"],
                            symbol,
                            timeframe,
                            kline["limit"],
                            kline["maximum_pages_per_symbol_timeframe"],
                        )
                    )
                group.create_task(
                    run_one(
                        funding["path"],
                        symbol,
                        None,
                        funding["limit"],
                        funding["maximum_pages_per_symbol"],
                    )
                )

    ordered = sorted(
        results,
        key=lambda item: (item.symbol, item.endpoint, item.timeframe or ""),
    )
    expected_series = len(symbols) * 3
    if len(ordered) != expected_series:
        raise UnresolvedSeriesFailure(
            f"incomplete series set: expected={expected_series} actual={len(ordered)}"
        )
    report = {
        "schema_version": "DataCoverageRepairSeriesReportV1",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "contract_sha256": CONTRACT_SHA256,
        "implementation_seal_sha256": seal_sha,
        "completed_series": len(ordered),
        "unresolved_series_failures": 0,
        "series": [asdict(item) for item in ordered],
    }
    report["report_payload_sha256"] = sha256_bytes(canonical_json_bytes(report))
    _atomic_write(
        overlay / "series_report.json",
        json.dumps(report, indent=2, sort_keys=True).encode("utf-8") + b"\n",
    )
    return ordered


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--implementation-seal-sha256", required=True)
    args = parser.parse_args()
    results = asyncio.run(
        fetch_all(
            args.root,
            implementation_seal_sha256=args.implementation_seal_sha256,
        )
    )
    print(
        json.dumps(
            {
                "completed_series": len(results),
                "unresolved_series_failures": 0,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
