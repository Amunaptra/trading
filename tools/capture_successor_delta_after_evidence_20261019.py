"""Bounded new-close capture across approved evidence-only reload; no API."""
from collections import Counter
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
PREVIOUS=Path('/tmp/successor_post_clock_epoch_20261017/risk_exit_baseline_20261019_v1.json')
DEPLOY=ROOT/'backups/demo_price_evidence_20261018T214610Z/deployment.json'
EXPECTED_EPOCH=1792359975687

def read(path):
    if path.stat().st_size>16*1024**2:raise ValueError('bounded_file')
    raw=path.read_bytes()
    return json.loads(raw),hashlib.sha256(raw).hexdigest()

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--previous',type=Path,default=PREVIOUS)
    p.add_argument('--previous-sha256',default='3a4066fb8e1f1373ab6be77945a169d4b574c9345b4d35f260916ced9b757279')
    p.add_argument('--approved-capacity-repair',action='store_true')
    p.add_argument('--approved-execution-repair',action='store_true')
    p.add_argument('--approved-management-hold',action='store_true')
    p.add_argument('--approved-bome-reset',action='store_true')
    p.add_argument('--approved-profit-lock',action='store_true')
    a=p.parse_args()
    if a.output.parent!=Path('/tmp/successor_post_clock_epoch_20261017') or a.output.exists():
        raise ValueError('new_cold_output_required')
    previous,pin=read(a.previous)
    if pin!=a.previous_sha256:
        raise ValueError('previous_boundary_pin')
    deployment,dep_pin=read(DEPLOY)
    if dep_pin!='adf009389ff1661966ec2ccd50aa10ccc2a38d4478c18ad8d8799c746c109c5b':
        raise ValueError('approved_deployment_pin')
    if not deployment['evidence_only'] or deployment['financial_policy_changed']:
        raise ValueError('evidence_only_amendment_required')
    pins=dict(previous['source_financial_pins'])
    # A delta captured AFTER an approved repair already contains its new pins.
    # Reconstruct only the in-memory preimage chain before reapplying pinned
    # amendments. Never revert production bytes or trust an unpinned receipt.
    for key,folder,expected_receipt in [
        ('approved_profit_lock_deployment_sha256','exclusive_profit_lock_20261020_v1','5e59b2b67d4ac00cdcc151f9599c5f734acf7ffe974fc8e7ac720d40a3245e38'),
        ('approved_bome_reset_deployment_sha256','reset_quarantine_20261019T211513Z','ba36ed46ef7173ffdbd77746e1e4ea8c5325262e1405d4dd3abd660bf45e8043'),
        ('approved_management_hold_deployment_sha256','successor_management_hold_20261019T172314Z','b2cff64337c07b170309b73fc6102fa002e950e16fb9eccc9aa65d19c142a7a1'),
        ('approved_execution_repair_deployment_sha256','successor_emergency_repair_20261019T170454Z','e7dee8e1d61e41f08e46bd6d30187dc6948ad0d7cdd599e398697c7abfefe9c0')]:
        if previous.get(key) is None:continue
        if previous[key]!=expected_receipt:raise ValueError('previous_amendment_not_approved')
        amendment,amendment_pin=read(ROOT/'backups'/folder/'deployment.json')
        if amendment_pin!=expected_receipt:raise ValueError('previous_amendment_receipt_drift')
        for rel,installed in amendment['installed_hashes'].items():
            if '/tests/' in rel:continue
            if pins.get(rel)!=installed:raise ValueError('previous_repaired_pin_mismatch:'+rel)
            old=amendment['before_hashes'][rel]
            if old is None:pins.pop(rel)
            else:pins[rel]=old
    pins.update(deployment['installed']);pins.update(deployment['unchanged_pins'])
    expected_epoch=EXPECTED_EPOCH
    repair_pin=None
    if a.approved_capacity_repair:
        backup=ROOT/'backups/demo_evidence_capacity_20261019T051617Z'
        repair,repair_pin=read(backup/'deployment.json')
        proof,proof_pin=read(backup/'live_proof.json')
        if repair_pin!='5a77e1fd9121b4dc9e118fe6574a9a502e229672a4113c87b578ea1909d02fe8':
            raise ValueError('approved_capacity_repair_receipt')
        if proof_pin!='dba70a43a26cb4523b446cf87ebe2a62cbbdc184358d45e4dfb65c80f5bbfe88':
            raise ValueError('capacity_repair_live_proof_pin')
        if (not repair['evidence_only'] or repair['financial_policy_changed'] or repair['seal_rewritten']
                or set(repair['installed'])!={'execution_layer_v4/src/demo_price_evidence_v1.py',
                                             'execution_layer_v4/config/demo_price_evidence_v1.json'}):
            raise ValueError('recorder_only_repair_required')
        for rel,pin_before in repair['previous'].items():
            if deployment['installed'].get(rel)!=pin_before:raise ValueError('repair_preimage_chain')
        for rel,unchanged in repair['unchanged_pins'].items():
            if pins.get(rel)!=unchanged:raise ValueError('repair_policy_chain')
        pins.update(repair['installed'])
        expected_epoch=proof['consumer_epoch_ms']
    execution_repair_pin=None
    if a.approved_execution_repair:
        if not a.approved_capacity_repair:raise ValueError('execution_repair_requires_prior_capacity_chain')
        backup=ROOT/'backups/successor_emergency_repair_20261019T170454Z'
        execution,execution_repair_pin=read(backup/'deployment.json')
        live,live_pin=read(backup/'live_proof.json')
        if execution_repair_pin!='e7dee8e1d61e41f08e46bd6d30187dc6948ad0d7cdd599e398697c7abfefe9c0':
            raise ValueError('approved_execution_repair_receipt_pin')
        if live_pin!='d265ffb808a0cdadf6ffd7a3dc5955800a5c728e57b9c389745fcd606c208399':
            raise ValueError('approved_execution_repair_live_proof_pin')
        if (execution['strategy_policy_changed'] is not False or not execution['financial_execution_repair']
                or not execution['original_seal_unchanged'] or not execution['installed']
                or execution['tests']!=170 or execution['skips']!=0
                or not live['source_hashes_verified'] or not live['policy_unchanged']
                or live['exchange_writes']!=0 or execution['old_consumer_epoch']!=expected_epoch):
            raise ValueError('explicit_execution_repair_amendment_required')
        for rel,preimage in execution['before_hashes'].items():
            if rel in pins and pins[rel]!=preimage:raise ValueError('execution_repair_preimage_chain:'+rel)
        sources={rel:value for rel,value in execution['installed_hashes'].items() if '/tests/' not in rel}
        if set(sources)!={'execution_layer_v4/src/successor_emergency_recovery_v1.py',
            'execution_layer_v4/src/successor_reservations_v2.py','execution_layer_v4/src/successor_dispatch_v2.py',
            'execution_layer_v4/successor_demo_gateway_v2.py','execution_layer_v4/successor_demo_consumer_v2.py'}:
            raise ValueError('execution_repair_file_scope')
        pins.update(sources)
        expected_epoch=live['consumer_epoch_ms']
    management_hold_pin=None
    if a.approved_management_hold:
        if not a.approved_execution_repair:raise ValueError('management_hold_requires_execution_chain')
        backup=ROOT/'backups/successor_management_hold_20261019T172314Z'
        hold,management_hold_pin=read(backup/'deployment.json')
        proof,proof_pin=read(backup/'live_proof.json')
        if management_hold_pin!='b2cff64337c07b170309b73fc6102fa002e950e16fb9eccc9aa65d19c142a7a1':
            raise ValueError('management_hold_receipt_pin')
        if proof_pin!='493d4fd363928a9b893e189aaa4d4514e21b83c2b6d004596932c8441011bd1c':
            raise ValueError('management_hold_live_proof_pin')
        if (hold['strategy_policy_changed'] is not False or not hold['financial_execution_repair']
                or not hold['installed'] or hold['consumer_restarted'] or hold['ledger_modified']
                or proof['consumer_epoch_ms']!=expected_epoch or proof['exchange_posts']!=0
                or proof['exchange_cancels']!=0 or not proof['source_hashes_verified']):
            raise ValueError('management_hold_scope_or_epoch')
        if set(hold['installed_hashes'])!={'execution_layer_v4/protect_position_once.py',
            'execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/src/successor_management_hold_v1.py'}:
            raise ValueError('management_hold_source_scope')
        for rel,preimage in hold['before_hashes'].items():
            if rel in pins and pins[rel]!=preimage:raise ValueError('management_hold_preimage_chain:'+rel)
        pins.update(hold['installed_hashes'])
    bome_reset_pin=None
    if a.approved_bome_reset:
        if not a.approved_management_hold:raise ValueError('reset_requires_management_repair_chain')
        backup=ROOT/'backups/reset_quarantine_20261019T211513Z'
        reset,bome_reset_pin=read(backup/'deployment.json')
        proof,proof_pin=read(backup/'live_proof.json')
        reconciliation,reconciliation_pin=read(backup/'reset_reconciliation.json')
        if bome_reset_pin!='ba36ed46ef7173ffdbd77746e1e4ea8c5325262e1405d4dd3abd660bf45e8043':
            raise ValueError('bome_reset_receipt_pin')
        if proof_pin!='ab2df02b861d8f408eafd7da65ac8342f5e5c50eb8310603a20d14fc374256df':
            raise ValueError('bome_reset_live_proof_pin')
        if reconciliation_pin!='979c6c97f851de592ed379cd018cd201251d2ac3a20c43963f4cce0d717272e1':
            raise ValueError('bome_reset_reconciliation_pin')
        if (not reset['installed'] or reset['config_changed'] or reset['strategy_policy_changed']
                or not reset['original_seal_unchanged'] or reset['old_consumer_epoch']!=expected_epoch
                or reset['tests']!=183 or reset['skips']!=0 or not proof['bome_quarantine_verified']
                or not proof['source_hashes_verified'] or not proof['policy_unchanged']
                or proof['state']!='ACTIVE_DEMO' or proof['orders_enabled'] is not True
                or proof['canonical_has_reset_as_closed'] or proof['exchange_requests']!=0
                or proof['net_pnl_usdt'] is not None or proof['exit_fill_verified']
                or reconciliation['state']!='ACCOUNT_RESET_UNRESOLVED'
                or not reconciliation['symbol_quarantine_active']
                or reconciliation['strategy_evaluation_eligible']):
            raise ValueError('bome_reset_scope_or_unknown_outcome_not_retained')
        if set(reset['installed_hashes'])!={'execution_layer_v4/src/successor_reservations_v2.py'}:
            raise ValueError('bome_quarantine_source_scope')
        for rel,preimage in reset['before_hashes'].items():
            if pins.get(rel)!=preimage:raise ValueError('bome_reset_preimage_chain:'+rel)
        pins.update(reset['installed_hashes']);expected_epoch=proof['consumer_epoch_ms']
    profit_lock_pin=None
    profit_lock_change=None
    if a.approved_profit_lock:
        if not a.approved_bome_reset:raise ValueError('profit_lock_requires_prior_repair_chain')
        change,profit_lock_pin=read(ROOT/'backups/exclusive_profit_lock_20261020_v1/deployment.json')
        if profit_lock_pin!='5e59b2b67d4ac00cdcc151f9599c5f734acf7ffe974fc8e7ac720d40a3245e38':
            raise ValueError('profit_lock_approved_receipt_pin')
        if (not change['financial_policy_changed'] or change['original_seal_rewritten']
                or change['open_reservations_at_cutover']!=0 or change['tests']!=62 or change['skips']!=0
                or change['consumer_epoch_ms']!=expected_epoch
                or change['policy_id']!='successor_5m_r_lock_v1_20261020'
                or set(change['installed_hashes'])!={'execution_layer_v4/config/settings.json',
                    'execution_layer_v4/profit_lock_mirror_once.py'}):
            raise ValueError('profit_lock_scope_mismatch')
        for rel,preimage in change['before_hashes'].items():
            if pins.get(rel)!=preimage:raise ValueError('profit_lock_preimage_chain:'+rel)
        pins.update(change['installed_hashes'])
        profit_lock_change=dict(policy_id=change['policy_id'],cutover_at_ms=change['cutover_at_ms'],
            financial_policy_changed=True,compare_pre_post_separately=True)
    def guards():
        for rel,expected in pins.items():
            if hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()!=expected:
                raise ValueError('source_or_policy_drift:'+rel)
    guards()
    runtime=ROOT/'execution_layer_v4/runtime'
    status,status_sha=read(runtime/'successor_demo_consumer_v2.json')
    now=int(time.time()*1000)
    if (status['counters']['started_at_ms']!=expected_epoch
            or not 0<=now-status['generated_at_ms']<=10000):raise ValueError('fresh_approved_epoch')
    pid=status['demo_quotes']['price_evidence']['process_id']
    cmd=subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','cat',f'/proc/{pid}/cmdline'])
    if b'execution_layer_v4.successor_demo_consumer_v2' not in cmd:raise ValueError('actual_process_required')
    model,model_sha=read(ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json')
    if model['parity']['ok'] is not True:raise ValueError('canonical_parity_required')
    canonical={r['successor_candidate_id']:r for r in model['closed_trades'] if r.get('successor_candidate_id')}
    previous_closed=set(previous.get('previous_closed_owners_retained_by_reference',[]))
    previous_closed.update(r['candidate'] for r in previous['owners'] if r['state']=='CLOSED')
    peaks,peak_sha=read(runtime/'profit_lock_peaks.json')
    owners=[]
    with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=2)) as db, closing(sqlite3.connect((runtime/'successor_attempts_v2.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=2)) as attempt:
        db.execute('PRAGMA query_only=ON');attempt.execute('PRAGMA query_only=ON')
        db.execute('BEGIN');attempt.execute('BEGIN')
        rows=db.execute('SELECT candidate,state FROM reservations WHERE expires>=? LIMIT 1001',
                        (previous['epoch_started_at_ms'],)).fetchall()
        if len(rows)>1000:raise ValueError('owner_bound')
        for cid,state in rows:
            if state=='CLOSED' and cid in previous_closed:continue
            raw=db.execute('SELECT payload FROM reservations WHERE candidate=?',(cid,)).fetchone()[0]
            if len(raw)>262144:raise ValueError('owner_payload_bound')
            owner=json.loads(raw)
            if owner['binding']['prepared_at_ms']<previous['epoch_started_at_ms']:continue
            found=attempt.execute('SELECT payload FROM attempts WHERE candidate=?',(cid,)).fetchone()
            if found and len(found[0])>65536:raise ValueError('attempt_bound')
            owners.append(dict(candidate=cid,state=state,owner=owner,canonical=canonical.get(cid),
                attempt=json.loads(found[0]) if found else None,
                recorded_mark_excursion=peaks.get('peaks',{}).get('successor_v2:'+cid)))
        db.rollback();attempt.rollback()
    again,_=read(runtime/'successor_demo_consumer_v2.json')
    if again['counters']['started_at_ms']!=expected_epoch:raise ValueError('epoch_changed')
    guards()
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),observed_at_ms=now,
        epoch_started_at_ms=previous['epoch_started_at_ms'],consumer_process_epoch_ms=expected_epoch,
        previous_capture_sha256=pin,approved_evidence_deployment_sha256=dep_pin,
        approved_capacity_repair_deployment_sha256=repair_pin,
        approved_execution_repair_deployment_sha256=execution_repair_pin,
        approved_management_hold_deployment_sha256=management_hold_pin,
        approved_bome_reset_deployment_sha256=bome_reset_pin,
        approved_profit_lock_deployment_sha256=profit_lock_pin,
        profit_lock_policy_change=profit_lock_change,
        original_seal_rewritten=False,
        previous_closed_owners_retained_by_reference=sorted(previous_closed),
        actual_consumer_pid=pid,consumer_generated_at_ms=status['generated_at_ms'],
        consumer_state=status['state'],orders_enabled=status['orders_enabled'],
        recorder_status=status['demo_quotes']['price_evidence'],consumer_sha256=status_sha,
        canonical_parity=model['parity'],canonical_sha256=model_sha,canonical_updated_at=model['updated_at'],
        peaks_sha256=peak_sha,source_financial_pins=pins,owners=owners,
        complete_owner_state_counts=dict(Counter(state for cid,state in rows)),
        only_new_closed_payloads_read=True,exchange_requests=0,runtime_changes=0,financial_writes=0)
    with a.output.open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('owners','source_financial_pins','previous_closed_owners_retained_by_reference')}))

if __name__=='__main__':main()
