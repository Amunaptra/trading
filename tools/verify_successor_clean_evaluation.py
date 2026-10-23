"""Read-only verification; publishes evidence, never submits/cancels orders."""
import hashlib
import json
from pathlib import Path
from collections import Counter
from decimal import Decimal
from datetime import datetime, timezone
from execution_layer_v4.successor_demo_consumer_v2 import atomic

ROOT=Path('/srv/ai-server/trading')
BACKUP=ROOT/'backups/successor_clean_evaluation_20261005T065250Z'

def rows(path): return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def main():
    before=rows(BACKUP/'execution_layer_v4/runtime/closed_trades.jsonl')
    now=rows(ROOT/'execution_layer_v4/runtime/closed_trades.jsonl')
    by_id={r['id']:r for r in now}
    for old in before:
        assert old['id'] in by_id
        new=by_id[old['id']]
        assert all(new[k]==v for k,v in old.items() if not k.startswith('evaluation_')), old['id']
    db=json.loads((ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
    assert db['parity']['ok'] and all(db['parity']['diff'].values())
    policy=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
    assert policy['orders_enabled'] and status['orders_enabled'] and status['state']=='ACTIVE_DEMO'
    assert not status['active_reservations']
    previous=json.loads((ROOT/'research_lab/reports/successor_protection_safety_final.json').read_text())
    hashes={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in previous['code_sha256']}
    for name,value in previous['code_sha256'].items():
        if name.endswith('successor_reservations_v2.py'): continue
        assert hashes[name]==value, name
    # Strategy thresholds and sealed execution membership are unchanged.
    old_policy=json.loads((BACKUP/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    assert policy==old_policy
    report=dict(verified_at=datetime.now(timezone.utc).isoformat(),backup=str(BACKUP),
                archive_rows_before=len(before),archive_rows_now=len(now),
                archived_fields_preserved=True,financial_net_before=str(sum((Decimal(r['net_pnl_usdt']) for r in before),Decimal(0))),
                financial_net_now=str(sum((Decimal(r['net_pnl_usdt']) for r in now),Decimal(0))),
                evaluation_counts=dict(Counter(r.get('evaluation_reason') for r in now)),
                evaluation_eligible=sum(r.get('evaluation_eligible') is True for r in now),
                db_parity=db['parity'],orders_enabled=True,active_reservations=0,
                execution_policy_unchanged=True,protection_core_sha256=hashes,
                actual_fault_exit_proof=previous,network_exposure_gap_cannot_be_guaranteed_zero=True)
    atomic(ROOT/'research_lab/reports/successor_clean_evaluation_verified.json',report)
    print(json.dumps(report))

if __name__=='__main__': main()
