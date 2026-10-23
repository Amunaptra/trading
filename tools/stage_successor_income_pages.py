"""Isolated pagination staging proof. No canonical install or exchange access."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_income_pages_stage')
FILES=('tools/successor_income_pages.py','tools/test_successor_income_pages.py',
       'tools/successor_funding_history.py','tools/test_successor_funding_history.py',
       'tools/successor_funding_rollover.py','tools/test_successor_funding_rollover.py',
       'tools/reconcile_successor_funding.py',
       'execution_layer_v4/src/successor_funding_projection.py',
       'execution_layer_v4/tests/test_successor_funding_projection.py',
       'execution_layer_v4/ui/app.py','execution_layer_v4/ui/static/app.js',
       'execution_layer_v4/tests/test_ui_funding_basis.py')
BOUNDARY=('tools/reconcile_successor_funding.py','tools/refresh_successor_funding.py',
    'execution_layer_v4/config/settings.json',
    'execution_layer_v4/config/successor_demo_activation_v2.json',
    'execution_layer_v4/src/successor_demo_dns_v2.py',
    'execution_layer_v4/src/successor_demo_transport_v2.py',
    'execution_layer_v4/successor_demo_consumer_v2.py',
    'execution_layer_v4/successor_demo_gateway_v2.py',
    'execution_layer_v4/src/successor_dispatch_v2.py','execution_layer_v4/run_sync_once.sh')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup=ROOT/'backups'/('successor_funding_history_stage_'+stamp)
    backup.mkdir(parents=True,exist_ok=False)
    before={p:digest(ROOT/p) for p in BOUNDARY}
    originals={p:digest(ROOT/p) if (ROOT/p).exists() else None for p in FILES}
    for rel in FILES:
        dest=backup/rel;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/rel,dest)
    receipt=ROOT/'research_lab/runtime/successor_funding/latest.json'
    with receipt.open('rb') as stream:raw=stream.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError('bounded_seed_receipt_required')
    (backup/'seed_receipt.json').write_bytes(raw)
    image=subprocess.check_output(['docker','inspect','--format={{.Image}}',
        'ix-trading-v4-sync-1'],text=True).strip()
    runner="""import sys,unittest,json,os,tempfile,time
from pathlib import Path
from decimal import Decimal
sys.path.insert(0,'/srv/ai-server/trading')
import tools
tools.__path__=['/probe/tools',*tools.__path__]
import execution_layer_v4.src,execution_layer_v4.tests
execution_layer_v4.src.__path__=['/probe/execution_layer_v4/src',*execution_layer_v4.src.__path__]
execution_layer_v4.tests.__path__=['/probe/execution_layer_v4/tests',*execution_layer_v4.tests.__path__]
os.environ['PYTHONPATH']='/probe:/srv/ai-server/trading'
os.environ['TEST_FUNDING_UI_ROOT']='/probe'
names=['tools.test_successor_income_pages','tools.test_successor_funding_reconciliation',
       'execution_layer_v4.tests.test_successor_funding_projection','tools.test_successor_funding_history',
       'tools.test_successor_funding_rollover','tools.test_refresh_successor_funding',
       'execution_layer_v4.tests.test_ui_funding_basis']
names+=['execution_layer_v4.tests.'+n for n in ('test_operator_intervention_projection',
    'test_materialize_closed_trades_duckdb','test_closed_materialization_session',
    'test_ui_closed_source_scope','test_closed_telemetry_isolation')]
