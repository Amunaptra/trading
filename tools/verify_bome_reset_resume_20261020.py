"""Post-reset current execution authority and quarantine proof; no exchange calls."""
from contextlib import closing
import hashlib,json,sqlite3,time,sys
from pathlib import Path
ROOT=Path('/srv/ai-server/trading');sys.path.insert(0,str(ROOT))
BACKUP=ROOT/'backups/reset_quarantine_20261019T211513Z'
CID='95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00'

def main():
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    deployment=json.loads((BACKUP/'deployment.json').read_text())
    for rel,digest in deployment['installed_hashes'].items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest
    for rel,digest in deployment['before_hashes'].items():
        if '/config/' in rel:assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest
    runtime=ROOT/'execution_layer_v4/runtime'
    status=json.loads((runtime/'successor_demo_consumer_v2.json').read_text())
    assert 0<=int(time.time()*1000)-status['generated_at_ms']<10000
    assert status['state']=='ACTIVE_DEMO' and status['orders_enabled'] is True
    assert status['counters']['started_at_ms']!=deployment['old_consumer_epoch']
    pid=status['demo_quotes']['price_evidence']['process_id']
    assert Path(f'/proc/{pid}/cmdline').read_bytes().decode().rstrip('\0').split('\0')==[
        'python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
    with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON')
        assert SuccessorReservations._reset_quarantine(db,'BOMEUSDT')
        assert not SuccessorReservations._reset_quarantine(db,'ETHUSDT')
        row=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(CID,)).fetchone()
        owner=json.loads(row['payload'])
        assert row['state']=='ACCOUNT_RESET_UNRESOLVED' and owner['account_reset']['symbol_quarantine_active'] is True
        assert owner['account_reset']['net_pnl_usdt'] is None and owner['account_reset']['exit_fill_verified'] is False
        assert owner['emergency_exit_attempted'] and owner.get('execution_incident')
        assert not owner.get('exit_order') and not owner.get('exit_orders')
    model=json.loads((ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
    assert model['parity']['ok']
    assert not any(r.get('successor_candidate_id')==CID for r in model['closed_trades'])
    ui_positions=json.loads((runtime/'positions_state.json').read_text())
    proof=dict(observed_at_ms=int(time.time()*1000),consumer_pid=pid,
        consumer_epoch_ms=status['counters']['started_at_ms'],state=status['state'],orders_enabled=status['orders_enabled'],
        source_hashes_verified=True,policy_unchanged=True,active_reservations=status['active_reservations'],
        bome_quarantine_verified=True,unrelated_symbol_not_quarantined=True,reset_state=row['state'],
        net_pnl_usdt=None,exit_fill_verified=False,canonical_parity=model['parity'],
        canonical_has_reset_as_closed=False,ui_open_position_count=ui_positions['open_position_count'],
        exchange_requests=0,exchange_writes=0,original_seal_rewritten=False)
    atomic(BACKUP/'live_proof.json',proof)
    print(json.dumps(proof))

if __name__=='__main__':main()
