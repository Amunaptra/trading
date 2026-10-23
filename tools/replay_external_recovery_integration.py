"""Fresh signed Demo reads + real recovery on a disposable ENA ledger only."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

ROOT = Path('/srv/ai-server/trading')
STAGE = Path('/tmp/external_recovery_integration')
MODULES = (
    ('execution_layer_v4.src.successor_external_close_v2', 'successor_external_close_v2.py'),
    ('execution_layer_v4.src.successor_reservations_v2', 'successor_reservations_v2.py'),
    ('execution_layer_v4.successor_demo_gateway_v2', 'successor_demo_gateway_v2.py'),
    ('execution_layer_v4.src.successor_dispatch_v2', 'successor_dispatch_v2.py'),
)


def canonical_row(candidate):
    uri = 'file:' + str(ROOT / 'execution_layer_v4/runtime/successor_reservations_v2.sqlite3') + '?mode=ro'
    with sqlite3.connect(uri, uri=True) as db:
        return db.execute('SELECT state,payload FROM reservations WHERE candidate=?', (candidate,)).fetchone()


def main():
    for name, filename in MODULES:
        parent = importlib.import_module(name.rsplit('.', 1)[0])
        spec = importlib.util.spec_from_file_location(name, STAGE / filename)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        setattr(parent, name.rsplit('.', 1)[1], module)
        spec.loader.exec_module(module)
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
    before = json.loads((ROOT / 'backups/successor_ena_manual_close_20261008T223436Z/before.json').read_text())
    owner = deepcopy(before['owner'])
    candidate = owner['candidate_id']
    canonical_before = canonical_row(candidate)
    if canonical_before is None or canonical_before[0] != 'CLOSED':
        raise ValueError('exact_historical_closed_owner_required')
    gateway = DemoGateway(json.loads((ROOT / 'execution_layer_v4/config/settings.json').read_text()))
    request = gateway.client._request
    calls = []

    def read_only(method, base, path, *args, **kwargs):
        if method != 'GET' or base != 'https://demo-fapi.binance.com':
            raise ValueError('replay_strict_demo_GET_only')
        calls.append(path)
        return request(method, base, path, *args, **kwargs)

    gateway.client._request = read_only
    try:
        with tempfile.TemporaryDirectory(prefix='external-recovery-replay-') as folder:
            ledger = SuccessorReservations(Path(folder) / 'disposable.sqlite3')
            with ledger._transaction() as db:
                db.execute('INSERT INTO reservations VALUES (?,?,?,?,?,?)',
                    (candidate, before['plan_hash'], owner['symbol'], before['state'],
                     owner['expires_at_ms'], json.dumps(owner, sort_keys=True)))
            dispatcher = DemoDispatcher(ledger, gateway, Path(folder) / 'intents.jsonl', lambda: int(time.time() * 1000))
            result = dispatcher.recover(ledger.active()[0])
            if result != dict(status='CLOSED', released=True, classification='EXTERNAL_INTERVENTION'):
                raise ValueError('actual_replay_not_closed:' + json.dumps(result))
            with ledger._transaction() as db:
                state, raw = db.execute('SELECT state,payload FROM reservations WHERE candidate=?', (candidate,)).fetchone()
            saved = json.loads(raw)
            if (state != 'CLOSED' or ledger.active() or saved['intent'] != owner['intent']
                    or not saved.get('execution_incident')
                    or saved['external_closure']['strategy_evaluation_eligible'] is not False
                    or saved['external_closure']['exit_order_id'] != 520256654):
                raise ValueError('external_replay_atomic_exclusion_failed')
            # Same external exit is a no-op, never another release or rewrite.
            repeat = ledger.save_external_closure(candidate_id=candidate, evidence=dict(exit_order=saved['exit_order']))
            if repeat['released'] is not False:
                raise ValueError('external_replay_idempotence_failed')
            if canonical_row(candidate) != canonical_before:
                raise ValueError('canonical_historical_row_changed')
            proof = dict(at_utc=datetime.now(timezone.utc).isoformat(),
                evidence_type='ACTUAL_ENA_FRESH_SIGNED_READ_REAL_DISPATCHER_DISPOSABLE_LEDGER',
                result=result, repeat=repeat, external_closure=saved['external_closure'],
                exchange_gets=len(calls), exchange_paths=calls, exchange_writes=0,
                canonical_ledger_writes=0, canonical_row_unchanged=True,
                canonical_code_changed=False, disposable_ledger_only=True,
                source_hashes={filename: hashlib.sha256((STAGE / filename).read_bytes()).hexdigest()
                               for _, filename in MODULES})
            target = ROOT / 'research_lab/reports' / ('successor_external_recovery_replay_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
            target.write_text(json.dumps(proof, indent=2) + '\n')
            print(json.dumps(dict(report=str(target), **proof)), flush=True)
    finally:
        gateway.pool.shutdown(wait=True)


if __name__ == '__main__':
    main()