result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
print(json.dumps(dict(tests=result.testsRun,skipped=len(result.skipped),passed=result.wasSuccessful())))
if not (result.wasSuccessful() and result.testsRun==102 and not result.skipped):sys.exit(1)
from tools.successor_funding_history import FundingHistory,seed_receipt
receipt=json.loads(Path('/evidence/seed_receipt.json').read_text())
with tempfile.TemporaryDirectory() as tmp:
 h=FundingHistory(Path(tmp)/'successor_funding_history.sqlite3')
 try:
  seed=seed_receipt(h,receipt,int(time.time()*1000));joins=0
  for owner in receipt['owners']:
   if owner['status']!='CLOSED_RECONCILED':continue
   value=h.interval(owner['start_ms'],owner['end_ms'])
   assert value['status']=='VERIFIED_HISTORICAL_INTERVAL'
   cash=sum((Decimal(e['income_usdt']) for e in value['transactions'] if e['symbol']==owner['symbol']),Decimal(0))
   assert cash==Decimal(owner['funding_cash_flow_usdt'])
   joins+=1
  assert h.db.execute('SELECT count(*) FROM events').fetchone()[0]==receipt['unique_income_rows']
  from tools.successor_funding_rollover import reconcile_history
  rebuilt=reconcile_history(h,receipt['owners'],start_ms=receipt['window_start_ms'],
      end_ms=receipt['window_end_ms'],recent_incomes=[],
      blocked_symbols={r['symbol'] for r in receipt['invalid_owners']})
  old={o['candidate_id']:o for o in receipt['owners']}
  for owner in rebuilt['owners']:
   prior=old[owner['candidate_id']]
   assert owner['status']==prior['status']
   current_cash=owner['funding_cash_flow_usdt'];prior_cash=prior['funding_cash_flow_usdt']
   assert (current_cash is None and prior_cash is None) or (
       current_cash is not None and prior_cash is not None and Decimal(current_cash)==Decimal(prior_cash))
  print(json.dumps(dict(seed_events=seed['event_count'],exact_closed_owner_joins=joins,
    canonical_ownership_writes=0,journal='temporary_only')))
  import sqlite3
  from contextlib import closing
  from tools.reconcile_successor_funding import owner_interval
  from execution_layer_v4.src.successor_funding_projection import index_receipt,project
  current={}
  root=Path('/srv/ai-server/trading')
  with closing(sqlite3.connect('file:'+str(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True)) as db:
   for cid,symbol,state,raw in db.execute('SELECT candidate,symbol,state,payload FROM reservations'):
    try:owner=owner_interval(dict(candidate=cid,symbol=symbol,state=state,payload=json.loads(raw)),receipt['window_end_ms'])
    except ValueError:continue
    if owner:current[cid]=owner
  upgraded=json.loads(json.dumps(receipt))
  for owner in upgraded['owners']:
   fact=current.get(owner['candidate_id'],{})
   if 'entry_update_ms' in fact:
    owner.update(entry_update_ms=fact['entry_update_ms'],entry_order_status=fact['entry_order_status'])
  index,asof=index_receipt(upgraded,int(time.time()*1000))
  model=json.loads((root/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
  assert model['ok'] and model['parity']['ok']
  projected=0;terminal=0;unmatched=[];after_receipt=0;pending_closed_owner=0
  for row in model['closed_trades']:
   if not row.get('successor_candidate_id'):continue
   receipt_owner=index.get(row['successor_candidate_id'],{})
   if receipt_owner.get('status')=='OPEN_ACCRUAL_ONLY':
    # UI closure and the separately timed5min ownership snapshot can cross.
    # Open accrual must stay unprojected, even if current ownership is closed.
    assert 'funding_reconciliation' not in project(row,index,asof)
    pending_closed_owner+=1
    continue
   out=project(row,index,asof)
   for key,value in row.items():
    if key!='funding_reconciliation':assert out[key]==value
   if 'funding_reconciliation' in out:
    projected+=1
    terminal+=out['funding_reconciliation']['entry_time_join_basis']=='ORDER_TERMINAL_UPDATE_TIME_EXACT'
   else:
    from execution_layer_v4.src.successor_funding_projection import timestamp
    closed_ms=timestamp(row.get('closed_at'))
    if type(closed_ms) is int and closed_ms>asof:after_receipt+=1
    else:unmatched.append(row['successor_candidate_id'])
  print(json.dumps(dict(exact_projection_rows=projected,terminal_clock_exact_rows=terminal,
                       unmatched_candidate_rows=len(unmatched),closed_after_receipt_rows=after_receipt,
                       pending_closed_owner_snapshot_rows=pending_closed_owner,
                       canonical_fields_unchanged=True)))
  assert not unmatched
 finally:h.close()
"""
    (backup/'runner.py').write_text(runner)
    command=['docker','run','--rm','--network=none','--read-only',
        '--tmpfs','/tmp:rw,exec,size=128m',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro',
        '-v',str(STAGE)+':/probe:ro',
        '-v',str(backup)+':/evidence:ro',
        '--entrypoint','python',image,'/evidence/runner.py']
    result=subprocess.run(command,capture_output=True,text=True,timeout=60)
    (backup/'tests.log').write_text(result.stdout+result.stderr)
    after={p:digest(ROOT/p) for p in BOUNDARY}
    original_after={p:digest(ROOT/p) if (ROOT/p).exists() else None for p in FILES}
    proof=dict(status='STAGED_TESTS_PASS' if result.returncode==0 and before==after and originals==original_after else 'FAILED',
        installed=False,exchange_requests=0,financial_writes=0,network='none',
        canonical_mount='read_only',image=image,boundary_before=before,boundary_after=after,
        original_hashes=originals,
        staged_sources={p:digest(STAGE/p) for p in FILES},test_exit_code=result.returncode)
    (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(backup=str(backup),status=proof['status'],installed=False)))
    if proof['status']!='STAGED_TESTS_PASS':raise SystemExit(1)


if __name__=='__main__':main()
