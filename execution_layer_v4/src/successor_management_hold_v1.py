"""Existing reservation owner wins over legacy automatic management writers.

Not a strategy gate: a consumed, unresolved emergency claim forbids another
writer installing protection or issuing a different close for the same symbol.
Reads are bounded and read-only; no claim is reset and no order is canceled.
"""
import json
from contextlib import closing
from pathlib import Path
import sqlite3


def management_hold(settings, row, default_runtime):
    symbol=str(row.get('symbol') or '').upper()
    if not symbol:return dict(reason='management_symbol_missing',exchange_posts=0)
    runtime=Path(settings.get('runtime_dir') or default_runtime)
    path=runtime/'successor_reservations_v2.sqlite3'
    successor=(row.get('plan_meta') or {}).get('engine')=='cpc_successor_entry_v2'
    if not path.exists():
        return dict(reason='successor_owner_database_missing',exchange_posts=0) if successor else None
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)) as db:
            db.execute('PRAGMA query_only=ON')
            records=db.execute("SELECT candidate,state,payload FROM reservations WHERE symbol=? AND state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') LIMIT 3",(symbol,)).fetchall()
        if len(records)>1:return dict(reason='successor_symbol_ownership_ambiguous',exchange_posts=0)
        for candidate,state,raw in records:
            if len(raw)>262144:raise ValueError('owner_payload_bound')
            owner=json.loads(raw)
            if owner.get('symbol')!=symbol or owner.get('candidate_id')!=candidate:
                raise ValueError('owner_identity_mismatch')
            from successor_emergency_recovery_v1 import rejection_resolved
            if owner.get('emergency_exit_attempted') and not rejection_resolved(owner):
                return dict(reason='successor_emergency_owner_recovery_hold',candidate_id=candidate,
                    entry_order_id=(owner.get('entry_order') or {}).get('orderId'),
                    owner_state=state,exchange_posts=0,operator_recovery_required=True)
        if successor and not records:return dict(reason='successor_owner_missing',exchange_posts=0)
    except (sqlite3.Error,ValueError,TypeError,KeyError,OSError):
        return dict(reason='successor_owner_read_unavailable',exchange_posts=0)
    return None
