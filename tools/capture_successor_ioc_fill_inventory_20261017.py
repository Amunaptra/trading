"""Read-only bounded ledger inventory; no gateway imports or exchange requests."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT = Path('/mnt/SlotEng/Project/trading')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.parent != Path('/tmp') or args.output.exists():
        raise ValueError('new_tmp_output_required')
    path = ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    started = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        columns = [r[1] for r in db.execute('PRAGMA table_info(reservations)')]
        if columns != ['candidate','plan_hash','symbol','state','expires','payload']:
            raise ValueError('ledger_shape')
        states = dict(db.execute('SELECT state,COUNT(*) FROM reservations GROUP BY state'))
        if sum(states.values()) > 10000 or states.get('TERMINAL_ZERO_FILL', 0) > 1000:
            raise ValueError('inventory_bound')
        rows = []
        for candidate, plan_hash, symbol, payload in db.execute(
                "SELECT candidate,plan_hash,symbol,payload FROM reservations WHERE state='TERMINAL_ZERO_FILL'"):
            if len(payload.encode()) > 1024*1024:
                raise ValueError('owner_bound')
            owner = json.loads(payload)
            request = owner['binding']['entry_request']
            if request['symbol'] != symbol or request.get('type') != 'LIMIT' or request.get('timeInForce') != 'IOC':
                raise ValueError('zero_fill_ioc_identity')
            rows.append(dict(candidate=candidate, plan_hash=plan_hash, symbol=symbol,
                state='TERMINAL_ZERO_FILL', source_plan=owner.get('signal_plan'),
                binding=owner['binding'], entry_order=owner.get('entry_order'),
                stored_owner_sha256=hashlib.sha256(payload.encode()).hexdigest(),
                stored_owner_keys=sorted(owner)))
        db.rollback()
    result = dict(
        captured_at=started, source='MODE_RO_QUERY_ONLY_LEDGER_TRANSACTION',
        database_population='ALL_CURRENT_LEDGER_OWNERS_NOT_CLEAN_CLOSURE_COHORT',
        state_counts=states, zero_fill_count=len(rows), zero_fill_rows=rows,
        stored_zero_fill_order_count=sum(r['entry_order'] is not None for r in rows),
        exchange_requests=0, financial_writes=0, runtime_changes=0,
        current_authenticated_exchange_audit=False,
    )
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False, indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='zero_fill_rows'}, sort_keys=True))


if __name__ == '__main__':
    main()
