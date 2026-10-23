"""Explicit operator-approved 64 -> 63 exclusion, not universe reselection."""
import hashlib
import json

SELECTION = 'RETAIN_CAPACITY64_SURVIVORS_EXCLUDE_SETTLING_20261005'
REMOVED = '1000000BOBUSDT'


def validate_survivor63(value, parent=None):
    names = value.get('symbols', [])
    if (value.get('selection') != SELECTION or len(names) != 63
            or names != sorted(set(names)) or REMOVED in names
            or value.get('removed_symbols') != [REMOVED]
            or len(value.get('retained_symbols', [])) != 31
            or len(value.get('added_symbols', [])) != 32
            or value.get('exclusion_reason') != 'PUBLIC_MARKET_SETTLING'
            or any(value.get(k) != 'NONE' for k in ('runtime_authority', 'execution_authority'))
            or any(value.get(k) is not False for k in ('orders_enabled', 'eligible_for_execution'))):
        raise ValueError('survivor63_approved_exclusion_invalid')
    parent_hash = value.get('parent_membership_sha256', '')
    if len(parent_hash) != 64 or any(c not in '0123456789abcdef' for c in parent_hash):
        raise ValueError('survivor63_parent_seal_invalid')
    if parent is not None:
        body = {k: v for k, v in parent.items() if k != 'membership_sha256'}
        seal = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        if (seal != parent.get('membership_sha256') or parent_hash != seal
                or len(parent['symbols']) != 64
                or set(parent['symbols']) - set(names) != {REMOVED}
                or set(names) - set(parent['symbols'])
                or value['retained_symbols'] != [s for s in parent['retained_symbols'] if s != REMOVED]
                or value['added_symbols'] != parent['added_symbols']
                or value['host_weight_limit'] != parent['host_weight_limit']):
            raise ValueError('survivor63_parent_or_surviving_identity_changed')
