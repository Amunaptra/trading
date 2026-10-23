"""One human-approved Demo reset exception, NOT an automatic exit/recovery rule.

Preserves the filled-entry tombstone and UNKNOWN economic outcome, releases only
the exact stale active hold after two fresh authenticated whole-account flat reads.
No exchange write route, fake exit, PnL, canonical close, activation/config edit.
"""
import argparse
from contextlib import closing,contextmanager
from datetime import datetime,timezone
from decimal import Decimal
import hashlib,json,os,shutil,sqlite3,time
from pathlib import Path

CID='f4fa818f29516d651a61cd38c9a288b71f81f2fd4219a8e2c1df5af0bd0ddae1'
PLAN='b4595d7b3d0352fe108b1be464a78b06f9fd4c37061820ed1385b2fb63395859'
STATE='ACCOUNT_RESET_UNRESOLVED'
ACTIVE=('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')
ROOT=Path('/srv/ai-server/trading')
AUTHORIZATION='HUMAN_USER: yapalım düzelt sistemi; confirmed Demo wallet reset, all positions closed'

def digest(raw):return hashlib.sha256(raw).hexdigest()
def ms():return int(time.time()*1000)
@contextmanager
def existing_writer_lock(path=Path('/tmp/execution-layer-v4-write.lock'),wait_seconds=0):
    # Same inode/flock as the engine. O_RDONLY avoids Linux sticky-directory
    # protected_regular rejecting root O_CREAT against the engine-owned file.
    # Never chmod, replace or create another lock to bypass its owner.
    import fcntl
    if path.is_symlink():raise ValueError('unexpected_lock_symlink')
    with path.open('rb') as stream:
        deadline=time.monotonic()+wait_seconds
        while True:
            try:
                fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>=deadline:
                    yield False;return
                time.sleep(.1)
        try:yield True
        finally:fcntl.flock(stream,fcntl.LOCK_UN)
def atomic_json(path,value):
    pending=path.with_suffix('.pending')
    if pending.exists():raise ValueError('unexpected_pending_evidence')
    with pending.open('x') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False,indent=2);stream.flush();os.fsync(stream.fileno())
    os.replace(pending,path)

def validate_owner(state,owner):
    if (state!='FILLED' or owner.get('candidate_id')!=CID or owner.get('symbol')!='ZKUSDT'
            or owner.get('intent',{}).get('plan_hash')!=PLAN
            or owner.get('entry_order',{}).get('orderId')!=247571896
            or owner.get('entry_order',{}).get('symbol')!='ZKUSDT'
            or owner.get('entry_order',{}).get('side')!='BUY'
            or owner.get('entry_order',{}).get('status')!='FILLED'
            or owner.get('entry_order',{}).get('clientOrderId')!='csv2_'+CID[:30]
            or owner.get('intent',{}).get('entry_order_id')!=247571896
            or owner.get('signal_plan',{}).get('candidate_id')!=CID
            or owner.get('signal_plan',{}).get('plan_hash')!=PLAN
            or Decimal(owner['entry_order']['executedQty'])!=Decimal('6828')
            or owner.get('recovery_failure')!={'stage':'VERIFY_CONSERVED_OWNED_EXITS','reason':'successor_exit_quantity_not_conserved'}
            or owner.get('exit_order') or owner.get('exit_orders')):
        raise ValueError('exact_wallet_reset_owner_required')

def validate_flat(facts,now):
    if (facts.get('environment')!='binance_futures_demo' or facts.get('complete') is not True
            or facts.get('position_mode')!='ONE_WAY' or type(facts.get('observed_at_ms')) is not int
            or not 0<=now-facts['observed_at_ms']<=10000
            or not isinstance(facts.get('positions'),list) or not isinstance(facts.get('entry_orders'),list)
            or not isinstance(facts.get('algo_orders'),list)):
        raise ValueError('fresh_complete_demo_flat_required')
    if facts['entry_orders'] or facts['algo_orders']:
        raise ValueError('orders_present_no_release')
    if any(not Decimal(str(p['positionAmt'])).is_finite() or Decimal(str(p['positionAmt']))!=0 for p in facts['positions']):
        raise ValueError('position_present_no_release')
    target=facts.get('exact_position') or {}
    if (target.get('symbol')!='ZKUSDT' or target.get('positionSide')!='BOTH'
            or Decimal(str(target.get('positionAmt')))!=0):
        raise ValueError('exact_authenticated_flat_required')

