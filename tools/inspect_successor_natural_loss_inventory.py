"""Bounded read-only natural cohort inventory, no exchange requests."""
import json,sqlite3
from contextlib import closing
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from statistics import median
root=Path('/srv/ai-server/trading')
path=root/'research_lab/reports/v4_closed_trades_db_read_model.json'
with path.open('rb') as f:raw=f.read(8388609)
if len(raw)>8388608:raise ValueError('model_bound')
model=json.loads(raw)
rows=[r for r in model['closed_trades'] if r.get('engine')=='cpc_successor_entry_v2' and r.get('evaluation_eligible') is True]
fields=('symbol','side','plan_hash','successor_candidate_id','opened_at','closed_at','entry_price','exit_price','qty',
    'outcome','outcome_source','realized_pnl_usdt','commission_usdt','net_pnl_usdt','realized_r','slippage_pct',
    'stop','tp1','evaluation_eligible','evaluation_reason','engine','reason','exit_order_id')
selected=[]
with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    for row in rows[:100]:
        item={k:row.get(k) for k in fields}
        owner=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(row.get('successor_candidate_id'),)).fetchone()
        if owner:
            payload=json.loads(owner[1]);intent=payload.get('intent') or {};plan=intent.get('source_plan') or {}
            item.update(owner_state=owner[0],owner_keys=sorted(payload),source_plan_keys=sorted(plan),
                plan_geometry={k:plan.get(k) for k in ('entry','original_entry','stop','tp1','tp2','candidate_id','signal_at','created_at','timeframe','entry_route','setup_type','reason')},
                intent_created_at=intent.get('created_at'),entry_order={k:(payload.get('entry_order') or {}).get(k) for k in ('orderId','avgPrice','executedQty','updateTime')})
            signal=payload.get('signal_plan') or {}
            item['signal_plan']=signal
        selected.append(item)
report=dict(updated_at=model.get('updated_at'),parity=model.get('parity'),natural_count=len(rows),
    outcomes=dict(Counter(r.get('outcome') for r in rows)),rows=selected,exchange_requests=0,financial_writes=0)
artifact=root/'research_lab/reports'/('successor_natural_loss_inventory_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
artifact.write_text(json.dumps(report,indent=2))
summary=[]
groups={}
for r in selected:
    p=r.get('plan_geometry') or {}
    if p.get('entry') is None or p.get('stop') is None:continue
    risk=abs(Decimal(p['entry'])-Decimal(p['stop']))*Decimal(r['qty'])
    r['initial_risk_usdt']=str(risk)
    r['net_r']=str(Decimal(r['net_pnl_usdt'])/risk) if risk else None
    groups.setdefault(r['outcome'],[]).append(r)
group_stats=[]
for outcome,subset in groups.items():
    risks=[Decimal(r['initial_risk_usdt']) for r in subset]
    group_stats.append(dict(outcome=outcome,count=len(subset),total_net=str(sum((Decimal(r['net_pnl_usdt']) for r in subset),Decimal(0))),
        median_risk=str(median(risks)),max_risk=str(max(risks)),sum_net_r=str(sum((Decimal(r['net_r']) for r in subset if r['net_r'] is not None),Decimal(0)))))
for side in ('long','short'):
    subset=[r for r in rows if r['side']==side]
    summary.append(dict(side=side,count=len(subset),outcomes=dict(Counter(r['outcome'] for r in subset)),
        net=str(sum((Decimal(r['net_pnl_usdt']) for r in subset),Decimal(0)))))
print(json.dumps(dict(report=str(artifact),natural_count=len(rows),summary=summary,
    group_stats=group_stats,
    latest=[{k:r.get(k) for k in ('symbol','side','opened_at','closed_at','outcome','net_pnl_usdt','commission_usdt','realized_r')} for r in selected[:12]],
    signal_plan_example=selected[2].get('signal_plan') if len(selected)>2 else None,
    exchange_requests=0,financial_writes=0)))
