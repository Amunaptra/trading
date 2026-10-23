"""Exact historical reply recovery; no new entry or exchange write."""
from tools.successor_writer_namespace import require_manager_namespace
require_manager_namespace()
from datetime import datetime,timezone
import json,time
from pathlib import Path
from tools.repair_successor_velvet_incident import maintenance_lock
from tools.test_successor_parallel_demo import validate_installed
from tools.verify_successor_full_universe import account_evidence,verify
from tools.successor_protected_refresh_boundary import verified_boundary
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,milliseconds
from execution_layer_v4.successor_demo_consumer_v2 import atomic
root=Path('/srv/ai-server/trading');backup=root/'backups/successor_entry_rejection_install_20261009T143155Z'
validate_installed(root,backup)
proof=json.loads((backup/'proof.json').read_text());replay=json.loads(Path(proof['actual_replay']).read_text())
candidate=replay['candidate'];original=json.loads((backup/'activation.json').read_text())
policy_path=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
with maintenance_lock():
    if json.loads(policy_path.read_text())!=dict(original,orders_enabled=False):raise ValueError('exact_paused_policy_required')
    ledger=SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    rows=[r for r in ledger.active() if r['candidate_id']==candidate]
    if len(rows)!=1 or rows[0]['state']!='OUTCOME_UNKNOWN':raise ValueError('exact_unknown_required')
    owner=rows[0];request=owner['binding']['entry_request'];events=[]
    with (root/'execution_layer_v4/runtime/exchange_write_events.jsonl').open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-1048576))
        if size>1048576:stream.readline()
        for line in stream:
            try:event=json.loads(line)
            except ValueError:continue
            if (event.get('params') or {}).get('newClientOrderId')==request['newClientOrderId']:events.append(event)
    if len(events)!=1:raise ValueError('exact_single_historical_reply_required')
    event=events[0]
    if (event.get('method')!='POST' or event.get('path')!='/fapi/v1/order'
        or event.get('ok') is not False or event.get('http_status')!=400 or event.get('error',{}).get('code')!=-2019
        or event.get('created_at_ms')!=replay['historical_reply_created_at_ms']
        or any(event['params'].get(k)!=v for k,v in request.items())):raise ValueError('historical_reply_identity_required')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    transport=gateway.client._request;calls=[]
    def get_only(method,*args,**kwargs):
        if method!='GET':raise ValueError('rejection_recovery_exchange_write_forbidden')
        calls.append(args[1]);return transport(method,*args,**kwargs)
    gateway.client._request=get_only
    ledger.record_definitive_entry_rejection(candidate_id=candidate,request=request,
        response=dict(ok=False,http_status=400,error=dict(code=-2019)),observed_at_ms=event['created_at_ms'])
    result=DemoDispatcher(ledger,gateway,root/'execution_layer_v4/runtime/order_intents.jsonl',milliseconds).recover(ledger.active()[[r['candidate_id'] for r in ledger.active()].index(candidate)])
    if result.get('status')!='TERMINAL_REJECTED':raise ValueError('rejection_recovery_not_verified')
    boundary=verified_boundary(ledger.active(),account_evidence(root))
    validate_installed(root,backup)
    report=dict(result=result,candidate=candidate,exchange_writes=0,exchange_gets=len(calls),
        ledger_restored=False,protected_boundary=boundary,orders_enabled=False,original_policy_restored_exact=False)
    atomic(backup/'recovery.json',report)
    # Source/runtime checks happen separately from ledger recovery, not a blind
    # restart/enable when the returned snapshot is stale or disconnected.
    state=verify(root)
    if not state.get('accepted'):raise ValueError('runtime_not_ready_entries_stay_paused')
    if json.loads(policy_path.read_text())!=dict(original,orders_enabled=False):raise ValueError('policy_changed_before_restore')
    atomic(policy_path,original)
    report.update(orders_enabled=original['orders_enabled'],original_policy_restored_exact=True)
    atomic(backup/'enabled.json',report)
    print(json.dumps(dict(backup=str(backup),**report)))
