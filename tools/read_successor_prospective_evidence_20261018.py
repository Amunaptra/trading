"""Read-only bounded ledger/canonical accounting for the existing sealed window."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_prospective_reader_20261018')
CODE=Path(__file__).resolve().parent
SEAL_PIN='1d55a20dbb0e08c54faec51357beb6c327a8158603388898e63ea996347799f0'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.parent!=STAGE or args.output.exists():raise ValueError('new_cold_output_required')
    STAGE.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(ROOT));import tools
    tools.__path__=[str(CODE),*tools.__path__]
    from tools.successor_prospective_accounting_20261018 import evaluate,millis
    seal_path=ROOT/'data_lake/research/successor_prospective_evidence_20261018_v1/seal_v1.json'
    if sha(seal_path)!=SEAL_PIN:raise ValueError('sealed_window_identity')
    seal=json.loads(seal_path.read_text());now=int(time.time()*1000)
    drift=[]
    for name,pin in seal['source_financial_pins'].items():
        if sha(ROOT/name)!=pin:drift.append(name)
    evaluation=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    if sha(evaluation)!=seal['evaluation_policy_sha256']:drift.append(str(evaluation.relative_to(ROOT)))
    status_path=ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'
    if status_path.stat().st_size>1024**2:raise ValueError('bounded_status')
    status=json.loads(status_path.read_text())
    status_age=now-status['generated_at_ms']
    if not 0<=status_age<10000:raise ValueError('fresh_consumer_status_required')
    capture=dict(observed_at_ms=now,owners=[],canonical_parity={'ok':False},all_reservation_rows_read=False)
    reads=dict(ledger_rows=0,ledger_payload_bytes=0,attempt_rows=0,attempt_payload_bytes=0,canonical_bytes=0)
    if now>=millis(seal['entry_window_start']):
        # Canonical is a bounded DB-produced read model, not a history JSONL scan.
        model_path=ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json'
        if model_path.stat().st_size>16*1024**2:raise ValueError('canonical_snapshot_bound')
        raw=model_path.read_bytes();reads['canonical_bytes']=len(raw);model=json.loads(raw)
        canonical={}
        for row in model['closed_trades']:
            candidate=row.get('successor_candidate_id')
            if not candidate:continue
            if candidate in canonical:raise ValueError('duplicate_canonical_candidate')
            canonical[candidate]=row
        ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
        deadline=time.monotonic()+5
        with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
            db.execute('PRAGMA query_only=ON');db.set_progress_handler(lambda:1 if time.monotonic()>deadline else 0,1000);db.execute('BEGIN')
            for candidate,state,payload in db.execute('SELECT candidate,state,payload FROM reservations LIMIT 20001'):
                reads['ledger_rows']+=1;reads['ledger_payload_bytes']+=len(payload.encode())
                if reads['ledger_rows']>20000 or len(payload.encode())>262144 or reads['ledger_payload_bytes']>32*1024**2:
                    raise ValueError('bounded_ledger_read')
                if time.monotonic()>deadline:raise ValueError('bounded_ledger_deadline')
                capture['owners'].append(dict(candidate=candidate,state=state,owner=json.loads(payload),canonical=canonical.get(candidate)))
            db.rollback()
        capture.update(canonical_parity=model['parity'],all_reservation_rows_read=True,
                       canonical_updated_at=model['updated_at'],canonical_sha256=hashlib.sha256(raw).hexdigest())
        attempts_path=ROOT/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3'
        capture['attempts']=[];deadline=time.monotonic()+5
        with closing(sqlite3.connect(attempts_path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
            db.execute('PRAGMA query_only=ON');db.set_progress_handler(lambda:1 if time.monotonic()>deadline else 0,1000);db.execute('BEGIN')
            for candidate,payload in db.execute('SELECT candidate,payload FROM attempts LIMIT 20001'):
                reads['attempt_rows']+=1;reads['attempt_payload_bytes']+=len(payload.encode())
                if reads['attempt_rows']>20000 or len(payload.encode())>65536 or reads['attempt_payload_bytes']>32*1024**2:
                    raise ValueError('bounded_attempt_read')
                if time.monotonic()>deadline:raise ValueError('bounded_attempt_deadline')
                item=json.loads(payload)
                if item.get('candidate_id')!=candidate:raise ValueError('attempt_candidate_identity')
                capture['attempts'].append(item)
            db.rollback()
        capture['all_attempt_rows_read']=True
    result=evaluate(capture,seal,policy_drift=drift)
    result.update(observed_at=datetime.now(timezone.utc).isoformat(),observed_at_ms=now,seal_sha256=SEAL_PIN,
                  reads=reads,policy_drift=drift,consumer_state=status['state'],orders_enabled=status['orders_enabled'],status_age_ms=status_age,
                  evidence_producer_epoch_ms=status['counters']['started_at_ms'],
                  input_scope='FULL_CURRENT_RESERVATION_LEDGER_NOT_COMPLETE_SOURCE_OPPORTUNITIES',
                  canonical_parity=capture['canonical_parity'],source_archive_read=False,execution_authority='NONE',
                  financial_writes=0,runtime_changes=0,exchange_requests=0,job_running_after_completion=False,
                  implementation_sha256=sha(Path(__file__)),accounting_sha256=sha(CODE/'successor_prospective_accounting_20261018.py'))
    # Flag concurrent policy changes rather than interpreting mixed regimes as fixed.
    for name,pin in seal['source_financial_pins'].items():
        if sha(ROOT/name)!=pin and name not in drift:raise ValueError('concurrent_policy_change_retry_new_snapshot')
    if sha(evaluation)!=seal['evaluation_policy_sha256'] and str(evaluation.relative_to(ROOT)) not in drift:
        raise ValueError('concurrent_evaluation_change')
    with args.output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:result[k] for k in ('phase','observed_at','reads','consumer_state','orders_enabled','status_age_ms','financial_writes','runtime_changes','exchange_requests')}))


if __name__=='__main__':main()
