"""Bounded read-only inventory of persisted partial exits, not live acceptance."""
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3


def main():
    root = Path('/srv/ai-server/trading')
    path = root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect('file:'+str(path)+'?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        sizes = db.execute('SELECT count(*), coalesce(sum(length(payload)),0) FROM reservations').fetchone()
        if sizes[0] > 1024 or sizes[1] > 16*1024*1024:
            raise ValueError('archive_inventory_bound_exceeded')
        rows = db.execute('SELECT payload FROM reservations').fetchall()
    witnesses = []
    for raw, in rows:
        row = json.loads(raw)
        entry = row.get('entry_order') or {}
        quantity = Decimal(str(entry.get('executedQty', '0')))
        if quantity <= 0:
            continue
        exits = row.get('exit_orders') or (row.get('exit_progress') or {}).get('exit_orders') or []
        if not exits and row.get('exit_order'):
            exits = [row['exit_order']]
        partials = [order for order in exits
                    if 0 < Decimal(str(order.get('executedQty', '0'))) < quantity]
        if not partials:
            continue
        witnesses.append(dict(candidate_id=row.get('candidate_id'), symbol=row.get('symbol'),
            state=row.get('state'), synthetic_test=(row.get('signal_plan') or {}).get('synthetic_test', False),
            entry_order_id=entry.get('orderId'), original_quantity=str(quantity),
            exit_orders=[{k: order.get(k) for k in
                ('orderId', 'symbol', 'side', 'positionSide', 'type', 'status', 'reduceOnly',
                 'origQty', 'executedQty', 'updateTime')} for order in exits],
            durable_protection_ids=[order.get('algoId') for order in
                row.get('protection_history', [])+row.get('verified_protection', [])]))
    proof = dict(evidence_tier='ARCHIVED_PERSISTED_ORDER_EVIDENCE',
                 exchange_requests=0, financial_writes=0, rows_inspected=len(rows),
                 witnesses=witnesses, actual_partial_exit_acceptance=False,
                 explanation='Requires fresh exact Algo-to-child signed reads and quantity conservation.')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report = root/'research_lab/reports'/('successor_archived_partial_exits_'+stamp+'.json')
    with report.open('x') as stream:
        json.dump(proof, stream, indent=2)
    print(json.dumps(dict(report=str(report), rows_inspected=len(rows), witnesses=len(witnesses))))


if __name__ == '__main__':
    main()
