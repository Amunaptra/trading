"""One real Demo entry-process death and distinct-process exact-ID recovery.

Engineering cohort only. Does NOT restart production manager or NAS. Parent
retains the existing V4 write lock across all children, recovery and cleanup.
Observation timeouts never kill/restart a child or repeat a financial write.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path('/srv/ai-server/trading')
BACKUP = ROOT / 'backups/successor_dns_20261008T113628Z'
SYMBOL = 'ETHUSDT'
KIND = 'ACTUAL_DEMO_ABRUPT_ENTRY_PROCESS_ENGINEERING_ONLY'


def validate_stage(path):
    path = Path(path)
    receipt = load(path.with_name('staging-proof.json'))
    if (receipt.get('passed') is not True or receipt.get('test_count') != 22
            or receipt.get('network') != 'none' or receipt.get('canonical_code_changed') is not False
            or receipt.get('helper_sha256') != hashlib.sha256(path.read_bytes()).hexdigest()):
        raise ValueError('exact_networknone_22test_helper_stage_required')


def writer_pids(process_rows):
    expected = ['python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2', '--root', str(ROOT)]
    return [pid for pid, command in process_rows if command == expected]


def singleton_owner(lines, identity):
    matches = []
    for line in lines.splitlines():
        parts = line.split()
        if len(parts) != 8 or parts[1:4] != ['FLOCK', 'ADVISORY', 'WRITE']:
            continue
        try:
            major, minor, inode = parts[5].split(':')
            key = int(major, 16), int(minor, 16), int(inode)
            pid = int(parts[4])
        except (ValueError, TypeError):
            continue
        if key == identity and pid > 0:
            matches.append(pid)
    if len(matches) != 1:
        raise ValueError('exact_singleton_flock_owner_required')
    return matches[0]


def require_manager_namespace():
    """The established writer lock is container-local, never cross-container.

    Maintenance must run beside the actual singleton consumer. This detects
    the wrong sync/host namespace BEFORE activation or exchange mutations.
    Never print arbitrary process command lines or environment values.
    """
    rows = []
    for folder in Path('/proc').iterdir():
        if not folder.name.isdigit():
            continue
        try:
            with (folder / 'cmdline').open('rb') as stream:
                raw = stream.read(4097)
            if len(raw) <= 4096:
                rows.append((int(folder.name), raw.decode().rstrip('\0').split('\0')))
        except (OSError, UnicodeError):
            continue
    matches = writer_pids(rows)
    try:
        stat = Path('/tmp/successor-v4-consumer-v2.lock').stat()
        owner = singleton_owner(Path('/proc/locks').read_text(),
                                (os.major(stat.st_dev), os.minor(stat.st_dev), stat.st_ino))
    except (OSError, ValueError):
        raise ValueError('run_probe_inside_actual_v4_manager_namespace') from None
    if owner not in matches:
        raise ValueError('run_probe_inside_actual_v4_manager_namespace')
    if os.readlink('/proc/self/ns/mnt') != os.readlink('/proc/' + str(owner) + '/ns/mnt'):
        raise ValueError('actual_writer_mount_namespace_required')
    return owner


def load(path):
    return json.loads(Path(path).read_text())


def validate_control(path, proof, parent_pid):
    if (Path(path).resolve().parent != ROOT / 'research_lab/reports'
            or proof.get('test_kind') != KIND or proof.get('economic_validation') is not False
            or proof.get('parent_pid') != parent_pid
            or proof.get('symbol') != SYMBOL or proof.get('source_backup') != str(BACKUP)):
        raise ValueError('exact_live_parent_demo_crash_control_required')


def guard_write(role, method, base, path, params, expected_entry):
    from execution_layer_v4.src.successor_demo_transport_v2 import DEMO
    if base != DEMO:
        raise RuntimeError('crash_probe_demo_only')
    if method == 'GET':
        return
    if role == 'verify':
        raise RuntimeError('second_recovery_read_only')
    if not isinstance(params, dict) or params.get('symbol') != SYMBOL:
        raise RuntimeError('crash_probe_exact_symbol_only')
    if role == 'entry':
        if method == 'POST' and path in ('/fapi/v1/leverage', '/fapi/v1/marginType'):
            return
        if method == 'POST' and path == '/fapi/v1/order' and params.get('newClientOrderId') == expected_entry:
            if params.get('reduceOnly') not in (None, False, 'false') or params.get('type') != 'LIMIT':
                raise RuntimeError('exact_original_limit_entry_required')
            return
    elif role == 'recover':
        if method == 'POST' and path == '/fapi/v1/algoOrder' and params.get('reduceOnly') in (True, 'true'):
            return
        if (method == 'POST' and path == '/fapi/v1/order'
                and params.get('reduceOnly') in (True, 'true') and params.get('type') == 'MARKET'):
            return  # Existing authenticated owned emergency-close route only.
        if method == 'DELETE' and path in ('/fapi/v1/order', '/fapi/v1/algoOrder'):
            return
    raise RuntimeError('crash_probe_write_role_forbidden')


def wait_same_child(child):
    """A wait timeout is observation, NOT permission to kill or relaunch."""
    while True:
        try:
            return child.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            print(json.dumps(dict(status='SAME_CHILD_STILL_RUNNING', pid=child.pid)), flush=True)


def financial_key(method, path, params):
    identity = (params.get('newClientOrderId') if path == '/fapi/v1/order' else
                params.get('clientAlgoId', params.get('algoId')) if path == '/fapi/v1/algoOrder' else path)
    if identity is None:
        raise RuntimeError('financial_write_identity_required')
    return method, path, identity


def run_child(role, control):
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                              '--child', role, '--control', str(control)],
                             cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = wait_same_child(child)
    # Child output contains only explicit safety statuses. Preserve it durably.
    return dict(pid=child.pid, returncode=child.returncode, output=out[-4000:], error=err[-4000:])


def child_main(role, control):
    from execution_layer_v4.successor_demo_consumer_v2 import Consumer, atomic, write_lock
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway, milliseconds
    from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from tools.test_successor_parallel_demo import validate_installed
    validate_stage(Path(__file__))
    require_manager_namespace()
    proof = load(control)
    validate_control(control, proof, os.getppid())
    validate_installed(ROOT, BACKUP)
    with write_lock() as acquired:
        if acquired:
            raise ValueError('parent_must_retain_shared_v4_write_lock')
    if load(ROOT / 'execution_layer_v4/config/successor_demo_activation_v2.json') != proof['paused_policy']:
        raise ValueError('exact_paused_policy_required')
    plan = proof['plan']
    if (plan.get('synthetic_test') is not True or plan.get('economic_validation') is not False
            or plan.get('symbol') != SYMBOL):
        raise ValueError('exact_synthetic_crash_plan_required')
    if role == 'entry':
        original_start = DemoGateway.start_quotes
        with patch.object(DemoGateway, 'start_quotes', lambda self, unused: original_start(self, [SYMBOL])):
            consumer = Consumer(ROOT)
        gateway = consumer.gateway
    else:
        gateway = DemoGateway(load(ROOT / 'execution_layer_v4/config/settings.json'))
        ledger = SuccessorReservations(ROOT / 'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    writes = []
    original_request = gateway.client._request
    expected = 'csv2_' + plan['candidate_id'][:30]
    def scoped(method, base, path, params=None, signed=False):
        guard_write(role, method, base, path, params, expected)
        if method != 'GET':
            key = financial_key(method, path, params)
            if key in [tuple(w['key']) for w in writes]:
                raise RuntimeError('second_same_financial_write_forbidden')
            writes.append(dict(key=key, method=method, path=path, at_ms=milliseconds()))
        return original_request(method, base, path, params=params, signed=signed)
    gateway.client._request = scoped
    output = Path(control).with_name(Path(control).stem + '_' + role + '.json')
    if output.exists():
        raise ValueError('child_result_exists_no_relaunch')
    if role == 'entry':
        submit = gateway.submit_entry
        def crash_after_submit(request):
            response = submit(request)
            atomic(output, dict(pid=os.getpid(), parent_pid=os.getppid(),
                status='ABRUPT_EXIT_AFTER_SINGLE_ACTUAL_ENTRY_CALL', at_ms=milliseconds(),
                acknowledged_ok=response.get('ok') is True, writes=writes,
                candidate_id=plan['candidate_id'], protection_called=False))
            os._exit(91)
        gateway.submit_entry = crash_after_submit
        result = consumer.prepare_and_dispatch(plan, policy=proof['test_policy'], synthetic_test=True)
        atomic(output, dict(pid=os.getpid(), status='ENTRY_DID_NOT_REACH_CRASH_BOUNDARY',
                            result=result, writes=writes))
        raise SystemExit(2)
    rows = [r for r in ledger.active() if r['candidate_id'] == plan['candidate_id']]
    if len(rows) != 1:
        raise ValueError('exact_durable_crash_reservation_required')
    dispatcher = DemoDispatcher(ledger, gateway, ROOT / 'execution_layer_v4/runtime/order_intents.jsonl', milliseconds)
    result = dispatcher.recover(rows[0])
    atomic(output, dict(pid=os.getpid(), parent_pid=os.getppid(), result=result,
                        writes=writes, at_ms=milliseconds(), candidate_id=plan['candidate_id']))
    gateway.pool.shutdown(wait=True)
    if result.get('status') != 'PROTECTED_OPEN':
        raise SystemExit(2)


def main():
    from execution_layer_v4.successor_demo_consumer_v2 import Consumer, atomic
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway, milliseconds
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import validate_installed, flat_capacity_boundary, warm_ticks, make_plan
    from tools.test_successor_full_universe_demo import cleanup_owned_test
    from tools.successor_demo_probe_warmup import warm_quote
    validate_stage(Path(__file__))
    writer_pid = require_manager_namespace()
    validate_installed(ROOT, BACKUP)
    original_start = DemoGateway.start_quotes
    with patch.object(DemoGateway, 'start_quotes', lambda self, unused: original_start(self, [SYMBOL])):
        consumer = Consumer(ROOT)
    gateway = consumer.gateway
    original = consumer.activation()
    if original.get('mode') != 'ACTIVE_DEMO' or original.get('orders_enabled') is not True:
        raise ValueError('original_active_demo_required')
    warm_quote(gateway, SYMBOL)
    ticks = warm_ticks(gateway.client, [SYMBOL])
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = ROOT / 'backups' / ('successor_process_crash_demo_' + stamp)
    backup.mkdir()
    shutil.copy2(Path(__file__), backup / Path(__file__).name)
    control = ROOT / 'research_lab/reports' / (backup.name + '.json')
    proof = dict(test_kind=KIND, economic_validation=False, parent_pid=os.getpid(),
        symbol=SYMBOL, source_backup=str(BACKUP), status='PREFLIGHT',
        original_policy=original, paused_policy=dict(original, orders_enabled=False),
        test_policy=dict(original, mode='CONTROLLED_DEMO_TEST', orders_enabled=True),
        production_process_restarted=False, original_policy_restored_exact=False)
    proof['actual_writer_pid'] = writer_pid
    policy_path = ROOT / 'execution_layer_v4/config/successor_demo_activation_v2.json'
    with maintenance_lock():
        flat_capacity_boundary(gateway, consumer.ledger.active())
        if consumer.activation() != original:
            raise ValueError('activation_changed_before_pause')
        atomic(backup / 'activation.json', original)
        atomic(policy_path, proof['paused_policy'])
        boundary = (milliseconds() // 300000 + 1) * 300000
        proof.update(status='PAUSED_WAITING_REAL_CLOSE', boundary_ms=boundary)
        atomic(control, proof)
    print(json.dumps(dict(report=str(control), status=proof['status'], boundary_ms=boundary)), flush=True)
    while milliseconds() < boundary - 8000:
        time.sleep(.2)
    plan = None
    with maintenance_lock():
        try:
            validate_installed(ROOT, BACKUP)
            if consumer.activation() != proof['paused_policy']:
                raise ValueError('paused_policy_drift')
            flat_capacity_boundary(gateway, consumer.ledger.active())
            while milliseconds() < boundary:
                time.sleep(.05)
            quote = gateway.market(SYMBOL, deadline_ms=boundary + 14000)
            plan = make_plan(consumer, SYMBOL, 'short', boundary, quote, ticks[SYMBOL], milliseconds())
            proof.update(plan=plan, status='ENTRY_CHILD_STARTED')
            atomic(control, proof)
            entry = run_child('entry', control)
            proof['entry_child'] = entry
            atomic(control, proof)
            if entry['returncode'] != 91:
                raise ValueError('entry_crash_boundary_not_proven')
            entry_proof = load(control.with_name(control.stem + '_entry.json'))
            if (entry_proof.get('candidate_id') != plan['candidate_id']
                    or sum(w['path'] == '/fapi/v1/order' for w in entry_proof['writes']) != 1):
                raise ValueError('single_actual_entry_attempt_not_proven')
            proof['after_crash_state'] = [dict(candidate_id=r['candidate_id'], state=r['state'],
                verified_protection=bool(r.get('verified_protection'))) for r in consumer.ledger.active()]
            if proof['after_crash_state'] != [dict(candidate_id=plan['candidate_id'], state='SUBMITTING', verified_protection=False)]:
                raise ValueError('durable_unknown_submit_gap_not_proven')
            recovery = run_child('recover', control)
            proof['recovery_child'] = recovery
            atomic(control, proof)
            if recovery['returncode']:
                raise ValueError('distinct_process_protection_recovery_failed')
            verify = run_child('verify', control)
            proof['verify_child'] = verify
            if verify['returncode']:
                raise ValueError('second_read_only_recovery_failed')
            if len({entry['pid'], recovery['pid'], verify['pid'], os.getpid()}) != 4:
                raise ValueError('distinct_os_processes_required')
            proof['status'] = 'ACTUAL_DEMO_PROCESS_CRASH_RECOVERY_PROTECTED'
        except Exception as exc:
            proof.update(status='TEST_FAILED_ENTRIES_PAUSED', error_type=type(exc).__name__,
                         error_code=str(exc)[:160] if isinstance(exc, ValueError) else 'UNEXPECTED_ERROR')
        finally:
            if plan is not None:
                instance = SimpleNamespace(full_test_plan=plan, ledger=consumer.ledger,
                                           gateway=gateway, full_test_cancel_attempts=set())
                try:
                    cleanup = cleanup_owned_test(instance)
                except Exception as exc:
                    cleanup = dict(status='CLEANUP_UNCERTAIN_NO_RETRY', error_type=type(exc).__name__)
                proof['cleanup'] = cleanup
            atomic(control, proof)
        if (proof.get('cleanup', {}).get('status') == 'OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'
                and not consumer.ledger.active()):
            flat_capacity_boundary(gateway, consumer.ledger.active())
            if consumer.activation() != proof['paused_policy']:
                raise ValueError('policy_drift_no_restore')
            atomic(policy_path, original)
            proof['original_policy_restored_exact'] = True
        passed = (proof['status'] == 'ACTUAL_DEMO_PROCESS_CRASH_RECOVERY_PROTECTED'
                  and proof['original_policy_restored_exact'])
        proof.update(passed=passed, finished_at_ms=milliseconds())
        atomic(control, proof)
    print(json.dumps(dict(report=str(control), passed=passed, status=proof['status'],
                          policy_restored=proof['original_policy_restored_exact'])), flush=True)
    gateway.pool.shutdown(wait=True)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child', choices=('entry', 'recover', 'verify'))
    parser.add_argument('--control', type=Path)
    args = parser.parse_args()
    if args.child:
        if args.control is None:
            parser.error('child requires exact control')
        child_main(args.child, args.control)
    elif args.control is not None:
        parser.error('control is child-only')
    else:
        main()
