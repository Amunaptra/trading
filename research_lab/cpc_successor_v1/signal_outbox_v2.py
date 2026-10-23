"""Bounded, atomic current-close plan handoff. No order authority or network IO.

The coverage worker is the single publisher under its existing writer lock.
V4 must validate original expiry and make its own durable claim before submit.
This file is not an append-only queue and never replays historical observations.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import time

from .signal_plan_v2 import clock, digest, validate_signal_plan
from .full_universe_contract_v2 import FULL_OUTBOX_PLANS, FULL_OUTBOX_BYTES

SCHEMA = 'CPCSuccessorSignalOutboxV2'
MAX_BYTES = 262144
MAX_PLANS = 64


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False,
                      separators=(',', ':')).encode()


def read_current(path, *, membership_sha256, entry_policy_sha256, now_ms,
                 max_plans=MAX_PLANS, max_bytes=MAX_BYTES):
    """Untrusted bounded snapshot -> validated non-expired immutable drafts."""
    if (max_plans, max_bytes) not in ((MAX_PLANS, MAX_BYTES), (FULL_OUTBOX_PLANS, FULL_OUTBOX_BYTES)):
        raise ValueError('signal_outbox_resource_profile_invalid')
    now = clock(now_ms)
    with Path(path).open('rb') as stream:
        raw = stream.read(max_bytes+1)
    if len(raw) > max_bytes:
        raise ValueError('signal_outbox_byte_bound')
    value = json.loads(raw)
    if (not isinstance(value, dict) or value.get('schema_version') != SCHEMA
            or value.get('runtime_authority') != 'NONE'
            or value.get('execution_authority') != 'NONE'
            or value.get('orders_enabled') is not False
            or value.get('eligible_for_execution') is not False
            or value.get('membership_sha256') != membership_sha256
            or value.get('entry_policy_sha256') != entry_policy_sha256
            or value.get('snapshot_hash') != digest({k:v for k,v in value.items() if k != 'snapshot_hash'})):
        raise ValueError('signal_outbox_contract_or_seal_invalid')
    if clock(value['published_at_ms']) > now:
        raise ValueError('signal_outbox_future')
    plans = value.get('plans')
    if not isinstance(plans, list) or len(plans) > max_plans:
        raise ValueError('signal_outbox_count_bound')
    identities = set()
    for plan in plans:
        errors = validate_signal_plan(plan)
        if errors:
            raise ValueError(errors[0])
        if (plan['membership_sha256'] != membership_sha256
                or plan['entry_policy_sha256'] != entry_policy_sha256
                or plan['prepared_at_ms'] > value['published_at_ms']):
            raise ValueError('signal_outbox_plan_seal_or_clock_mismatch')
        slot = (plan['symbol'], plan['side'])
        if slot in identities:
            raise ValueError('signal_outbox_duplicate_slot')
        identities.add(slot)
    # Expired entries may remain on disk during a quiet market. Never return
    # them to a consumer, never reinterpret publish/restart time as entry time.
    return [p for p in plans if not validate_signal_plan(p, now_ms=now)]


class SignalPlanOutbox:
    def __init__(self, path, *, membership_sha256, entry_policy_sha256,
                 clock_fn=lambda: int(time.time()*1000), max_plans=MAX_PLANS, max_bytes=MAX_BYTES):
        if (max_plans, max_bytes) not in ((MAX_PLANS, MAX_BYTES), (FULL_OUTBOX_PLANS, FULL_OUTBOX_BYTES)):
            raise ValueError('signal_outbox_resource_profile_invalid')
        self.max_plans, self.max_bytes = max_plans, max_bytes
        self.path = Path(path)
        self.membership = membership_sha256
        self.policy = entry_policy_sha256
        self.clock = clock_fn

    def publish(self, new_plans):
        if not isinstance(new_plans, list) or len(new_plans) > self.max_plans:
            raise ValueError('signal_outbox_count_bound')
        now = clock(self.clock())
        previous = read_current(self.path, membership_sha256=self.membership,
            entry_policy_sha256=self.policy, now_ms=now,
            max_plans=self.max_plans, max_bytes=self.max_bytes) if self.path.exists() else []
        slots = {(p['symbol'],p['side']):p for p in previous}
        added = expired = duplicate = 0
        for plan in new_plans:
            errors = validate_signal_plan(plan)
            if errors:
                raise ValueError(errors[0])
            if plan['membership_sha256'] != self.membership or plan['entry_policy_sha256'] != self.policy:
                raise ValueError('signal_outbox_plan_seal_mismatch')
            if now < plan['prepared_at_ms']:
                raise ValueError('signal_outbox_future_plan')
            if now >= plan['expires_at_ms']:
                expired += 1
                continue
            slot = (plan['symbol'],plan['side'])
            old = slots.get(slot)
            if old:
                if old['candidate_id'] != plan['candidate_id'] or old['plan_hash'] != plan['plan_hash']:
                    raise ValueError('signal_outbox_current_identity_conflict')
                duplicate += 1
            else:
                slots[slot] = deepcopy(plan)
                added += 1
        # Disk work can wait behind audit flushes. Recheck expiry at commit,
        # not just when a plan was prepared in the asyncio task.
        committed_at = clock(self.clock())
        if committed_at < now:
            raise ValueError('signal_outbox_clock_regressed')
        plans = sorted((p for p in slots.values() if not validate_signal_plan(p, now_ms=committed_at)),
                       key=lambda p:(p['symbol'],p['side']))
        if len(plans) > self.max_plans:
            raise ValueError('signal_outbox_count_bound')
        payload = dict(schema_version=SCHEMA, published_at_ms=committed_at,
            runtime_authority='NONE', execution_authority='NONE', orders_enabled=False,
            eligible_for_execution=False, membership_sha256=self.membership,
            entry_policy_sha256=self.policy, plans=plans,
            consumer_state='V4_DISPATCH_NOT_ACTIVE', deadline_mode='ORIGINAL_CLOSE_PLUS_15S')
        payload['snapshot_hash'] = digest(payload)
        raw = encoded(payload)
        if len(raw) > self.max_bytes:
            raise ValueError('signal_outbox_byte_bound')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        pending = self.path.with_name(self.path.name+'.pending')
        with pending.open('wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending, self.path)
        if os.name != 'nt':
            descriptor = os.open(str(self.path.parent), os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        return dict(status='PUBLISHED', published_at_ms=committed_at,
            active_plan_count=len(plans), added=added, duplicate=duplicate, expired_before_write=expired,
            snapshot_hash=payload['snapshot_hash'],
            plan_ids=[p['candidate_id'] for p in plans],
            plans_added_and_still_current=sum(p['candidate_id'] in {n['candidate_id'] for n in new_plans}
                                              for p in plans))
