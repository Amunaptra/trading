"""Scoped read-only reservation snapshot and sealed native source linkage."""
import argparse,hashlib,json,sqlite3,time
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path
from research_lab.cpc_successor_v1.signal_plan_v2 import validate_signal_plan,digest

INV='de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c'
ROLES='1e72df4afeb8daf7da6dfc89b3e11bc32aabd5a586c1297a594022f2e4112741'

def capture(root,controls):
    path=root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3';ids=[c['candidate_id'] for c in controls]
    if len(ids)!=394 or len(set(ids))!=394:raise ValueError('original394_unique_required')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        if db.execute('PRAGMA user_version').fetchone()[0]!=2:raise ValueError('reservation_schema')
        if [r[1] for r in db.execute('PRAGMA table_info(reservations)')]!=['candidate','plan_hash','symbol','state','expires','payload']:raise ValueError('reservation_columns')
        rows=db.execute('SELECT candidate,plan_hash,symbol,state,expires,payload FROM reservations WHERE candidate IN ('+','.join('?' for _ in ids)+')',ids).fetchall()
        snapshot=dict(captured_at_ms=int(time.time()*1000),database=str(path),database_role='CURRENT_READ_ONLY_QUERY_NOT_ARCHIVE_HEAD_STATE',rows=[])
        for values in rows:
            row=dict(zip(('candidate','plan_hash','symbol','state','expires','payload'),values))
            if len(row['payload'].encode())>262144:raise ValueError('owner_payload_bound')
            row['payload']=json.loads(row['payload']);snapshot['rows'].append(row)
        db.rollback()
    model=root/'research_lab/reports/v4_closed_trades_db_read_model.json'
    with model.open('rb') as f:raw=f.read(8388609)
    if len(raw)>8388608:raise ValueError('canonical_model_bound')
    data=json.loads(raw)
    snapshot['canonical_model']=dict(sha256=hashlib.sha256(raw).hexdigest(),updated_at=data.get('updated_at'),parity=data.get('parity'),
        rows=[r for r in data['closed_trades'] if r.get('successor_candidate_id') in set(ids)])
    return snapshot

def inspect(c,owner):
    if owner is None:return dict(quality='NO_DURABLE_RESERVATION_OBSERVED',state=None)
    try:
        p=owner['payload'];plan=p['signal_plan'];source=c['result']
        errors=validate_signal_plan(plan)
        if errors:raise ValueError(errors[0])
        if (owner['candidate'],owner['symbol'],owner['plan_hash'])!=(plan['candidate_id'],plan['symbol'],plan['plan_hash']):raise ValueError('ledger_plan_identity')
        if (plan['candidate_id'],plan['symbol'],plan['side'],plan['close_time'])!=(c['candidate_id'],c['symbol'],c['side'],c['close_time']):raise ValueError('original_source_identity')
        if (plan['membership_sha256'],plan['entry_policy_sha256'])!=(c['versions']['membership_sha256'],c['versions']['entry_policy_sha256']):raise ValueError('original_versions')
        for field in ('stop_price','target_price','frozen_breakout_level'):
            if D(str(plan[field]))!=D(str(source[field])):raise ValueError('original_fixed_geometry_'+field)
        joins=[m['join'] for m in c['market_results'] if m.get('join') is not None and m['join'].get('evidence_id')==plan['join_evidence_id']]
        if len(joins)!=1:raise ValueError('exact_archived_join_identity')
        binding=p['binding']
        if binding['binding_hash']!=digest({k:v for k,v in binding.items() if k!='binding_hash'}) or binding['signal_plan_hash']!=plan['plan_hash']:raise ValueError('binding_seal')
        intent=p.get('intent');order=p.get('entry_order');filled=False
        if intent is not None:
            sp=intent['source_plan']
            if intent['plan_hash']!=plan['plan_hash'] or intent['successor_signal_plan']!=plan or sp['candidate_id']!=plan['candidate_id'] or sp['plan_hash']!=plan['plan_hash']:raise ValueError('intent_identity')
            if D(str(sp['initial_stop']))!=D(str(plan['stop_price'])) or D(str(sp['tp1']))!=D(str(plan['target_price'])):raise ValueError('intent_fixed_geometry')
            if not order or str(order['orderId'])!=str(intent['entry_order_id']) or order['clientOrderId']!=intent['client_order_id']:raise ValueError('entry_order_identity')
            filled=intent.get('fill_verified') is True and D(str(order.get('executedQty',0)))>0
        return dict(quality='SEALED_SOURCE_PLAN_OWNER_MATCH',state=owner['state'],plan_hash=plan['plan_hash'],join_evidence_id=plan['join_evidence_id'],
            recorded_fill_verified=filled,entry_order_status=(order or {}).get('status'),
            original_public_reference=str(source['signal_reference']),joined_public_reference=plan['entry_reference'],
            reserved_at_ms=p.get('reserved_at_ms'),submitted_at_ms=p.get('submitted_at_ms'))
    except (ValueError,KeyError,TypeError,ArithmeticError) as e:return dict(quality='UNKNOWN_OR_IDENTITY_MISMATCH',state=owner.get('state'),reason=str(e))

