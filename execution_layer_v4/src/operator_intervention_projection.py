"""Bounded operator notes enrich display only; never rewrite financial history."""
import json
from datetime import datetime

IDENTITY = ('id', 'symbol', 'side', 'plan_hash', 'opened_at', 'closed_at')
ACTIONS = frozenset(('MANUAL_CLOSE', 'MANUAL_STOP_CHANGE'))


def load_notes(root):
    path = root / 'execution_layer_v4/config/operator_interventions_v1.json'
    if not path.exists():
        return {}, 'ABSENT'
    try:
        with path.open('rb') as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError('notes_too_large')
        document = json.loads(raw)
        notes = document['notes']
        if document.get('schema_version') != 'OperatorInterventionsV1' or not isinstance(notes, list) or len(notes) > 128:
            raise ValueError('invalid_notes_contract')
        index = {}
        for note in notes:
            if not isinstance(note, dict) or any(not isinstance(note.get(k), str) or not note[k] for k in IDENTITY):
                raise ValueError('complete_identity_required')
            if note.get('action') not in ACTIONS or note.get('confirmed_by') != 'HUMAN_OPERATOR':
                raise ValueError('human_confirmation_required')
            when = datetime.fromisoformat(note['confirmed_at'].replace('Z', '+00:00'))
            if when.tzinfo is None or not isinstance(note.get('confirmation_reference'), str) or not note['confirmation_reference']:
                raise ValueError('confirmation_evidence_required')
            if note['id'] in index:
                raise ValueError('duplicate_trade_note')
            index[note['id']] = note
        return index, 'VALIDATED'
    except (OSError, ValueError, TypeError, KeyError):
        # Bad display metadata must not interrupt close synchronization.
        return {}, 'INVALID_NOT_APPLIED'


def project(row, notes):
    out = dict(row)
    note = notes.get(row.get('id'))
    if not note or any(row.get(k) != note[k] for k in IDENTITY):
        return out
    if row.get('status') != 'closed' or row.get('evaluation_eligible') is not False:
        return out  # Never requalify a natural trade or conceal an eligible loss.
    out['operator_intervention'] = {
        k: note[k] for k in ('action', 'confirmed_by', 'confirmed_at', 'confirmation_reference')
    }
    out['operator_intervention']['strategy_evaluation_eligible'] = False
    return out
