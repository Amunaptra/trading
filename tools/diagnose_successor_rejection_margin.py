"""Two signed Demo GETs plus one exact read-only owner; no financial writes."""
from contextlib import closing
import json,sqlite3,time
from pathlib import Path
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
root=Path('/srv/ai-server/trading')
with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    row=db.execute('SELECT payload FROM reservations WHERE candidate=?',('4912857a2e94463864a5e7430313dfbfb651db94bb1e083d9bc66beb48f38220',)).fetchone()
    if not row or len(row[0])>1048576:raise ValueError('exact_owner_required')
    owner=json.loads(row[0])
client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
with client.read_deadline(int(time.time()*1000)+5000):account=client.account()
with client.read_deadline(int(time.time()*1000)+5000):position=client.position_risk('SEIUSDT')
if not account.get('ok') or not position.get('ok'):raise ValueError('margin_get_unavailable')
values=account['data'];positions=position['data']
if not isinstance(positions,list):raise ValueError('position_rows_required')
result=dict(owner={k:owner.get(k) for k in ('leverage','initial_margin_usdt','collateral_hold_usdt','cost_allowance_usdt','entry_bound','max_notional_usdt')},
    current_account={k:values.get(k) for k in ('availableBalance','totalWalletBalance','totalMarginBalance')},
    current_symbol=[{k:p.get(k) for k in ('symbol','positionAmt','markPrice','isolatedWallet','isolatedMargin','notional','leverage')} for p in positions if p.get('symbol')=='SEIUSDT'],
    original_account_snapshot_available=False,exchange_gets=2,financial_writes=0)
print(json.dumps(result))
