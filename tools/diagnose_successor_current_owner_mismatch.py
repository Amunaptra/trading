"""Bounded RO canonical-to-owner discrepancy detail, no credential output."""
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    path=ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json'
    raw=path.read_bytes()
    if len(raw)>16*1024**2:raise ValueError('read_bound')
    model=json.loads(raw)
    if not model['parity']['ok']:raise ValueError('parity')
    rows=[r for r in model['closed_trades'] if r.get('successor_candidate_id') and r.get('evaluation_eligible') is True and r.get('status')=='closed']
    mismatches=[]
    with closing(sqlite3.connect((ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        for r in rows:
            cid=r['successor_candidate_id'];saved=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(cid,)).fetchone()
            if not saved:
                mismatches.append(dict(candidate=cid,reason='owner_missing'));continue
            o=json.loads(saved[1]);p=o['intent']['source_plan'];e=o['entry_order'];diff={}
            pairs=[('candidate',cid,p.get('candidate_id')),('plan_hash',r['plan_hash'],p.get('plan_hash')),
                ('symbol',r['symbol'],p.get('symbol')),('side',r['side'],p.get('side')),
                ('quantity',str(D(str(r['qty']))),str(D(e['executedQty']))),
                ('entry_price',str(D(str(r['entry_price']))),str(D(e['avgPrice'])))]
            for key,a,b in pairs:
                different=D(a)!=D(b) if key in ('quantity','entry_price') else a!=b
                if different:diff[key]=dict(canonical=a,owner=b)
            if o['intent'].get('fill_verified') is not True:diff['fill_verified']=o['intent'].get('fill_verified')
            if diff:
                mismatches.append(dict(candidate=cid,symbol=r['symbol'],side=r['side'],opened_at=r['opened_at'],closed_at=r['closed_at'],
                    outcome=r['outcome'],ledger_state=saved[0],diff=diff,
                    canonical={k:r.get(k) for k in ('qty','entry_price','realized_pnl_usdt','commission_usdt','net_pnl_usdt','source','engine','evaluation_eligible','evaluation_exclusion_reason','closure_id')},
                    entry={k:e.get(k) for k in ('orderId','clientOrderId','executedQty','avgPrice','cumQuote','updateTime','status')},
                    exit_progress=o.get('exit_progress'),allocation={k:o.get(k) for k in ('status','symbol','side','verified_protection','entry_bound')}))
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),canonical_updated_at=model['updated_at'],
        canonical_sha256=hashlib.sha256(raw).hexdigest(),eligible_count=len(rows),mismatches=mismatches,
        runtime_authority='NONE',exchange_requests=0,financial_writes=0)
    output=STAGE/'successor_current_owner_mismatch_20261012_v1.json'
    with output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(eligible_count=len(rows),mismatches=[{k:v for k,v in m.items() if k not in ('exit_progress','allocation')} for m in mismatches])))


if __name__=='__main__':main()
