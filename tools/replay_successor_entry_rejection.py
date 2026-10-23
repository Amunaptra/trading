"""Actual historical reply + current signed reads, disposable ledger only."""
from tools.successor_writer_namespace import require_manager_namespace
require_manager_namespace()
from contextlib import closing
from datetime import datetime,timezone
import hashlib,json,sqlite3,tempfile
from pathlib import Path
import execution_layer_v4.src
root=Path('/srv/ai-server/trading')
staged=root/'backups/successor_entry_rejection_stage_20261009T142254Z'
proof=json.loads((staged/'proof.json').read_text())
if proof.get('passed') is not True:raise ValueError('stage_required')
for name,value in proof['staged_hashes'].items():
    if hashlib.sha256((staged/Path(name).relative_to('execution_layer_v4')).read_bytes()).hexdigest()!=value:
        raise ValueError('tested_source_drift')
execution_layer_v4.src.__path__=[str(staged/'src'),*execution_layer_v4.src.__path__]
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,milliseconds
candidate='4912857a2e94463864a5e7430313dfbfb651db94bb1e083d9bc66beb48f38220'
with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    row=db.execute('SELECT * FROM reservations WHERE candidate=?',(candidate,)).fetchone()
if row is None or row[3]!='OUTCOME_UNKNOWN':raise ValueError('exact_unknown_owner_required')
owner=json.loads(row[5]);request=owner['binding']['entry_request']
events=[]
with (root/'execution_layer_v4/runtime/exchange_write_events.jsonl').open('rb') as stream:
    stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-1048576))
    if size>1048576:stream.readline()
    for line in stream:
        try:event=json.loads(line)
        except ValueError:continue
        params=event.get('params') or {}
        if params.get('newClientOrderId')==request['newClientOrderId']:events.append(event)
if len(events)!=1:raise ValueError('exact_single_write_reply_required')
event=events[0]
if (event.get('method')!='POST' or event.get('path')!='/fapi/v1/order'
    or event.get('ok') is not False or event.get('http_status')!=400
    or event.get('error',{}).get('code')!=-2019
    or any(event['params'].get(k)!=v for k,v in request.items())
    or type(event.get('created_at_ms')) is not int or event['created_at_ms']<owner['submitted_at_ms']):
    raise ValueError('exact_definitive_rejection_reply_required')
gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
original=gateway.client._request;calls=[]
def get_only(method,*args,**kwargs):
    if method!='GET':raise ValueError('replay_exchange_write_forbidden')
    calls.append(args[1]);return original(method,*args,**kwargs)
gateway.client._request=get_only
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)/'replay.sqlite3';ledger=SuccessorReservations(path)
    with ledger._transaction() as db:db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',row)
    ledger.record_definitive_entry_rejection(candidate_id=candidate,request=request,
        response=dict(ok=False,http_status=400,error=dict(code=-2019)),observed_at_ms=event['created_at_ms'])
    dispatcher=DemoDispatcher(ledger,gateway,Path(folder)/'intents.jsonl',milliseconds)
    result=dispatcher.recover(ledger.active()[0])
    replay_claim=ledger.claim_submit(candidate_id=candidate,signal_plan_hash=owner['signal_plan']['plan_hash'],now_ms=milliseconds())
    passed=result.get('status')=='TERMINAL_REJECTED' and not ledger.active() and replay_claim['first_attempt'] is False
output=root/'research_lab/reports'/('successor_entry_rejection_replay_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
result=dict(passed=passed,result=result,replay_claim=replay_claim,exchange_gets=len(calls),
    exchange_writes=0,production_ledger_writes=0,candidate=candidate,
    source_hashes=proof['staged_hashes'],historical_reply_created_at_ms=event['created_at_ms'],
    evidence_type='ACTUAL_DEFINITIVE_REPLY_CURRENT_SIGNED_GETS_DISPOSABLE_LEDGER')
output.write_text(json.dumps(result,indent=2))
print(json.dumps(dict(report=str(output),**result)))
raise SystemExit(0 if passed else 1)
