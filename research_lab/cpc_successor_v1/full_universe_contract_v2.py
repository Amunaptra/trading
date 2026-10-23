"""Sealed full Public universe scope, not a history/liquidity shortlist.

Membership is durable; current delistings are per-symbol runtime exclusions.
New members require a newly prepared and consistently deployed scope seal.
"""
import hashlib
import json

from .public_5m_feed_v2 import _identity
from research_lab.alpha_program_v1.shared_public_protocol import normalize_exchange_info

FULL_SCHEMA = 'CPCSuccessorCoverageMembershipV2FullUniverse'
FULL_SELECTION = 'ALL_CURRENT_PUBLIC_TRADING_USDT_PERPETUAL'
MAX_SYMBOLS = 1024
FULL_OUTBOX_PLANS = 2 * MAX_SYMBOLS
FULL_OUTBOX_BYTES = 8388608
FULL_STATUS_BYTES = 8388608


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def validate_full_universe(manifest):
    if (not isinstance(manifest, dict) or manifest.get('schema_version') != FULL_SCHEMA
            or manifest.get('selection') != FULL_SELECTION
            or any(manifest.get(k) != 'NONE' for k in ('runtime_authority', 'execution_authority'))
            or any(manifest.get(k) is not False for k in ('orders_enabled', 'eligible_for_execution'))
            or manifest.get('membership_sha256') != digest({k:v for k,v in manifest.items()
                                                           if k != 'membership_sha256'})):
        raise ValueError('full_universe_membership_seal_or_authority_invalid')
    names = manifest.get('symbols')
    if (not isinstance(names, (list, tuple)) or not 1 <= len(names) <= MAX_SYMBOLS
            or list(names) != sorted(set(names))):
        raise ValueError('full_universe_membership_identity_invalid')
    for name in names:
        _identity(name)
    if (list(manifest.get('retained_symbols', [])) != []
            or list(manifest.get('added_symbols', [])) != list(names)
            or type(manifest.get('host_weight_limit')) is not int or manifest['host_weight_limit'] <= 0
            or any(type(manifest.get(k)) is not int or manifest[k] <= 0
                   for k in ('source_received_at_ms', 'selected_at_ms'))
            or manifest['source_received_at_ms'] > manifest['selected_at_ms']):
        raise ValueError('full_universe_membership_metadata_invalid')
    demo = manifest.get('demo_compatible_symbols')
    if demo is not None and (not isinstance(demo, list) or demo != sorted(set(demo))
                             or not set(demo).issubset(names)):
        raise ValueError('full_universe_demo_membership_invalid')
    return tuple(names)


def current_public_universe(universe, at_ms):
    if (not isinstance(universe, dict) or universe.get('schema_version') != 'SharedPublicUniverseV1'
            or universe.get('market_environment') != 'binance_usdm_public'
            or type(universe.get('received_at_ms')) is not int
            or not 0 <= at_ms-universe['received_at_ms'] <= 86400000):
        raise ValueError('full_universe_current_public_invalid_or_stale')
    names = universe.get('symbols')
    if not isinstance(names, list) or not 1 <= len(names) <= MAX_SYMBOLS or names != sorted(set(names)):
        raise ValueError('full_universe_current_public_identity_invalid')
    for name in names:
        _identity(name)
    raw = universe.get('raw_payload', {})
    # Canonical store already filters trading perpetual contracts. When raw
    # exchange metadata is present, verify that exact set independently too.
    if isinstance(raw.get('symbols'), list):
        canonical = normalize_exchange_info(raw,
            requested_at_ms=universe.get('requested_at_ms', universe['received_at_ms']),
            received_at_ms=universe['received_at_ms'])
        exclusions = universe.get('stable_base_exclusions', [])
        if (not isinstance(exclusions, list) or exclusions != sorted(set(exclusions))
                or any(not isinstance(s, str) or not s.isalnum() or s != s.upper() for s in exclusions)):
            raise ValueError('full_universe_declared_stable_exclusions_invalid')
        eligible = [s for s in canonical['symbols'] if s[:-4] not in exclusions]
        if names != eligible:
            raise ValueError('full_universe_not_exact_public_trading_contracts')
    limits = [r['limit'] for r in raw.get('rateLimits', [])
              if r.get('rateLimitType') == 'REQUEST_WEIGHT' and r.get('interval') == 'MINUTE'
              and r.get('intervalNum') == 1 and type(r.get('limit')) is int and r['limit'] > 0]
    if len(limits) != 1:
        raise ValueError('full_universe_host_weight_limit_unknown')
    return tuple(names), limits[0]


def full_universe_membership(universe, at_ms, *, max_symbols=MAX_SYMBOLS):
    names, limit = current_public_universe(universe, at_ms)
    if type(max_symbols) is not int or not len(names) <= max_symbols <= MAX_SYMBOLS:
        raise ValueError('full_universe_capacity_bound')
    value = dict(schema_version=FULL_SCHEMA, selection=FULL_SELECTION, symbols=list(names),
                 retained_symbols=[], added_symbols=list(names),
                 source_received_at_ms=universe['received_at_ms'], selected_at_ms=at_ms,
                 universe_sha256=hashlib.sha256(json.dumps(list(names)).encode()).hexdigest(),
                 host_weight_limit=limit, runtime_authority='NONE', execution_authority='NONE',
                 eligible_for_execution=False, orders_enabled=False)
    value['membership_sha256'] = digest(value)
    validate_full_universe(value)
    return value
