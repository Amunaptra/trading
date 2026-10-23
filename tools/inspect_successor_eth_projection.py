"""Read-only bounded intent/window diagnosis; no exchange writes."""
import json, sys
from pathlib import Path
root = Path('/srv/ai-server/trading')
sys.path.insert(0, str(root))
from execution_layer_v4 import sync_closed_trades_once as sync
runtime = root/'execution_layer_v4/runtime'
settings = sync.read_json(root/'execution_layer_v4/config/settings.json', {})
intents = sync.read_jsonl_tail(Path(settings.get('order_intents_path') or runtime/'order_intents.jsonl'), limit=int(settings.get('closed_sync_intent_limit',300)))
intents.extend(sync.load_cpc_runtime_intents(root))
bounds = sync.next_intent_bounds(intents)
target='ea23a4a9a206cda1b75392f20b6a21d016320d89ab3d65ff14a577309675e890'
rows=[]
for idx,row in enumerate(intents):
    if row.get('symbol')=='ETHUSDT':
        rows.append(dict(index=idx, plan_hash=sync.plan_hash(row), created_at=row.get('created_at'), created_ms=sync.parse_ms(row.get('created_at')), next_intent_ms=bounds.get(idx), engine=row.get('engine'), side=row.get('side'), target=sync.plan_hash(row)==target))
client=sync.BinanceClient(settings)
response=client.user_trades('ETHUSDT',100)
trades=response.get('data') or [] if response.get('ok') else []
selected=[{k:t.get(k) for k in ('id','orderId','time','side','qty','price','realizedPnl','commission','commissionAsset')} for t in trades if str(t.get('orderId')) in ('16818405835','16818405902')]
order=client.signed_get('/fapi/v1/order', {'symbol':'ETHUSDT','orderId':16818405902})
order_data=order.get('data') if isinstance(order.get('data'),dict) else {}
exact=client.signed_get('/fapi/v1/userTrades', {'symbol':'ETHUSDT','orderId':16818405902,'limit':100})
exact_data=exact.get('data') if isinstance(exact.get('data'),list) else []
print(json.dumps(dict(intents_count=len(intents),eth_intents=rows,trade_read_ok=response.get('ok'),trade_count=len(trades),trade_time_min=min([sync.trade_time(t) for t in trades],default=None),exact_fills=selected,exit_order_ok=order.get('ok'),exit_order={k:order_data.get(k) for k in ('orderId','clientOrderId','symbol','status','side','type','executedQty','avgPrice','reduceOnly','updateTime')},exact_exit_read_ok=exact.get('ok'),exact_exit_fills=[{k:t.get(k) for k in ('id','orderId','time','side','qty','price','realizedPnl','commission','commissionAsset')} for t in exact_data],exchange_gets=3,financial_writes=0)))
