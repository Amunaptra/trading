"""Bounded read-only runtime refresh, no exchange requests or service actions."""
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing
import argparse
from tools.successor_entry_cash_identity import verify as entry_cash_identity

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    if target.parent!=STAGE or target.suffix!='.json' or target.exists():
        raise ValueError('new_staged_snapshot_required')
    at=datetime.now(timezone.utc).isoformat()
    def read(path):
        if path.stat().st_size>16*1024**2:raise ValueError('snapshot_bound')
        raw=path.read_bytes()
        return json.loads(raw),hashlib.sha256(raw).hexdigest()
    baseline,pin=read(STAGE/'successor_same_asof_risk_204_20261011_v2.json')
    if pin!='c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654':raise ValueError('baseline_pin')
    prior={r['candidate'] for r in baseline['rows']}
    model,model_sha=read(ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json')
    consumer,consumer_sha=read(ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json')
    if model['parity']['ok'] is not True:raise ValueError('canonical_parity')
    selected=[r for r in model['closed_trades'] if r.get('successor_candidate_id')
        and r.get('evaluation_eligible') is True and r.get('status')=='closed']
    if len({r['successor_candidate_id'] for r in selected})!=len(selected):raise ValueError('duplicate_canonical_candidate')
    missing=prior-{r['successor_candidate_id'] for r in selected}
    if missing:raise ValueError('previous_clean_member_disappeared')
    new=[r for r in selected if r['successor_candidate_id'] not in prior]
    source=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    old={r['candidate']:r for r in baseline['rows']};changed=[]
    for r in selected:
        cid=r['successor_candidate_id']
        if cid not in old:continue
        diffs={}
        for prior_key,current_key in (('net','net_pnl_usdt'),('gross','realized_pnl_usdt'),('commission','commission_usdt')):
            if D(old[cid][prior_key])!=D(str(r[current_key])):
                diffs[current_key]=dict(previous=old[cid][prior_key],current=r[current_key])
        for key in ('symbol','side','opened_at','closed_at','plan_hash'):
            if old[cid][key]!=r[key]:diffs[key]=dict(previous=old[cid][key],current=r[key])
        if diffs:changed.append(dict(candidate=cid,changes=diffs))
    owners={};ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        for row in new:
            cid=row['successor_candidate_id']
            payload=db.execute('SELECT payload FROM reservations WHERE candidate=?',(cid,)).fetchone()
            if payload is None:raise ValueError('new_owner_missing')
            owner=json.loads(payload[0]);intent=owner['intent'];plan=intent['source_plan'];fill=owner['entry_order']
            if (plan['candidate_id']!=cid or plan['plan_hash']!=row['plan_hash']
                or plan['symbol']!=row['symbol'] or plan['side']!=row['side']
                or intent.get('fill_verified') is not True):
                raise ValueError('new_owner_fill_mismatch')
            entry_cash_identity(row,fill)
            owners[cid]=owner
    result=dict(captured_at=at,canonical_updated_at=model['updated_at'],canonical_sha256=model_sha,
        consumer_sha256=consumer_sha,canonical_parity=model['parity'],baseline_sha256=pin,
        baseline_count=len(prior),all_eligible_successor_count=len(selected),new_count=len(new),new_rows=new,
        new_owners=owners,baseline_changes=changed,
        new_net=str(sum((D(str(r['net_pnl_usdt'])) for r in new),D(0))),
        consumer_fields={k:consumer.get(k) for k in ('generated_at_ms','state','environment','orders_enabled','counters')},
        native_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        runtime_authority='NONE',exchange_requests=0,financial_writes=0,
        current_exchange_protection_verified=False)
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('new_rows','new_owners')}))

if __name__=='__main__':main()
