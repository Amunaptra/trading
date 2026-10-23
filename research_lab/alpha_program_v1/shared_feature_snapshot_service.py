"""Continuously refresh the bounded SharedMarketFeatureSnapshotV1 file.

This is a thin scheduling wrapper around
``research_lab.alpha_program_v1.shared_feature_materializer.materialize``.  It
adds a run loop, a healthcheck, freshness/last-success/last-error visibility,
bounded retry/backoff, and graceful shutdown.  It performs no network I/O of
its own -- ``materialize`` reads local shared raw sources by reference -- and
it writes only the single atomic bounded-latest snapshot file plus a bounded
status file.  It has no strategy, signal, order, or V4 authority and is not
activated by default; see ``deploy/truenas/compose.yaml`` for the disabled
optional Compose profile.

The status payload carries an explicit ``health_state`` (``HEALTHY`` /
``DEGRADED`` / ``UNHEALTHY``) derived from ``consecutive_failures``, not only
a success-age number.  ``healthcheck()`` fails as soon as ``health_state ==
"UNHEALTHY"`` (repeated consecutive failures,
``UNHEALTHY_CONSECUTIVE_FAILURES`` or more), even while the last success is
still within the stale-success timeout -- a single transient failure with a
recent success stays ``DEGRADED`` and the external healthcheck still passes.
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import threading
from pathlib import Path
from typing import Any, Iterable

from .shared_feature_materializer import (
    DEFAULT_OUTPUT,
    DEFAULT_SYMBOLS,
    atomic_write_json,
    materialize,
    now_ms,
)


SCHEMA_VERSION = "SharedFeatureSnapshotServiceStatusV1"
RUNTIME_AUTHORITY = "NONE"
DEFAULT_INTERVAL_SECONDS = 300.0
DEFAULT_MAX_BACKOFF_SECONDS = 300.0
# The slowest owned source is the 5-minute OI feed and a full fail-closed chain
# pass currently takes about 2.5 minutes.  A 30-second loop only reread the same
# immutable history and kept a CPU/storage core busy without producing newer
# evidence.  The health window covers one 5-minute sleep plus one measured
# materialization pass while repeated failures still fail immediately below.
DEFAULT_HEALTHCHECK_MAX_AGE_SECONDS = 900.0
DEFAULT_STATUS_PATH = Path("research_lab/runtime/shared_feature_snapshot_service_status.json")
# Operational service-liveness bookkeeping (not a trading/measurement
# threshold): how many consecutive failed ticks before the service reports
# itself UNHEALTHY rather than DEGRADED. A single transient failure with a
# still-recent last success is DEGRADED, not UNHEALTHY.
UNHEALTHY_CONSECUTIVE_FAILURES = 2


class SharedFeatureSnapshotServiceLoop:
    """Bounded, restart-safe refresh loop for the shared feature snapshot."""

    def __init__(
        self,
        *,
        root: Path,
        symbols: Iterable[str],
        output_path: Path,
        status_path: Path,
        interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
        max_backoff_seconds: float = DEFAULT_MAX_BACKOFF_SECONDS,
    ):
        self.root = root
        self.symbols = [str(symbol).upper().strip() for symbol in symbols]
        self.output_path = output_path
        self.status_path = status_path
        self.interval_seconds = float(interval_seconds)
        self.max_backoff_seconds = float(max_backoff_seconds)
        self.stop = threading.Event()
        self.started_at_ms = now_ms()
        self.tick_count = 0
        self.consecutive_failures = 0
        self.last_success_ms: int | None = None
        self.last_attempt_ms: int | None = None
        self.last_snapshot_id: str | None = None
        self.last_error: str | None = None

    def tick(self) -> bool:
        self.tick_count += 1
        self.last_attempt_ms = now_ms()
        try:
            payload = materialize(self.root, self.symbols, as_of_ms=self.last_attempt_ms)
            atomic_write_json(self.output_path, payload)
        except Exception as exc:  # the failure itself must remain visible, not silent
            self.consecutive_failures += 1
            self.last_error = f"{type(exc).__name__}:{exc}"
            logging.exception("shared feature snapshot refresh failed")
            return False
        self.consecutive_failures = 0
        self.last_error = None
        self.last_success_ms = now_ms()
        self.last_snapshot_id = payload.get("snapshot_id")
        return True

    def next_delay_seconds(self, ok: bool) -> float:
        if ok or self.consecutive_failures <= 0:
            return self.interval_seconds
        backoff = self.interval_seconds * (2 ** min(self.consecutive_failures, 8))
        return min(self.max_backoff_seconds, backoff)

    def health_state(self) -> str:
        if self.consecutive_failures <= 0:
            return "HEALTHY"
        if self.consecutive_failures < UNHEALTHY_CONSECUTIVE_FAILURES:
            return "DEGRADED"
        return "UNHEALTHY"

    def status_payload(self) -> dict[str, Any]:
        current = now_ms()
        return {
            "schema_version": SCHEMA_VERSION,
            "runtime_authority": RUNTIME_AUTHORITY,
            "updated_at_ms": current,
            "started_at_ms": self.started_at_ms,
            "symbols": self.symbols,
            "interval_seconds": self.interval_seconds,
            "max_backoff_seconds": self.max_backoff_seconds,
            "output_path": self.output_path.as_posix(),
            "tick_count": self.tick_count,
            "consecutive_failures": self.consecutive_failures,
            "health_state": self.health_state(),
            "last_attempt_age_ms": None if self.last_attempt_ms is None else current - self.last_attempt_ms,
            # Absolute epoch ms is persisted (not just a precomputed age) so a
            # healthcheck run from a separate process invocation can recompute
            # a live age instead of trusting a number captured whenever this
            # status file happened to be written.
            "last_success_ms": self.last_success_ms,
            "last_success_age_ms": None if self.last_success_ms is None else current - self.last_success_ms,
            "last_snapshot_id": self.last_snapshot_id,
            "last_error": self.last_error,
        }

    def run(self) -> None:
        while not self.stop.is_set():
            ok = self.tick()
            atomic_write_json(self.status_path, self.status_payload())
            self.stop.wait(self.next_delay_seconds(ok))


def healthcheck(status_path: Path, *, max_age_seconds: float = DEFAULT_HEALTHCHECK_MAX_AGE_SECONDS) -> int:
    """Healthy only if the last actual SUCCESS is recent AND the loop is not
    repeatedly failing right now.  A service stuck failing every tick still
    writes a fresh status record each interval and may still be within the
    stale-success timeout; gating on success-age alone would report that as
    healthy until ``max_age_seconds`` finally elapses.  ``health_state ==
    "UNHEALTHY"`` (repeated consecutive failures) fails the check
    immediately, independent of how recent the last success still is. Live
    success age is recomputed here from the persisted absolute
    ``last_success_ms`` rather than trusting the stored age snapshot.
    """
    try:
        payload = json.loads(status_path.read_text(encoding="utf-8"))
        current = now_ms()
        status_age_ms = current - int(payload["updated_at_ms"])
        last_success_ms = payload.get("last_success_ms")
        success_age_ms = None if last_success_ms is None else current - int(last_success_ms)
        healthy = (
            payload.get("schema_version") == SCHEMA_VERSION
            and payload.get("runtime_authority") == RUNTIME_AUTHORITY
            and status_age_ms <= max_age_seconds * 1000
            and success_age_ms is not None
            and success_age_ms <= max_age_seconds * 1000
            and payload.get("health_state") != "UNHEALTHY"
        )
    except Exception:
        healthy = False
    return 0 if healthy else 1


def install_signal_handlers(stop: threading.Event) -> None:
    def _handler(signum: int, frame: Any) -> None:  # noqa: ARG001 - signal handler signature
        stop.set()

    for signal_name in ("SIGINT", "SIGTERM"):
        if hasattr(signal, signal_name):
            try:
                signal.signal(getattr(signal, signal_name), _handler)
            except ValueError:
                # Signal handlers can only be installed on the main thread;
                # callers running this loop off-thread must manage shutdown.
                pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--status-path", type=Path, default=DEFAULT_STATUS_PATH)
    parser.add_argument("--interval-seconds", type=float, default=DEFAULT_INTERVAL_SECONDS)
    parser.add_argument("--max-backoff-seconds", type=float, default=DEFAULT_MAX_BACKOFF_SECONDS)
    parser.add_argument("--once", action="store_true", help="run a single tick and exit (for smoke testing)")
    parser.add_argument("--healthcheck", action="store_true")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else args.root / args.output
    status_path = args.status_path if args.status_path.is_absolute() else args.root / args.status_path
    if args.healthcheck:
        return healthcheck(status_path)
    logging.basicConfig(level=getattr(logging, args.log_level.upper()), format="%(asctime)s %(levelname)s %(message)s")
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    loop = SharedFeatureSnapshotServiceLoop(
        root=args.root,
        symbols=symbols,
        output_path=output,
        status_path=status_path,
        interval_seconds=args.interval_seconds,
        max_backoff_seconds=args.max_backoff_seconds,
    )
    if args.once:
        ok = loop.tick()
        atomic_write_json(loop.status_path, loop.status_payload())
        return 0 if ok else 1
    install_signal_handlers(loop.stop)
    loop.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
