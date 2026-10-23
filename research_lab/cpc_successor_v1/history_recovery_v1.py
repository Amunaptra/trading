"""Explicit full-universe recovery resource profile; not entry gate tuning.

Keep one history request in flight, existing shared-source headroom/backoff and
market priority. Only the legacy twelve-symbol pacing is scaled for full scope.
REST receipts seed chronology; they never become fresh execution observations.
"""


def history_profile(*, full_universe):
    if type(full_universe) is not bool:
        raise ValueError('explicit_history_scope_required')
    return dict(schema_version='CPCSuccessorHistoryRecoveryV1',
                scope='FULL_UNIVERSE' if full_universe else 'LEGACY_COVERAGE',
                requests_per_rolling_minute=120 if full_universe else 12,
                request_interval_seconds=.51 if full_universe else 5.1,
                max_inflight=1, host_weight_headroom_fraction=.7,
                current_market_has_priority=True, rest_receipts_are_entry_triggers=False)