def analyze(controls,snapshot,actual_ids):
    owners={r['candidate']:r for r in snapshot['rows']}
    if len(owners)!=len(snapshot['rows']):raise ValueError('duplicate_owner')
    models={}
    for r in snapshot['canonical_model']['rows']:models.setdefault(r['successor_candidate_id'],[]).append(r)
    rows=[]
    for c in controls:
        cid=c['candidate_id'];facts=inspect(c,owners.get(cid))
        for closed in models.get(cid,[]):
            if cid not in owners or (closed.get('plan_hash'),closed.get('symbol'),closed.get('side'),closed.get('engine'))!=(owners[cid]['plan_hash'],c['symbol'],c['side'],'cpc_successor_entry_v2'):
                raise ValueError('canonical_owner_identity_mismatch')
        rows.append(dict(candidate=cid,symbol=c['symbol'],side=c['side'],route=c['result']['route'],original170_member=cid in actual_ids,
            ownership=facts,canonical_closures=models.get(cid,[])))
    groups=[]
    for member,quality,state in sorted({(r['original170_member'],r['ownership']['quality'],r['ownership'].get('state') or 'NONE') for r in rows}):
        sub=[r for r in rows if (r['original170_member'],r['ownership']['quality'],r['ownership'].get('state') or 'NONE')==(member,quality,state)]
        groups.append(dict(original170_member=member,quality=quality,state=state,count=len(sub),recorded_fills=sum(r['ownership'].get('recorded_fill_verified',False) for r in sub)))
    return dict(rows=rows,groups=groups)

def main():
    p=argparse.ArgumentParser()
    for k in ('inventory','roles','snapshot','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--capture-root',type=Path);a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    for k,h in (('inventory',INV),('roles',ROLES)):
        if hashlib.sha256(getattr(a,k).read_bytes()).hexdigest()!=h:raise ValueError('pinned_'+k)
    inv=json.loads(a.inventory.read_bytes());controls=[c for c in inv['patterns'] if c['result'].get('pattern_observed') is True and c['result']['status']=='ENTRY_WINDOW_OBSERVED']
    if len(controls)!=394:raise ValueError('all394_required')
    roles=json.loads(a.roles.read_bytes());ids={r['candidate'] for r in roles['actual_rows']}
    if len(ids)!=170:raise ValueError('actual170_required')
    if a.capture_root:
        if a.snapshot.exists():raise ValueError('immutable_snapshot_exists')
        snapshot=capture(a.capture_root,controls)
        with a.snapshot.open('x',encoding='utf-8',newline='\n') as f:json.dump(snapshot,f,sort_keys=True,indent=2)
    if a.snapshot.stat().st_size>64*1024**2:raise ValueError('snapshot_bound')
    raw=a.snapshot.read_bytes();snapshot=json.loads(raw)
    result=dict(schema='SuccessorNativeOwnerLineageV1',runtime_authority='NONE',economic_cure='OPEN',snapshot_sha256=hashlib.sha256(raw).hexdigest(),
        snapshot_captured_at_ms=snapshot['captured_at_ms'],contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),parents=dict(inventory=INV,roles=ROLES),**analyze(controls,snapshot,ids))
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(rows=len(result['rows']),groups=result['groups'],snapshot_sha256=result['snapshot_sha256'])))

if __name__=='__main__':main()