def archive(db,*,facts,now,operation,backup):
    db.execute('PRAGMA synchronous=FULL');db.execute('BEGIN IMMEDIATE')
    try:
        row=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(CID,)).fetchone()
        if row is None:raise ValueError('owner_missing')
        owner=json.loads(row[1])
        if row[0]==STATE:
            if owner.get('account_reset',{}).get('operation_id')!=operation:raise ValueError('different_reset_operation')
            db.rollback();return dict(state=STATE,changed=False,candidate=CID)
        validate_owner(row[0],owner)
        for item in facts:validate_flat(item,now)
        if len(facts)!=2 or facts[0]['observed_at_ms']>=facts[1]['observed_at_ms']:
            raise ValueError('two_distinct_fresh_flat_reads_required')
        active=db.execute('SELECT candidate FROM reservations WHERE state IN (?,?,?,?)',ACTIVE).fetchall()
        if active!=[(CID,)]:raise ValueError('other_active_owner_no_release')
        reset=dict(schema='SuccessorHumanDemoWalletResetV1',operation_id=operation,
                   authorization=AUTHORIZATION,archived_at_ms=now,backup=str(backup),
                   original_state='FILLED',account_flat_verified=True,exit_fill_verified=False,
                   outcome='UNKNOWN_ACCOUNT_RESET',net_pnl_usdt=None,strategy_evaluation_eligible=False,
                   evidence=facts,exchange_writes=0)
        owner['account_reset']=reset
        owner.setdefault('execution_incident',{'stage':'HUMAN_DEMO_ACCOUNT_RESET','reason':'exit_cash_unverified_after_wallet_reset'})
        encoded=json.dumps(owner,sort_keys=True,allow_nan=False)
        changed=db.execute('UPDATE reservations SET state=?,payload=? WHERE candidate=? AND state=? AND payload=?',
                           (STATE,encoded,CID,row[0],row[1])).rowcount
        if changed!=1:raise ValueError('compare_and_swap_failed')
        db.commit()
        return dict(state=STATE,changed=True,candidate=CID,operation_id=operation,
                    owner_before_sha256=digest(row[1].encode()),owner_after_sha256=digest(encoded.encode()),
                    exit_fill_verified=False,net_pnl_usdt=None,evaluation_eligible=False)
    except BaseException:
        if db.in_transaction:db.rollback()
        raise

