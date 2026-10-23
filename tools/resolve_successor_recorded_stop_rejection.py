"""One-time cold recovery from an exact durable reject, NEVER from NOT_FOUND.

No execution source change or exchange write. Caller holds existing V4 lock.
Only a flat Demo symbol is eligible; normal consumer owns close reconciliation.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

from execution_layer_v4.src import successor_stop_moves_v2 as moves


def validate_event(event, pending):
    params = dict(event.get('params') or {})
    if params.pop('algoType', None) != 'CONDITIONAL': raise ValueError('journal_algo_type_invalid')
    if (event.get('schema_version') != 'execution_v4_exchange_write_event_v1'
            or event.get('producer') != 'execution_layer_v4/src/binance_client.py'
            or event.get('source_layer') != 'execution_layer_v4'
            or event.get('method') != 'POST' or event.get('path') != '/fapi/v1/algoOrder'
            or params != pending['request']
            or type(event.get('created_at_ms')) is not int
            or not pending['claimed_at_ms'] <= event['created_at_ms'] <= pending['claimed_at_ms']+60000):
        raise ValueError('journal_exact_pending_identity_required')
    response = dict(ok=event.get('ok'), http_status=event.get('http_status'),
                    error=event.get('error'), data=event.get('response_data'))
    if not moves.definite_rejection(response): raise ValueError('journal_definitive_rejection_required')
    return response


def find_event(path, pending):
    # One-time cold tool only, never a live-history input or polling loop.
    if path.stat().st_size > 64*1024*1024: raise ValueError('journal_scan_bound_exceeded')
    cid = pending['request']['clientAlgoId'].encode()
    matches = []
    with path.open('rb') as stream:
        while True:
            offset = stream.tell(); line = stream.readline(1048577)
            if not line: break
            if len(line) > 1048576: raise ValueError('journal_line_bound_exceeded')
            if cid in line:
                event = json.loads(line)
                if (event.get('params') or {}).get('clientAlgoId') == cid.decode():
                    matches.append(dict(event=event, offset=offset, length=len(line),
                        sha256=hashlib.sha256(line).hexdigest()))
    if len(matches) != 1: raise ValueError('exact_single_stop_post_event_required')
    validate_event(matches[0]['event'], pending)
    return matches[0]


def repair(ledger, *, identity, pending, event, client):
    response = validate_event(event, pending)
    account = client.demo_get('/fapi/v2/account', signed=True)
    if account.get('ok') is not True or not isinstance(account.get('data', {}).get('positions'), list):
        raise ValueError('authenticated_demo_flatness_required')
    symbol = pending['request']['symbol']
    for row in account['data']['positions']:
        if row.get('symbol') == symbol and moves.number(row['positionAmt']) != 0:
            raise ValueError('recorded_rejection_repair_flat_symbol_only')
    lookup = client.demo_get('/fapi/v1/algoOrder', {'clientAlgoId': pending['request']['clientAlgoId']}, signed=True)
    if (lookup.get('ok') is not False or lookup.get('http_status') != 400
            or not isinstance(lookup.get('error'), dict) or lookup['error'].get('code') != -2013):
        raise ValueError('recorded_rejection_contradicted_or_lookup_unavailable')
    # The durable direct POST rejection proves non-creation. This GET does not.
    return moves.record_rejection(ledger, **identity, pending=pending, response=response)


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    root = Path('/srv/ai-server/trading')
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', required=True); parser.add_argument('--client-id', required=True)
    parser.add_argument('--apply', action='store_true'); args = parser.parse_args()
    path = root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    if not path.is_file(): raise ValueError('existing_canonical_ledger_required')
    ledger = SuccessorReservations(path)
    rows = [r for r in ledger.active() if r['candidate_id'] == args.candidate]
    if len(rows) != 1: raise ValueError('exact_active_owner_required')
    before = rows[0]; pending = moves.validate_pending(before, before['pending_stop_move'])
    if pending['request']['clientAlgoId'] != args.client_id: raise ValueError('expected_cid_changed')
    journal = root/'execution_layer_v4/runtime/exchange_write_events.jsonl'
    evidence = find_event(journal, pending)
    if not args.apply:
        print(json.dumps(dict(valid_direct_rejection=True, candidate=args.candidate,
                              client_id=args.client_id, journal_line_sha256=evidence['sha256'], changed=False)))
        return
    class ReadOnlyDemo(DemoTransport):
        def _request(self, method, *a, **kw):
            if method.upper() != 'GET': raise RuntimeError('repair_exchange_writes_forbidden')
            return super()._request(method, *a, **kw)
    settings = json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    client = ReadOnlyDemo(settings)
    with maintenance_lock():
        current = next((r for r in ledger.active() if r['candidate_id'] == args.candidate), None)
        if current != before: raise ValueError('owner_changed_since_cold_scan')
        with journal.open('rb') as stream:
            stream.seek(evidence['offset']); line = stream.read(evidence['length'])
        if hashlib.sha256(line).hexdigest() != evidence['sha256']: raise ValueError('journal_record_changed')
        backup = root/'backups'/('successor_recorded_rejection_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        with sqlite3.connect('file:'+path.as_posix()+'?mode=ro', uri=True) as source:
            with sqlite3.connect(backup/'reservations_evidence.sqlite3') as dest: source.backup(dest)
        atomic(backup/'before.json', before); atomic(backup/'journal-evidence.json', evidence)
        result = repair(ledger, identity=dict(candidate_id=args.candidate, entry_order_id=pending['entry_order_id']),
                        pending=pending, event=evidence['event'], client=client)
        after = next(r for r in ledger.active() if r['candidate_id'] == args.candidate)
        for key in ('intent', 'binding', 'verified_protection', 'protection_history', 'entry_order'):
            if after.get(key) != before.get(key): raise ValueError('immutable_owner_drift')
        proof = dict(passed=True, backup=str(backup), candidate=args.candidate, client_id=args.client_id,
            rejection=result, exchange_writes=0, pending_cleared_from_direct_post_rejection=True,
            original_geometry_preserved=True, ledger_restored=False, next_step='NORMAL_CONSUMER_CLOSE_RECONCILIATION')
        atomic(backup/'proof.json', proof)
    print(json.dumps(proof))


if __name__ == '__main__': main()
