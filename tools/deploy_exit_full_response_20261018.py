"""Complete the approved response-retention fix; only the audit helper changes."""
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_exit_observations_20261018_full_response')
BASE=ROOT/'backups/successor_exit_observations_20261018T111602Z/deployment_v1.json'
HELPER='execution_layer_v4/src/successor_exit_observations_v1.py'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def protected_reload_boundary(rows, snapshot):
    """No new API: preexisting successful private snapshot plus durable owners."""
    if snapshot.get('read_complete') is not True or not all(snapshot.get('health',{}).get(k)
            for k in ('position_risk','open_orders','open_algo_orders')):
        raise ValueError('complete_existing_private_reads_required')
    if len(rows)>10:raise ValueError('owner_bound')
    positions={p['symbol']:p for p in snapshot['positions']}
    if len(positions)!=len(snapshot['positions']) or set(positions)!={p['symbol'] for _,state,p in rows}:
        raise ValueError('exact_positions_and_owners_required')
    orders={o.get('algoId'):o for o in snapshot['open_orders']}
    if None in orders or len(orders)!=len(snapshot['open_orders']):raise ValueError('no_pending_entry_or_duplicate_order')
    allowed=set();proof=[]
    for cid,state,p in rows:
        if state!='FILLED' or p.get('pending_stop_move') or p.get('protection_verification_failed') or p.get('recovery_failure'):
            raise ValueError('no_pending_write_or_recovery_required')
        entry=p['entry_order'];position=positions[p['symbol']];qty=Decimal(entry['executedQty'])
        sign=1 if entry['side']=='BUY' else -1
        if (Decimal(position['positionAmt'])!=sign*qty or position.get('positionSide')!='BOTH'
                or abs(Decimal(position['entryPrice'])-Decimal(entry['avgPrice']))>abs(Decimal(entry['avgPrice']))*Decimal('0.000000000001')):
            raise ValueError('unchanged_full_position_required')
        legs={o['algoId']:o for o in p.get('protection_history',[])+p.get('verified_protection',[])}
        kinds=set();matched=[]
        for identity,live in orders.items():
            if live['symbol']!=p['symbol']:continue
            saved=legs.get(identity)
            if (saved is None or live.get('clientAlgoId')!=saved.get('clientAlgoId')
                    or live.get('algoStatus')!='NEW' or live.get('reduceOnly') not in (True,'true')
                    or live.get('positionSide')!='BOTH' or live.get('workingType')!='MARK_PRICE'
                    or live.get('side')!=('SELL' if sign==1 else 'BUY')
                    or Decimal(live['quantity'])!=qty or Decimal(live['triggerPrice'])!=Decimal(saved['triggerPrice'])):
                raise ValueError('exact_exchange_protection_required')
            kinds.add(live['orderType']);allowed.add(identity);matched.append(identity)
        if not {'STOP_MARKET','TAKE_PROFIT_MARKET'}<=kinds:raise ValueError('both_brackets_required')
        proof.append(dict(candidate=cid,symbol=p['symbol'],entry_order_id=entry['orderId'],quantity=str(qty),algo_ids=matched))
    if set(orders)!=allowed:raise ValueError('unowned_order_present')
    return proof