def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--rollback',type=Path);a=p.parse_args()
    if not a.execute:raise ValueError('explicit_execute_required')
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_bytes())
    gateway=DemoGateway(settings)
    original_request=gateway.client._request
    def reads_only(method,*args,**kwargs):
        if method.upper()!='GET':raise ValueError('exchange_writes_forbidden_in_reset_reconciliation')
        return original_request(method,*args,**kwargs)
    gateway.client._request=reads_only
    path=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with existing_writer_lock(wait_seconds=20) as acquired:
        if not acquired:raise ValueError('existing_v4_writer_busy_retry_later')
        if a.rollback:
            backup=a.rollback.resolve()
            if backup.parent!=ROOT/'backups' or not backup.name.startswith('human_demo_reset_20261018T'):raise ValueError('rollback_scope')
            receipt=json.loads((backup/'committed_reset_receipt.json').read_bytes())
            account=gateway.account(deadline_ms=ms()+15000)
            account.update(algo_orders=data(gateway.client.open_algo_orders()),exact_position=gateway.position('ZKUSDT'),observed_at_ms=ms())
            validate_flat(account,ms())
            with closing(sqlite3.connect((backup/'reservations_before.sqlite3').as_uri()+'?mode=ro',uri=True)) as saved:
                before=saved.execute('SELECT state,payload FROM reservations WHERE candidate=?',(CID,)).fetchone()
            validate_owner(before[0],json.loads(before[1]))
            with closing(sqlite3.connect(path,timeout=2,isolation_level=None)) as db:
                db.execute('PRAGMA synchronous=FULL');db.execute('BEGIN IMMEDIATE')
                row=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(CID,)).fetchone()
                if row[0]!=STATE or digest(row[1].encode())!=receipt['owner_after_sha256']:raise ValueError('rollback_owner_drift')
                if db.execute('SELECT COUNT(*) FROM reservations WHERE state IN (?,?,?,?)',ACTIVE).fetchone()[0]:raise ValueError('rollback_active_owners')
                db.execute('UPDATE reservations SET state=?,payload=? WHERE candidate=?',(before[0],before[1],CID));db.commit()
            print(json.dumps({'rolled_back':True,'restored_recovery_pause_expected':True,'exchange_writes':0}));return
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_bytes())
        if (status['state']!='ENTRY_PAUSED_RECOVERY_REQUIRED' or status['orders_enabled'] is not False
                or not 0<=ms()-status['generated_at_ms']<=10000):raise ValueError('fresh_recovery_pause_required')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
            row=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(CID,)).fetchone()
        if row is None:raise ValueError('owner_missing')
        validate_owner(row[0],json.loads(row[1]))
        now=datetime.now(timezone.utc);operation='human_demo_reset_'+now.strftime('%Y%m%dT%H%M%SZ')
        backup=ROOT/'backups'/operation;backup.mkdir(exist_ok=False)
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as original,closing(sqlite3.connect(backup/'reservations_before.sqlite3')) as saved:
            original.backup(saved)
        with closing(sqlite3.connect((backup/'reservations_before.sqlite3').as_uri()+'?mode=ro',uri=True)) as saved:
            if saved.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('backup_integrity')
            if saved.execute('SELECT state,payload FROM reservations WHERE candidate=?',(CID,)).fetchone()!=row:raise ValueError('backup_owner_mismatch')
        atomic_json(backup/'owner_before.json',dict(candidate=CID,state=row[0],payload=json.loads(row[1])))
        shutil.copy2(__file__,backup/'reconcile_demo_wallet_reset_20261018.py')
        facts=[]
        try:
            for _ in range(2):
                deadline=ms()+15000
                account=gateway.account(deadline_ms=deadline)
                with gateway.client.read_deadline(deadline):
                    algos=data(gateway.client.open_algo_orders())
                    position=gateway.position('ZKUSDT')
                observation=dict(account,algo_orders=algos,exact_position=position,observed_at_ms=ms())
                validate_flat(observation,ms());facts.append(observation)
            atomic_json(backup/'prepared_reset_evidence.json',dict(operation_id=operation,authorization=AUTHORIZATION,facts=facts,
                owner_before_sha256=digest(row[1].encode()),backup_database_sha256=digest((backup/'reservations_before.sqlite3').read_bytes()),
                financial_policy_sha256=digest((ROOT/'execution_layer_v4/config/successor_evaluation_v2.json').read_bytes())))
            with closing(sqlite3.connect(path,timeout=2,isolation_level=None)) as db:
                result=archive(db,facts=facts,now=ms(),operation=operation,backup=backup)
            atomic_json(backup/'committed_reset_receipt.json',result)
            print(json.dumps(dict(result,backup_host=str(backup).replace('/srv/ai-server','/mnt/SlotEng/Project'),
                config_changed=False,engine_restart=False,exchange_writes=0)))
        finally:gateway.pool.shutdown(wait=True)
if __name__=='__main__':main()
