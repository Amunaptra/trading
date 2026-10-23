from __future__ import annotations

import asyncio
import gzip
import json
import tempfile
import unittest
from pathlib import Path

import aiohttp
from yarl import URL

from research_lab.validation_harness.magnitude_feasibility_v1.backfill_fetch import (
    CONTRACT_SHA256,
    ArtifactStore,
    AsyncRateLimiter,
    BackfillFetcher,
    RequestSpec,
    ResponseContractViolation,
    ResumeValidationError,
    SourceAuthorityViolation,
    assert_demo_url,
    canonical_json_bytes,
    next_page_start,
    sha256_file,
    validate_page,
)


END_EXCLUSIVE = 10_000_000


def kline_row(open_time: int, *, close_time: int | None = None, close: str = "1"):
    return [
        open_time,
        "1",
        "2",
        "0.5",
        close,
        "10",
        close_time if close_time is not None else open_time + 899_999,
        "20",
        3,
        "4",
        "8",
        "0",
    ]


def response_body(rows) -> bytes:
    return json.dumps(rows, separators=(",", ":")).encode("utf-8")


class FakeResponse:
    def __init__(self, status: int, body: bytes, url: str) -> None:
        self.status = status
        self._body = body
        self.url = URL(url)
        self.history = ()

    async def read(self) -> bytes:
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeSession:
    def __init__(self, responses) -> None:
        self.responses = list(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if not self.responses:
            raise AssertionError("unexpected network call")
        item = self.responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


class ImmediateLimiter:
    async def acquire(self) -> None:
        return None


async def no_sleep(_seconds: float) -> None:
    return None


class PureHelperTests(unittest.TestCase):
    def test_frozen_contract_hash_matches(self):
        root = Path(__file__).resolve().parents[4]
        path = (
            root
            / "docs/arch/magnitude_feasibility_v1/"
            "DataCoverageRepairContractV1.yaml"
        )
        self.assertEqual(sha256_file(path), CONTRACT_SHA256)

    def test_request_id_is_canonical_and_stable(self):
        spec = RequestSpec(
            "/fapi/v1/klines", "BTCUSDT", "15m", 10, 99, 1000
        )
        expected = {
            "endpoint": "/fapi/v1/klines",
            "endTime": 99,
            "limit": 1000,
            "startTime": 10,
            "symbol": "BTCUSDT",
            "timeframe": "15m",
        }
        self.assertEqual(
            canonical_json_bytes(spec.identity_payload()),
            canonical_json_bytes(expected),
        )
        self.assertEqual(spec.request_id, spec.request_id)
        self.assertEqual(len(spec.request_id), 64)

    def test_demo_authority_is_exact(self):
        assert_demo_url("https://demo-fapi.binance.com/fapi/v1/klines")
        for url in (
            "http://demo-fapi.binance.com/fapi/v1/klines",
            "https://fapi.binance.com/fapi/v1/klines",
            "https://demo-fapi.binance.com.evil.test/fapi/v1/klines",
            "https://demo-fapi.binance.com:444/fapi/v1/klines",
        ):
            with self.subTest(url=url), self.assertRaises(SourceAuthorityViolation):
                assert_demo_url(url)

    def test_page_validation_dedupes_exact_rows_and_advances(self):
        first = kline_row(0)
        second = kline_row(900_000)
        spec = RequestSpec(
            "/fapi/v1/klines", "BTCUSDT", "15m", 0, 2_000_000, 1000
        )
        page = validate_page(
            response_body([first, first, second]),
            spec,
            window_end_exclusive_ms=END_EXCLUSIVE,
        )
        self.assertEqual(page.raw_row_count, 3)
        self.assertEqual(page.duplicate_count, 1)
        self.assertEqual(len(page.rows), 2)
        self.assertEqual(next_page_start(spec, page), 1_800_000)

    def test_conflicting_duplicate_out_of_order_and_bounds_are_fatal(self):
        spec = RequestSpec(
            "/fapi/v1/klines", "BTCUSDT", "15m", 0, 2_000_000, 1000
        )
        conflicting = [kline_row(0), kline_row(0, close="9")]
        out_of_order = [kline_row(900_000), kline_row(0)]
        outside = [kline_row(2_700_000)]
        for rows in (conflicting, out_of_order, outside):
            with self.subTest(rows=rows), self.assertRaises(
                ResponseContractViolation
            ):
                validate_page(
                    response_body(rows),
                    spec,
                    window_end_exclusive_ms=END_EXCLUSIVE,
                )

    def test_non_array_and_unclosed_kline_are_fatal(self):
        spec = RequestSpec(
            "/fapi/v1/klines", "BTCUSDT", "15m", 0, END_EXCLUSIVE - 1, 1000
        )
        with self.assertRaises(ResponseContractViolation):
            validate_page(
                b'{"code":-1}',
                spec,
                window_end_exclusive_ms=END_EXCLUSIVE,
            )
        with self.assertRaises(ResponseContractViolation):
            validate_page(
                response_body([kline_row(0, close_time=END_EXCLUSIVE)]),
                spec,
                window_end_exclusive_ms=END_EXCLUSIVE,
            )


class FetcherTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ArtifactStore(Path(self.temp.name))
        self.store.initialize_run_meta(
            {
                "contract_sha256": CONTRACT_SHA256,
                "implementation_seal_sha256": "a" * 64,
                "symbol_set_sha256": "b" * 64,
                "window": {
                    "start_inclusive": "2026-02-11T00:00:00Z",
                    "end_exclusive": "2026-07-27T00:00:00Z",
                },
                "base_url": "https://demo-fapi.binance.com",
            }
        )

    def tearDown(self):
        self.temp.cleanup()

    def make_fetcher(self, responses):
        session = FakeSession(responses)
        fetcher = BackfillFetcher(
            session=session,
            store=self.store,
            window_end_exclusive_ms=END_EXCLUSIVE,
            rate_limiter=ImmediateLimiter(),
            sleep=no_sleep,
        )
        return fetcher, session

    async def test_short_page_requires_empty_probe_and_both_are_committed(self):
        url = "https://demo-fapi.binance.com/fapi/v1/klines"
        fetcher, session = self.make_fetcher(
            [
                FakeResponse(
                    200,
                    response_body([kline_row(0), kline_row(900_000)]),
                    url,
                ),
                FakeResponse(200, b"[]", url),
            ]
        )
        result = await fetcher.fetch_series(
            endpoint="/fapi/v1/klines",
            symbol="BTCUSDT",
            timeframe="15m",
            start_time=0,
            end_exclusive=END_EXCLUSIVE,
            limit=1000,
            maximum_pages=32,
        )
        self.assertEqual(result.terminal, "short_page_empty_probe")
        self.assertEqual(result.page_requests, 2)
        self.assertEqual(result.data_pages, 1)
        self.assertEqual(len(session.calls), 2)
        self.assertEqual(session.calls[1][1]["params"]["limit"], "1")
        self.assertFalse(session.calls[0][1]["allow_redirects"])
        self.assertTrue(session.calls[0][1]["ssl"])
        self.assertEqual(len(list((self.store.marker_root / "klines").glob("*"))), 2)

    async def test_transient_status_retries_and_is_preserved_in_ledger(self):
        url = "https://demo-fapi.binance.com/fapi/v1/fundingRate"
        fetcher, session = self.make_fetcher(
            [
                FakeResponse(429, b'{"code":-1003}', url),
                FakeResponse(200, b"[]", url),
            ]
        )
        spec = RequestSpec(
            "/fapi/v1/fundingRate", "BTCUSDT", None, 0, END_EXCLUSIVE - 1, 1000
        )
        page = await fetcher.fetch_request(spec)
        self.assertTrue(page.validated.empty)
        self.assertEqual(len(session.calls), 2)
        records = [
            json.loads(line)
            for line in self.store.ledger_path.read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(
            [record["outcome"] for record in records],
            ["transient_http_failure", "committed"],
        )
        failed = list(self.store.failure_root.glob("*.json.gz"))
        self.assertEqual(len(failed), 1)
        self.assertEqual(gzip.decompress(failed[0].read_bytes()), b'{"code":-1003}')

    async def test_verified_resume_performs_no_network_call(self):
        url = "https://demo-fapi.binance.com/fapi/v1/fundingRate"
        spec = RequestSpec(
            "/fapi/v1/fundingRate", "BTCUSDT", None, 0, END_EXCLUSIVE - 1, 1000
        )
        first, _session = self.make_fetcher([FakeResponse(200, b"[]", url)])
        committed = await first.fetch_request(spec)
        self.assertFalse(committed.resumed)

        resumed, empty_session = self.make_fetcher([])
        cached = await resumed.fetch_request(spec)
        self.assertTrue(cached.resumed)
        self.assertEqual(empty_session.calls, [])

    async def test_corrupt_resumed_raw_is_fatal(self):
        url = "https://demo-fapi.binance.com/fapi/v1/fundingRate"
        spec = RequestSpec(
            "/fapi/v1/fundingRate", "BTCUSDT", None, 0, END_EXCLUSIVE - 1, 1000
        )
        first, _session = self.make_fetcher([FakeResponse(200, b"[]", url)])
        committed = await first.fetch_request(spec)
        committed.raw_path.write_bytes(b"not-gzip")

        resumed, _empty = self.make_fetcher([])
        with self.assertRaises(ResumeValidationError):
            await resumed.fetch_request(spec)

    async def test_redirect_response_is_authority_violation(self):
        url = "https://demo-fapi.binance.com/fapi/v1/fundingRate"
        fetcher, _session = self.make_fetcher(
            [FakeResponse(302, b"", url)]
        )
        spec = RequestSpec(
            "/fapi/v1/fundingRate", "BTCUSDT", None, 0, END_EXCLUSIVE - 1, 1000
        )
        with self.assertRaises(SourceAuthorityViolation):
            await fetcher.fetch_request(spec)
        record = json.loads(
            self.store.ledger_path.read_text(encoding="utf-8").splitlines()[0]
        )
        self.assertEqual(record["outcome"], "fatal_source_authority_violation")

    async def test_invalid_success_body_is_preserved_as_fatal_evidence(self):
        url = "https://demo-fapi.binance.com/fapi/v1/fundingRate"
        fetcher, _session = self.make_fetcher(
            [FakeResponse(200, b'{"not":"an array"}', url)]
        )
        spec = RequestSpec(
            "/fapi/v1/fundingRate", "BTCUSDT", None, 0, END_EXCLUSIVE - 1, 1000
        )
        with self.assertRaises(ResponseContractViolation):
            await fetcher.fetch_request(spec)
        record = json.loads(
            self.store.ledger_path.read_text(encoding="utf-8").splitlines()[0]
        )
        self.assertEqual(record["outcome"], "fatal_response_contract_violation")
        self.assertTrue((self.store.root / record["raw_path"]).is_file())

    async def test_maximum_page_count_is_fail_closed(self):
        url = "https://demo-fapi.binance.com/fapi/v1/klines"
        fetcher, _session = self.make_fetcher(
            [
                FakeResponse(200, response_body([kline_row(0)]), url),
            ]
        )
        with self.assertRaises(ResponseContractViolation):
            await fetcher.fetch_series(
                endpoint="/fapi/v1/klines",
                symbol="BTCUSDT",
                timeframe="15m",
                start_time=0,
                end_exclusive=END_EXCLUSIVE,
                limit=1000,
                maximum_pages=1,
            )

    async def test_transport_exception_retries(self):
        url = "https://demo-fapi.binance.com/fapi/v1/fundingRate"
        fetcher, session = self.make_fetcher(
            [aiohttp.ClientConnectionError("offline"), FakeResponse(200, b"[]", url)]
        )
        spec = RequestSpec(
            "/fapi/v1/fundingRate", "BTCUSDT", None, 0, END_EXCLUSIVE - 1, 1000
        )
        page = await fetcher.fetch_request(spec)
        self.assertTrue(page.validated.empty)
        self.assertEqual(len(session.calls), 2)


class RateLimiterTests(unittest.IsolatedAsyncioTestCase):
    async def test_rate_limiter_blocks_fifth_start_in_window(self):
        now = [0.0]
        sleeps = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)
            now[0] += seconds

        limiter = AsyncRateLimiter(
            4,
            clock=lambda: now[0],
            sleep=fake_sleep,
        )
        for _ in range(5):
            await limiter.acquire()
        self.assertEqual(len(sleeps), 1)
        self.assertAlmostEqual(sleeps[0], 1.0)


if __name__ == "__main__":
    unittest.main()
