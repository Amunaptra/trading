"""Freeze ALL owners prepared after the final repaired consumer epoch, no API."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
START=1792235805417
STATES=('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED','CLOSED','EXPIRED_UNSENT','TERMINAL_REJECTED','TERMINAL_ZERO_FILL','ACCOUNT_RESET_UNRESOLVED')
PINS={
    'execution_layer_v4/src/successor_demo_binding_v2.py':'1a62403a1305a457410c5877b43c74f1f6671a44f07357ff560a33a4a644f176',
    'execution_layer_v4/src/successor_reservations_v2.py':'25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15',
    'execution_layer_v4/src/successor_dispatch_v2.py':'fe2cb84bd79b4fcb53ebf3d50ee20b84a1994e3053c8f897893c990808efb960',
    'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
    'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
    'execution_layer_v4/config/successor_demo_activation_v2.json':'450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a',
}


def read(relative):
    path=ROOT/relative
    if path.stat().st_size>16*1024**2:raise ValueError('bounded_snapshot')
    raw=path.read_bytes()
    return json.loads(raw),hashlib.sha256(raw).hexdigest()


def guards():
    for name,pin in PINS.items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:
            raise ValueError('epoch_code_or_financial_drift:'+name)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--approved-audit-deployment',type=Path);args=parser.parse_args()
    expected_epoch=START;amendment=None;baseline_pins=dict(PINS)
    if args.approved_audit_deployment:
        receipt=args.approved_audit_deployment;raw=receipt.read_bytes()
        approved_receipts={
            '60aa059bd0517322d94a2854f9f4cab0dc1243fa34fae3d37f8f95cda7f66e15':1792322168390,
            'da7ff17db08d674050e4494431702e38191295428334adc55db8e21d3469e95a':1792325588578,
        }
        receipt_pin=hashlib.sha256(raw).hexdigest()
        if (not receipt.resolve().is_relative_to(ROOT/'backups') or
                receipt_pin not in approved_receipts):
            raise ValueError('exact_approved_audit_receipt_required')
        amendment=json.loads(raw)
        if not amendment['source_diff_audit_only_verified']:raise ValueError('audit_only_diff_required')
        for name,pin in amendment['previous_sha256'].items():
            if name in baseline_pins and baseline_pins[name]!=pin:raise ValueError('baseline_pin_conflict')
        for name,pin in amendment['installed_sha256'].items():
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:raise ValueError('audit_module_drift')
            PINS[name]=pin
        expected_epoch=approved_receipts[receipt_pin]
    if args.output.parent!=Path('/tmp/successor_post_clock_epoch_20261017') or args.output.exists():
        raise ValueError('new_cold_output_required')
    guards();now=int(time.time()*1000)
    consumer,consumer_sha=read('execution_layer_v4/runtime/successor_demo_consumer_v2.json')
    if consumer['counters']['started_at_ms']!=expected_epoch or not 0<=now-consumer['generated_at_ms']<=10000:
        raise ValueError('same_fresh_final_consumer_required')
    model,model_sha=read('research_lab/reports/v4_closed_trades_db_read_model.json')
    if model['parity']['ok'] is not True:raise ValueError('canonical_parity_required')
    canonical={}
    for row in model['closed_trades']:
        cid=row.get('successor_candidate_id')
        if cid:
            if cid in canonical:raise ValueError('duplicate_canonical_candidate')
            canonical[cid]=row
    peaks,peaks_sha=read('execution_layer_v4/runtime/profit_lock_peaks.json')
    ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    attempt_path=ROOT/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3'
    owners=[]
    with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True,timeout=2)) as db, closing(sqlite3.connect(attempt_path.as_uri()+'?mode=ro',uri=True,timeout=2)) as attempts:
        db.execute('PRAGMA query_only=ON');attempts.execute('PRAGMA query_only=ON')
        db.execute('BEGIN');attempts.execute('BEGIN')
        query='SELECT candidate,state,payload FROM reservations WHERE state IN ('+','.join('?' for _ in STATES)+') AND expires>=? LIMIT 1001'
        rows=db.execute(query,(*STATES,START)).fetchall()
        if len(rows)>1000:raise ValueError('owner_bound')
        for cid,state,payload in rows:
            if len(payload.encode())>262144:raise ValueError('owner_payload_bound')
            owner=json.loads(payload)
            if not START<=owner['binding']['prepared_at_ms']<=now:continue
            found=attempts.execute('SELECT payload FROM attempts WHERE candidate=?',(cid,)).fetchone()
            if found and len(found[0].encode())>65536:raise ValueError('attempt_bound')
            owners.append(dict(candidate=cid,state=state,owner=owner,
                attempt=json.loads(found[0]) if found else None,canonical=canonical.get(cid),
                recorded_mark_excursion=peaks.get('peaks',{}).get('successor_v2:'+cid)))
        db.rollback();attempts.rollback()
    again,_=read('execution_layer_v4/runtime/successor_demo_consumer_v2.json')
    if again['counters']['started_at_ms']!=expected_epoch:raise ValueError('epoch_changed_during_read')
    guards()
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),observed_at_ms=now,
        epoch_started_at_ms=START,consumer_process_epoch_ms=expected_epoch,
        cutoff_basis='BINDING_PREPARED_AT_SINCE_ORIGINAL_REPAIRED_EPOCH_NO_COHORT_RESET',
        baseline_source_financial_pins=baseline_pins,approved_audit_amendment=amendment,
        consumer_generated_at_ms=consumer['generated_at_ms'],consumer_state=consumer['state'],
        orders_enabled=consumer['orders_enabled'],consumer_sha256=consumer_sha,
        canonical_updated_at=model['updated_at'],canonical_sha256=model_sha,canonical_parity=model['parity'],
        peaks_sha256=peaks_sha,source_financial_pins=PINS,owners=sorted(owners,key=lambda r:r['owner']['binding']['prepared_at_ms']),
        all_queried_states=STATES,source_signals_without_reservation_not_measured=True,
        exposure_exchange_snapshot_verified=False,exchange_requests=0,runtime_changes=0,financial_writes=0)
    with args.output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(dict(captured_at=result['captured_at'],owners=len(owners),
        states={s:sum(r['state']==s for r in owners) for s in STATES},
        missing_canonical=sum(r['state']=='CLOSED' and r['canonical'] is None for r in owners),
        canonical_updated_at=model['updated_at'],expected_source_financial_pins_verified=True,
        approved_audit_hash_amendment=bool(amendment),original_cohort_cutoff_ms=START)))


if __name__=='__main__':main()
