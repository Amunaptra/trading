"""Read-only revalidation of retained real UI snapshots; never create new evidence."""
import hashlib
import json
from pathlib import Path
try:from test_successor_full_ui_demo import matched_ui_position
except ModuleNotFoundError:from tools.test_successor_full_ui_demo import matched_ui_position
from execution_layer_v4.successor_demo_consumer_v2 import atomic

def main():
    root=Path('/srv/ai-server/trading')
    source=root/'research_lab/reports/successor_full_actual_ui_demo_retry3_20261006.json'
    target=root/'research_lab/reports/successor_full_actual_ui_demo_identity_verified_20261006.json'
    if target.exists():raise ValueError('new_addendum_required_original_not_rewritten')
    raw=source.read_bytes();report=json.loads(raw)
    row=dict(entry_order=report['entry_order'],verified_protection=report['verified_protection'])
    matching=[]
    for observation in report['ui_observations']:
        actual=dict(positions=observation.get('rows',[]),open_orders=observation.get('test_symbol_orders',[]))
        position=matched_ui_position(actual,row,report['plan'])
        if position:matching.append(dict(at_ms=observation['at_ms'],position=position,
                                       orders=actual['open_orders']))
    lost=report['entry_result']['lost_ack_test_proof']
    accepted=bool(matching) and lost['actual_entry_submit_calls']==1 and lost['local_ack_discards']==1 and lost['write_retry_count']==0 and report['cleanup']['status']=='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'
    proof=dict(status='ACTUAL_UI_EXACT_IDENTITY_AND_LOST_ACK_SINGLE_POST_VERIFIED' if accepted else 'FAILED',
        accepted=accepted,original_report=str(source),original_report_sha256=hashlib.sha256(raw).hexdigest(),
        original_report_preserved=True,test_assertion_correction='ABS_POSITION_QTY_FOR_SIGNED_SHORT_POSITION',
        matching_actual_snapshots=len(matching),first_matching_actual_snapshot=matching[0] if matching else None,
        entry_order=report['entry_order'],verified_protection=report['verified_protection'],
        lost_ack_test_proof=lost,cleanup=report['cleanup'],exchange_writes_in_revalidation=0,
        economic_validation=False,natural_entries_enabled=False)
    atomic(target,proof)
    print(json.dumps(dict(status=proof['status'],accepted=accepted,
        matching_actual_snapshots=len(matching),report=str(target),exchange_writes=0)))
    if not accepted:raise ValueError('retained_actual_ui_evidence_not_accepted')

if __name__=='__main__':main()
