"""Deterministic exchange-safe identities; symbols themselves remain unchanged."""
import hashlib
import re

_VALID = re.compile(r'^[.A-Za-z0-9_:/-]{1,36}$')


def protection_client_id(prefix: str, symbol: str, suffix: str) -> str:
    legacy = f'{prefix}_{symbol}_{suffix}'
    if _VALID.fullmatch(legacy):
        return legacy  # Existing accepted ASCII orders retain exact identities.
    token = 'u' + hashlib.sha256(str(symbol).encode('utf-8')).hexdigest()[:10]
    safe = f'{prefix}_{token}_{suffix}'
    if _VALID.fullmatch(safe):
        return safe
    # Also bound custom prefixes/suffixes. Never truncate an ownership hash.
    return 'v4id_' + hashlib.sha256(legacy.encode('utf-8')).hexdigest()[:30]
