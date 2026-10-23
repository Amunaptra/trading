from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.shared_feature_snapshot_service import (
    SCHEMA_VERSION,
    UNHEALTHY_CONSECUTIVE_FAILURES,
    SharedFeatureSnapshotServiceLoop,
    healthcheck,
)
from research_lab.alpha_program_v1.tests.test_development_readiness_v1 import _seed_full_history, WARMUP_MS


class SharedFeatureSnapshotServiceLoopTest(unittest.TestCase):
    def _loop(self, root: Path, **overrides) -> SharedFeatureSnapshotServiceLoop:
        defaults = dict(
            root=root,
            symbols=["BTCUSDT"],
            output_path=root / "research_lab/runtime/shared_market_feature_snapshot.json",
            status_path=root / "research_lab/runtime/shared_feature_snapshot_service_status.json",
            interval_seconds=0.01,
            max_backoff_seconds=0.05,
        )
        defaults.update(overrides)
        return SharedFeatureSnapshotServiceLoop(**defaults)

    def test_successful_tick_writes_bounded_snapshot_and_clears_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _seed_full_history(root, "BTCUSDT", start_ms=0, as_of_ms=WARMUP_MS)
            loop = self._loop(root)
            ok = loop.tick()
            self.assertTrue(ok)
            self.assertIsNone(loop.last_error)
            self.assertIsNotNone(loop.last_snapshot_id)
            self.assertTrue(loop.output_path.exists())
            payload = json.loads(loop.output_path.read_text(encoding="utf-8"))
            self.assertEqual("SharedMarketFeatureSnapshotV1", payload["schema_version"])
            self.assertEqual("NONE", payload["runtime_authority"])

    def test_failed_tick_surfaces_error_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            # No shared source data has been seeded: materialize() must raise,
            # and the loop must record that failure rather than propagate it.
            loop = self._loop(root)
            ok = loop.tick()
            self.assertFalse(ok)
            self.assertEqual(1, loop.consecutive_failures)
            self.assertIsNotNone(loop.last_error)

    def test_backoff_grows_after_repeated_failure_and_resets_on_success(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            loop = self._loop(root, interval_seconds=1.0, max_backoff_seconds=10.0)
            loop.consecutive_failures = 3
            self.assertEqual(8.0, loop.next_delay_seconds(ok=False))
            loop.consecutive_failures = 10
            self.assertEqual(10.0, loop.next_delay_seconds(ok=False))
            self.assertEqual(1.0, loop.next_delay_seconds(ok=True))

    def test_status_payload_reports_bounded_freshness_fields(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _seed_full_history(root, "BTCUSDT", start_ms=0, as_of_ms=WARMUP_MS)
            loop = self._loop(root)
            loop.tick()
            status = loop.status_payload()
            self.assertEqual(SCHEMA_VERSION, status["schema_version"])
            self.assertEqual("NONE", status["runtime_authority"])
            self.assertEqual(1, status["tick_count"])
            self.assertIsNotNone(status["last_success_age_ms"])
            self.assertGreaterEqual(status["last_success_age_ms"], 0)
            self.assertEqual("HEALTHY", status["health_state"])

    def test_health_state_transitions_with_consecutive_failures(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            loop = self._loop(root)
            self.assertEqual(0, loop.consecutive_failures)
            self.assertEqual("HEALTHY", loop.health_state())
            loop.consecutive_failures = 1
            self.assertEqual("DEGRADED", loop.health_state())
            loop.consecutive_failures = UNHEALTHY_CONSECUTIVE_FAILURES
            self.assertEqual("UNHEALTHY", loop.health_state())
            loop.consecutive_failures = UNHEALTHY_CONSECUTIVE_FAILURES + 5
            self.assertEqual("UNHEALTHY", loop.health_state())

    def test_healthcheck_requires_fresh_recent_success(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            status_path = Path(folder) / "status.json"
            from research_lab.alpha_program_v1.shared_feature_snapshot_service import atomic_write_json

            now_ms_value = int(time.time() * 1000)
            fresh = {
                "schema_version": SCHEMA_VERSION,
                "runtime_authority": "NONE",
                "updated_at_ms": now_ms_value,
                "last_success_ms": now_ms_value - 100,
                "last_success_age_ms": 100,
            }
            atomic_write_json(status_path, fresh)
            self.assertEqual(0, healthcheck(status_path))

            stale_status_file = {**fresh, "updated_at_ms": now_ms_value - 999_000}
            atomic_write_json(status_path, stale_status_file)
            self.assertEqual(1, healthcheck(status_path, max_age_seconds=1))

            never_succeeded = {**fresh, "last_success_ms": None, "last_success_age_ms": None}
            atomic_write_json(status_path, never_succeeded)
            self.assertEqual(1, healthcheck(status_path))

    def test_healthcheck_is_unhealthy_when_status_is_fresh_but_last_success_is_stale(self) -> None:
        # Regression: a service stuck failing every tick still writes a
        # freshly timestamped status record each interval. The healthcheck
        # must key off the actual last SUCCESS, not merely off the status
        # file's own write-freshness or the presence of the field.
        with tempfile.TemporaryDirectory() as folder:
            status_path = Path(folder) / "status.json"
            from research_lab.alpha_program_v1.shared_feature_snapshot_service import atomic_write_json

            now_ms_value = int(time.time() * 1000)
            payload = {
                "schema_version": SCHEMA_VERSION,
                "runtime_authority": "NONE",
                "updated_at_ms": now_ms_value,  # freshly written this instant
                "last_success_ms": now_ms_value - 10 * 60 * 1000,  # but last success was 10 minutes ago
                "last_success_age_ms": 10 * 60 * 1000,
                "consecutive_failures": 42,
            }
            atomic_write_json(status_path, payload)
            self.assertEqual(1, healthcheck(status_path, max_age_seconds=120))

    def test_healthcheck_fails_on_repeated_failures_even_with_recent_success(self) -> None:
        # Regression: repeated (>= UNHEALTHY_CONSECUTIVE_FAILURES) failures
        # must fail the healthcheck immediately, even while the last success
        # is still comfortably within the stale-success timeout. Waiting for
        # the 120s stale-success window to elapse before reporting unhealthy
        # would leave a genuinely broken loop reporting healthy for minutes.
        with tempfile.TemporaryDirectory() as folder:
            status_path = Path(folder) / "status.json"
            from research_lab.alpha_program_v1.shared_feature_snapshot_service import atomic_write_json

            now_ms_value = int(time.time() * 1000)
            payload = {
                "schema_version": SCHEMA_VERSION,
                "runtime_authority": "NONE",
                "updated_at_ms": now_ms_value,
                "last_success_ms": now_ms_value - 5_000,  # 5s ago -- well within max_age
                "last_success_age_ms": 5_000,
                "consecutive_failures": UNHEALTHY_CONSECUTIVE_FAILURES,
                "health_state": "UNHEALTHY",
            }
            atomic_write_json(status_path, payload)
            self.assertEqual(1, healthcheck(status_path, max_age_seconds=120))

    def test_healthcheck_passes_single_degraded_failure_with_recent_success(self) -> None:
        # A single transient failure with a still-recent success is
        # DEGRADED, not UNHEALTHY, and the external healthcheck still passes.
        with tempfile.TemporaryDirectory() as folder:
            status_path = Path(folder) / "status.json"
            from research_lab.alpha_program_v1.shared_feature_snapshot_service import atomic_write_json

            now_ms_value = int(time.time() * 1000)
            payload = {
                "schema_version": SCHEMA_VERSION,
                "runtime_authority": "NONE",
                "updated_at_ms": now_ms_value,
                "last_success_ms": now_ms_value - 5_000,
                "last_success_age_ms": 5_000,
                "consecutive_failures": 1,
                "health_state": "DEGRADED",
            }
            atomic_write_json(status_path, payload)
            self.assertEqual(0, healthcheck(status_path, max_age_seconds=120))

    def test_full_loop_tick_failures_surface_as_unhealthy_via_status_file(self) -> None:
        # End-to-end: one real successful tick (so last_success_ms is
        # genuinely recent), then repeated real failures (source data
        # removed) through UNHEALTHY_CONSECUTIVE_FAILURES ticks. The written
        # status file must fail healthcheck even though the earlier success
        # is still comfortably within max_age_seconds.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _seed_full_history(root, "BTCUSDT", start_ms=0, as_of_ms=WARMUP_MS)
            loop = self._loop(root)
            self.assertTrue(loop.tick())
            self.assertEqual("HEALTHY", loop.health_state())

            # Break the source so every subsequent tick genuinely fails.
            import shutil

            shutil.rmtree(root / "ws_collector")

            for _ in range(UNHEALTHY_CONSECUTIVE_FAILURES):
                self.assertFalse(loop.tick())
            self.assertEqual("UNHEALTHY", loop.health_state())

            status = loop.status_payload()
            from research_lab.alpha_program_v1.shared_feature_snapshot_service import atomic_write_json

            atomic_write_json(loop.status_path, status)
            self.assertIsNotNone(status["last_success_ms"])
            self.assertLess(status["last_success_age_ms"], 120_000)
            self.assertEqual(1, healthcheck(loop.status_path, max_age_seconds=120))

    def test_healthcheck_uses_live_recomputed_age_not_stored_snapshot(self) -> None:
        # The stored last_success_age_ms is only accurate at the instant the
        # status file was written; healthcheck must recompute from the
        # persisted absolute last_success_ms so a delayed check still fails
        # correctly even if the stored age snapshot looks fresh.
        with tempfile.TemporaryDirectory() as folder:
            status_path = Path(folder) / "status.json"
            from research_lab.alpha_program_v1.shared_feature_snapshot_service import atomic_write_json

            now_ms_value = int(time.time() * 1000)
            payload = {
                "schema_version": SCHEMA_VERSION,
                "runtime_authority": "NONE",
                "updated_at_ms": now_ms_value,
                "last_success_ms": now_ms_value - 500_000,
                "last_success_age_ms": 1,  # stale/misleading precomputed snapshot
            }
            atomic_write_json(status_path, payload)
            self.assertEqual(1, healthcheck(status_path, max_age_seconds=120))

    def test_run_stops_gracefully_when_stop_event_is_set(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _seed_full_history(root, "BTCUSDT", start_ms=0, as_of_ms=WARMUP_MS)
            loop = self._loop(root, interval_seconds=0.01)
            thread = threading.Thread(target=loop.run, daemon=True)
            thread.start()
            time.sleep(0.05)
            loop.stop.set()
            thread.join(timeout=2.0)
            self.assertFalse(thread.is_alive())
            self.assertGreater(loop.tick_count, 0)


if __name__ == "__main__":
    unittest.main()