def main():
    if sha(BASE)!='60aa059bd0517322d94a2854f9f4cab0dc1243fa34fae3d37f8f95cda7f66e15':raise ValueError('baseline_receipt')
    baseline=json.loads(BASE.read_bytes())
    for name,pin in {**baseline['installed_sha256'],**baseline['unchanged_policy_pins']}.items():
        if sha(ROOT/name)!=pin:raise ValueError('baseline_drift:'+name)
    staged=STAGE/'src/successor_exit_observations_v1.py';compile(staged.read_bytes(),str(staged),'exec')
    tests=json.loads(subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','cat',str(STAGE/'staged_tests_v1.json')]))
    if tests['tests_run']!=86 or tests['failures'] or tests['errors'] or tests['skipped']:raise ValueError('image_tests_required')
    if tests['modules']['execution_layer_v4.src.successor_exit_observations_v1']['sha256']!=sha(staged):raise ValueError('untested_bytes')
    receipt=STAGE/'deployment_v1.json'
    if receipt.exists():raise ValueError('one_shot')
    lock_code="""import fcntl,sys,time
f=open('/tmp/execution-layer-v4-write.lock','a+');end=time.monotonic()+20
while True:
 try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);break
 except BlockingIOError:
  if time.monotonic()>end:raise RuntimeError('lock_timeout')
  time.sleep(.1)
print('LOCKED',flush=True);sys.stdin.readline()
"""
    lock=subprocess.Popen(['docker','exec','-i','ix-trading-v4-manager-1','python3','-c',lock_code],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    backup=None;replaced=False
    try:
        if lock.stdout.readline().strip()!='LOCKED':raise ValueError('write_lock_required')
        runtime=ROOT/'execution_layer_v4/runtime'
        status=json.loads((runtime/'successor_demo_consumer_v2.json').read_bytes())
        if not 0<=time.time()*1000-status['generated_at_ms']<10000:raise ValueError('fresh_status_required')
        with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            owners=[(cid,state,json.loads(raw)) for cid,state,raw in db.execute("SELECT candidate,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') LIMIT 11")]
        snapshot=json.loads((runtime/'exchange_ui_snapshot.json').read_bytes())
        if not 0<=time.time()-datetime.fromisoformat(snapshot['updated_at']).timestamp()<15:
            raise ValueError('fresh_snapshot_required')
        protected=protected_reload_boundary(owners,snapshot)
        pid=1258113
        cmd=subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','cat',f'/proc/{pid}/cmdline'])
        if b'execution_layer_v4.successor_demo_consumer_v2' not in cmd:raise ValueError('exact_old_process')
        backup=ROOT/'backups'/('successor_exit_full_response_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        saved=backup/HELPER;saved.parent.mkdir(parents=True);shutil.copy2(ROOT/HELPER,saved)
        shutil.copy2(STAGE/'rollback_exit_observations_20261018.py',backup/'rollback_exit_observations_20261018.py')
        old=baseline['installed_sha256'][HELPER]
        if sha(saved)!=old or sha(ROOT/HELPER)!=old:raise ValueError('helper_concurrent_change')
        before=(ROOT/HELPER).read_text();after=staged.read_text()
        fields="FIELDS = ('algoId', 'clientAlgoId', 'symbol', 'side', 'positionSide', 'orderType',\n          'algoStatus', 'triggerPrice', 'quantity', 'actualOrderId', 'actualQty',\n          'triggerTime', 'createTime', 'updateTime', 'workingType', 'reduceOnly')\n"
        expected=before.replace(fields,'').replace("            observation = dict(received_at_ms=received,\n                               response={key: row[key] for key in FIELDS if key in row})",
            "            # Preserve the response body, not an incomplete field projection.\n            # Headers/signing params are never part of this gateway data object.\n            encoded = json.dumps(row, allow_nan=False)\n            if len(encoded.encode()) > 65536:\n                raise ValueError('response_byte_bound')\n            observation = dict(received_at_ms=received,\n                               response=json.loads(encoded))").replace('except (ValueError, KeyError, TypeError, OverflowError):','except (ValueError, KeyError, TypeError, OverflowError, RecursionError):')
        if expected!=after:raise ValueError('only_complete_response_retention_diff_allowed')
        for name,pin in {**baseline['installed_sha256'],**baseline['unchanged_policy_pins']}.items():
            if sha(ROOT/name)!=pin:raise ValueError('concurrent_policy_change')
        seal=ROOT/'data_lake/research/successor_prospective_evidence_20261018_v1/seal_v1.json'
        if sha(seal)!=baseline['seal_sha256_unchanged']:raise ValueError('seal_drift')
        evaluation=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
        if sha(evaluation)!=baseline['evaluation_policy_sha256_unchanged']:raise ValueError('evaluation_drift')
        target=ROOT/HELPER;props=target.stat();fd,name=tempfile.mkstemp(prefix='.full_algo_response_',dir=target.parent)
        temp=Path(name)
        try:
            with os.fdopen(fd,'wb') as stream:stream.write(staged.read_bytes());stream.flush();os.fsync(stream.fileno())
            os.chmod(temp,props.st_mode);os.chown(temp,props.st_uid,props.st_gid);os.replace(temp,target)
            replaced=True
        finally:
            if temp.exists():temp.unlink()
        installed=dict(baseline['installed_sha256']);installed[HELPER]=sha(target)
        now=datetime.now(timezone.utc)
        proof=dict(installed_at=now.isoformat(),backup=str(backup),previous_sha256={HELPER:old},
            installed_sha256=installed,unchanged_policy_pins=baseline['unchanged_policy_pins'],
            baseline_deployment_sha256=sha(BASE),source_diff_audit_only_verified=True,
            previous_consumer_epoch_ms=status['counters']['started_at_ms'],old_consumer_pid=pid,
            consumer_epoch_floor_ms=int(now.timestamp()*1000),full_response_body_not_field_projection=True,
            seal_sha256_unchanged=baseline['seal_sha256_unchanged'],
            evaluation_policy_sha256_unchanged=baseline['evaluation_policy_sha256_unchanged'],
            protected_reload_boundary=protected,private_snapshot_at=snapshot['updated_at'],
            extra_exchange_probe_requests=0,container_restart=False,economic_cure_established=False)
        with receipt.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
        shutil.copy2(receipt,backup/'deployment_v1.json')
        subprocess.run(['docker','exec','ix-trading-v4-manager-1','python3','-c',f'import os,signal;os.kill({pid},signal.SIGTERM)'],check=True,timeout=10)
        print(json.dumps(proof))
    except BaseException:
        if replaced and backup is not None and not receipt.exists():
            target=ROOT/HELPER;source=backup/HELPER
            fd,name=tempfile.mkstemp(prefix='.full_algo_rollback_',dir=target.parent);os.close(fd)
            temp=Path(name);shutil.copy2(source,temp);st=source.stat();os.chown(temp,st.st_uid,st.st_gid)
            os.replace(temp,target)
        raise
    finally:
        lock.stdin.close();lock.wait(timeout=10)


if __name__=='__main__':main()
