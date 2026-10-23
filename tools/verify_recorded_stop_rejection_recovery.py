"""Read-only acceptance of the exact known-rejected ORCA stop incident."""
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from urllib.request import urlopen


def main():
    import duckdb
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    root=Path('/srv/ai-server/trading'); runtime=root/'execution_layer_v4/runtime'
    backup=root/'backups/successor_recorded_rejection_20261007T172350Z'
    proof=json.loads((backup/'proof.json').read_text()); candidate=proof['candidate']
    with sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        state,raw=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(candidate,)).fetchone()
    owner=json.loads(raw); symbol=owner['symbol']; plan=owner['intent']['plan_hash']
    client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    account=client.demo_get('/fapi/v2/account',signed=True)
    algos=client.open_algo_orders(symbol); orders=client.open_orders(symbol)
    if not all(r.get('ok') is True for r in (account,algos,orders)):raise ValueError('exchange_reads_unavailable')
    with duckdb.connect(str(root/'data_lake/duckdb/trading_research.duckdb'),read_only=True) as db:
        rows=db.execute('SELECT payload_json FROM lake.v4_closed_trades_store WHERE plan_hash=?',(plan,)).fetchall()
    with urlopen('http://192.168.100.197:8094/api/snapshot',timeout=8) as response:
        ui=json.loads(response.read(4194305))
    uirows=[r for r in ui['closed_trades_all'] if r.get('plan_hash')==plan]
    financial=json.loads(rows[0][0]) if len(rows)==1 else {}
    checks=dict(ledger_closed=state=='CLOSED',no_pending=not owner.get('pending_stop_move'),
        durable_exact_reject=(owner.get('last_stop_move') or {}).get('request',{}).get('clientAlgoId')==proof['client_id']
            and owner['last_stop_move']['state']=='REJECTED',
        symbol_flat=all(Decimal(r['positionAmt'])==0 for r in account['data']['positions'] if r['symbol']==symbol),
        open_algos_empty=algos['data']==[],open_orders_empty=orders['data']==[],
        exactly_one_financial_row=len(rows)==1,ui_archive_exact_row=len(uirows)==1,
        net_pnl_parity=len(uirows)==1 and financial.get('net_pnl_usdt')==uirows[0].get('net_pnl_usdt'),
        incident_not_silently_promoted=financial.get('evaluation_eligible') is False)
    result=dict(passed=all(checks.values()),checks=checks,candidate=candidate,plan_hash=plan,
        financial_row=financial,ui_archive_row=uirows[0] if len(uirows)==1 else None,
        exchange_writes=0,canonical_code_changed=False,at_utc=datetime.now(timezone.utc).isoformat())
    path=root/'research_lab/reports'/('successor_recorded_rejection_recovery_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    atomic(path,result);print(json.dumps(dict(report=str(path),passed=result['passed'],checks=checks)))
    if not result['passed']:raise SystemExit(1)


if __name__=='__main__':main()
