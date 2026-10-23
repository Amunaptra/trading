"""Cold close projection only: financial history is never deleted or relabelled.

The UI reads these bounded annotations, not the reservation database. Entry
time (not exit time) establishes the clean evaluation boundary. Both profitable
and losing execution incidents are excluded; their actual PnL remains intact.
"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


def entry_ms(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            return None
        return int(parsed.timestamp() * 1000)
    except (ValueError, TypeError, OverflowError):
        return None


def load_policy(root):
    path = root / 'execution_layer_v4/config/successor_evaluation_v2.json'
    if not path.exists():
        return None  # Legacy/test roots keep their established reporting scope.
    policy = json.loads(path.read_text())
    if (policy.get('schema_version') != 'SuccessorEvaluationV2'
            or not isinstance(policy.get('evaluation_id'), str)
            or type(policy.get('entries_from_ms')) is not int
            or policy['entries_from_ms'] <= 0):
        raise ValueError('invalid_successor_evaluation_policy')
    return policy


def classify(row, policy, reservation=None, evidence_error=None):
    """No exchange writes, capital changes, or strategy decisions."""
    out = dict(row)
    if row.get('reporting_cohort_id') != 'cpc_successor_v1':
        reason = 'OTHER_COHORT_OR_SYNTHETIC'
    elif row.get('plan_hash') in policy.get('incident_plan_hashes', []):
        reason = 'EXECUTION_INCIDENT'
    elif entry_ms(row.get('opened_at')) is None:
        reason = 'ENTRY_TIME_UNVERIFIED'
    elif entry_ms(row['opened_at']) < policy['entries_from_ms']:
        reason = 'PRE_CLEAN_START'
    elif evidence_error or not reservation:
        reason = 'EXECUTION_EVIDENCE_UNAVAILABLE'
    elif reservation.get('intent', {}).get('plan_hash') != row.get('plan_hash'):
        reason = 'EXECUTION_IDENTITY_MISMATCH'
    elif reservation.get('signal_plan', {}).get('synthetic_test'):
        reason = 'SYNTHETIC_TEST'
    elif (reservation.get('execution_incident') or reservation.get('recovery_failure')
          or reservation.get('emergency_exit_attempted')):
        reason = 'EXECUTION_INCIDENT'
    elif not reservation.get('verified_protection'):
        reason = 'PROTECTION_UNVERIFIED'
    else:
        reason = 'NATURAL_PROTECTED'
    out.update(evaluation_id=policy['evaluation_id'],
               evaluation_eligible=reason == 'NATURAL_PROTECTED',
               evaluation_reason=reason)
    return out


def annotate_closes(root, rows):
    policy = load_policy(root)
    if policy is None:
        return rows
    database = root / 'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    result = []
    try:
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
            # PRIMARY KEY exact lookups only; no history scan or hot-path IO.
            for row in rows:
                candidate = row.get('successor_candidate_id')
                record = db.execute('SELECT payload FROM reservations WHERE candidate=?',
                                    (candidate,)).fetchone() if candidate else None
                result.append(classify(row, policy, json.loads(record[0]) if record else None))
    except (sqlite3.Error, OSError, ValueError):
        return [classify(row, policy, evidence_error=True) for row in rows]
    return result
