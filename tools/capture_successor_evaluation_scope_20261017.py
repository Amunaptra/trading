"""Account cash versus clean diagnostic scope; no eligibility rewrite or API."""
from collections import Counter,defaultdict
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_post_clock_epoch_20261017')

def read(name):
    path=ROOT/name
    if path.stat().st_size>16*1024**2:raise ValueError('read_model_bound')
    raw=path.read_bytes();return json.loads(raw),hashlib.sha256(raw).hexdigest()

def stamp(value):
    at=datetime.fromisoformat(str(value).replace('Z','+00:00'))
    if at.tzinfo is None:raise ValueError('timezone_required')
    return int(at.timestamp()*1000)

def summarize(rows):
    return dict(count=len(rows),outcomes=dict(Counter(r['outcome'] for r in rows)),
        gross=str(sum((D(str(r['realized_pnl_usdt'])) for r in rows),D(0))),
        fees=str(sum((D(str(r['commission_usdt'])) for r in rows),D(0))),
        net_excluding_funding=str(sum((D(str(r['net_pnl_usdt'])) for r in rows),D(0))))

def main():
    output=STAGE/'canonical_scope_v1.json'
    if output.exists():raise ValueError('new_cold_output_required')
    model,model_sha=read('research_lab/reports/v4_closed_trades_db_read_model.json')
    policy,policy_sha=read('execution_layer_v4/config/successor_evaluation_v2.json')
    if model['parity']['ok'] is not True:raise ValueError('canonical_parity')
    if len(model['closed_trades'])>4096:raise ValueError('compact_row_bound')
    rows=[r for r in model['closed_trades'] if r.get('reporting_cohort_id')=='cpc_successor_v1'
          and r.get('status')=='closed' and stamp(r['opened_at'])>=policy['entries_from_ms']]
    if len({r.get('successor_candidate_id') for r in rows})!=len(rows):raise ValueError('unique_canonical_owners')
    groups=defaultdict(list)
    for row in rows:
        if D(str(row['realized_pnl_usdt']))-D(str(row['commission_usdt']))!=D(str(row['net_pnl_usdt'])):
            raise ValueError('cash_identity')
        groups[row.get('evaluation_reason','UNCLASSIFIED')].append(row)
    incident=[r for r in rows if r.get('evaluation_reason')=='EXECUTION_INCIDENT']
    if len(incident)>256:raise ValueError('incident_owner_read_bound')
    path=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    owners={}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        for row in incident:
            cid=row['successor_candidate_id']
            found=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(cid,)).fetchone()
            if found is None:raise ValueError('incident_owner_missing')
            if len(found[1].encode())>262144:raise ValueError('owner_bound')
            owner=json.loads(found[1])
            if owner['intent']['plan_hash']!=row['plan_hash']:raise ValueError('incident_identity')
            keys=('execution_incident','recovery_failure','external_closure','emergency_exit_attempted',
                  'entry_order','exit_order','exit_orders','verified_protection','protection_history')
            owners[cid]=dict(state=found[0],**{k:owner[k] for k in keys if k in owner})
        db.rollback()
    result=dict(observed_at_ms=int(time.time()*1000),canonical_updated_at=model['updated_at'],
        canonical_sha256=model_sha,policy=policy,policy_sha256=policy_sha,
        all_current_cohort_account_cash=summarize(rows),
        clean_diagnostic=summarize([r for r in rows if r.get('evaluation_eligible') is True
                                   and r.get('evaluation_id')==policy['evaluation_id']]),
        by_reason={k:summarize(v) for k,v in sorted(groups.items())},rows=rows,incident_owners=owners,
        incident_stages=dict(Counter((v.get('execution_incident') or {}).get('stage','UNRECORDED') for v in owners.values())),
        clean_scope_is_not_all_account_cash=True,cohort_includes_incidents_and_manual_interventions=True,
        financial_effect_of_each_read_failure_not_inferred=True,eligibility_rewritten=False,
        exchange_requests=0,runtime_changes=0,financial_writes=0)
    with output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','incident_owners','policy')},sort_keys=True))

if __name__=='__main__':main()
