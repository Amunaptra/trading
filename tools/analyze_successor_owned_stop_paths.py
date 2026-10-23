"""Closed-owner stop geometry, read-only SQLite; no exchange history inference."""
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import json
import sqlite3

root = Path('/srv/ai-server/trading')
cohort = json.loads((root/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json').read_text())['rows']
rows = []
with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro', uri=True)) as db:
    for row in cohort:
        saved = db.execute('SELECT state,payload FROM reservations WHERE candidate=?', (row['successor_candidate_id'],)).fetchone()
        if not saved:
            rows.append(dict(candidate=row['successor_candidate_id'], status='OWNER_MISSING'))
            continue
        owner = json.loads(saved[1])
        plan = owner.get('intent', {}).get('source_plan') or {}
        entry_order = owner.get('entry_order') or {}
        if saved[0] != 'CLOSED' or plan.get('plan_hash') != row['plan_hash']:
            rows.append(dict(candidate=row['successor_candidate_id'], status='OWNER_IDENTITY_MISMATCH'))
            continue
        entry, qty = D(str(entry_order['avgPrice'])), D(str(entry_order['executedQty']))
        original_stop = D(str(owner['original_stop_price']))
        sign = D(1 if row['side'] == 'long' else -1)
        risk = sign*(entry-original_stop)
        if risk <= 0:
            raise ValueError('original_risk_geometry_invalid')
        history = {r['algoId']: r for r in owner.get('protection_history', [])+owner.get('verified_protection', [])}
        stops = [r for r in history.values() if r.get('orderType', r.get('type')) == 'STOP_MARKET']
        metrics = []
        for leg in stops:
            price = D(str(leg['triggerPrice']))
            metrics.append(dict(algo_id=leg['algoId'], client_algo_id=leg.get('clientAlgoId'),
                stop_price=str(price), algo_status=leg.get('algoStatus'), working_type=leg.get('workingType'),
                locked_r=str(sign*(price-entry)/risk), locked_gross_usdt=str(sign*(price-entry)*qty)))
        last = owner.get('last_stop_move') or {}
        rows.append(dict(candidate=row['successor_candidate_id'], symbol=row['symbol'], side=row['side'],
            outcome=row['outcome'], net=row['net_pnl_usdt'], status='EXACT_CLOSED_OWNER',
            initial_risk_usdt=str(risk*qty), realized_net_r=str(D(row['net_pnl_usdt'])/(risk*qty)),
            stop_move_sequence=owner.get('stop_move_sequence', 0), timeframe=plan.get('timeframe'),
            stop_legs=metrics, last_stop_move={k:last.get(k) for k in ('state','claimed_at_ms','sequence','algo_id','algo_status')},
            target_legs=[{k:r.get(k) for k in ('algoId','clientAlgoId','orderType','triggerPrice','price','workingType')}
                for r in history.values() if r.get('orderType',r.get('type')) in ('TAKE_PROFIT','TAKE_PROFIT_MARKET')],
            last_stop_request_price=(last.get('request') or {}).get('triggerPrice')))
path = root/'research_lab/reports'/('successor_owned_stop_paths_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
path.write_text(json.dumps(dict(rows=rows, exchange_requests=0, financial_writes=0,
    role='EXACT_OWNER_STORED_PROTECTION_NOT_CURRENT_EXCHANGE_OR_COUNTERFACTUAL'), indent=2))
print(json.dumps(dict(report=str(path), exact=sum(r['status']=='EXACT_CLOSED_OWNER' for r in rows),
    owner_errors=[r for r in rows if r['status']!='EXACT_CLOSED_OWNER'],
    outcomes_with_moved_stop={o:sum(r.get('stop_move_sequence', 0)>0 for r in rows if r.get('outcome')==o)
        for o in ('stop','profit_lock','tp1')})))
