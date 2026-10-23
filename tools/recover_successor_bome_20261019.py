"""One user-authorized BOME recovery, inside existing manager V4 lock.

No reset of emergency claim, no strategy/config change, no non-reduceOnly order.
Every write is claimed durably BEFORE sending. Unknown writes never retry.
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time

ROOT = Path('/srv/ai-server/trading')
SYMBOL = 'BOMEUSDT'
CID = '95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00'
STOP = 1000000246666931
TP = 1000000246666938
TERMINAL = ('CANCELED', 'FINISHED', 'EXPIRED', 'REJECTED')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--expected-mount-namespace', required=True)
    parser.add_argument('--reduce-only-while-trigger-pending', action='store_true')
    args = parser.parse_args()
    if args.expected_mount_namespace.isdigit():
        args.expected_mount_namespace = 'mnt:['+args.expected_mount_namespace+']'
    # Host-root readlink of /proc/<docker-top canonical host PID>/ns/mnt is
    # supplied by the operator launcher. Container procfs denies sibling ns
    # readlink under its ptrace policy; do NOT disable that process protection.
    assert os.readlink('/proc/self/ns/mnt') == args.expected_mount_namespace
    from tools.successor_writer_namespace import singleton_owner
    lock = Path('/tmp/successor-v4-consumer-v2.lock').stat()
    pid = singleton_owner(Path('/proc/locks').read_text(),
                          (os.major(lock.st_dev), os.minor(lock.st_dev), lock.st_ino))
    assert Path(f'/proc/{pid}/cmdline').read_bytes().decode().rstrip('\0').split('\0') == [
        'python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2', '--root', str(ROOT)]
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    journal = ROOT/('backups/bome_operator_pending_close_20261019_v1' if args.reduce_only_while_trigger_pending
                    else 'backups/bome_operator_recovery_20261019_v1')
    if args.reduce_only_while_trigger_pending:
        previous = json.loads((ROOT/'backups/bome_operator_recovery_20261019_v1/recovery.json').read_text())
        assert previous['error'] == 'exact_algo_cancel_not_terminal_no_replacement'
        assert previous['actions'][0]['response']['error']['code'] == -2011
    journal.mkdir(exist_ok=True)
    state_path = journal/'recovery.json'
    if state_path.exists(): raise ValueError('immutable_operator_attempt_exists_no_repeat')
    state = dict(candidate=CID, symbol=SYMBOL, authorized_operator_recovery=True,
                 started_at_ms=int(time.time()*1000), consumer_pid=pid,
                 mount_namespace=args.expected_mount_namespace, actions=[], reads=[])
    atomic(state_path, state)
    client = DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    def record(): atomic(state_path, state)
    def get(label, path, params):
        response = client.demo_get(path, params)
        state['reads'].append(dict(label=label, received_at_ms=int(time.time()*1000), response=response))
        record()
        if not response.get('ok'): raise ValueError('exact_read_failed:'+label)
        return response['data']
    def lookup(client_id):
        response = client.demo_get('/fapi/v1/order', dict(symbol=SYMBOL, origClientOrderId=client_id))
        state['reads'].append(dict(label=client_id, received_at_ms=int(time.time()*1000), response=response)); record()
        return response
    def position():
        rows = get('position', '/fapi/v3/positionRisk', dict(symbol=SYMBOL))
        matches = [r for r in rows if r['symbol'] == SYMBOL and r['positionSide'] == 'BOTH']
        assert len(matches) == 1
        return matches[0]
    def claim(label, request):
        if any(a['label'] == label for a in state['actions']): raise ValueError('action_already_claimed')
        action = dict(label=label, request=request, claimed_at_ms=int(time.time()*1000), response=None)
        state['actions'].append(action); record()
        return action
    def cancel_owned(identity, expected_client):
        row = get('algo_before_cancel', '/fapi/v1/algoOrder', dict(algoId=identity))
        assert row['symbol'] == SYMBOL and row['clientAlgoId'] == expected_client
        if row['algoStatus'] not in TERMINAL:
            action = claim('cancel_'+str(identity), dict(symbol=SYMBOL, algoId=identity))
            action['response'] = client.cancel_algo_order(symbol=SYMBOL, algo_id=identity); record()
        for _ in range(6):
            row = get('algo_after_cancel', '/fapi/v1/algoOrder', dict(algoId=identity))
            if row['algoStatus'] in TERMINAL: return row
            time.sleep(.5)
        raise ValueError('exact_algo_cancel_not_terminal_no_replacement')
    try:
        with maintenance_lock():
            # Audit backup, NEVER restore this database as a rollback.
            db_path = ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
            with sqlite3.connect(db_path.as_uri()+'?mode=ro', uri=True) as source:
                raw = source.execute('SELECT payload FROM reservations WHERE candidate=?', (CID,)).fetchone()[0]
                with sqlite3.connect(journal/'reservations_before_evidence.sqlite3') as destination: source.backup(destination)
            owner = json.loads(raw); state['owner_before'] = owner; record()
            assert owner['symbol'] == SYMBOL and owner['entry_order']['orderId'] == 227296804
            for name in ('settings.json', 'successor_demo_activation_v2.json'):
                shutil.copy2(ROOT/'execution_layer_v4/config'/name, journal/name)
            initial = position()
            assert Decimal(initial['positionAmt']) == Decimal(owner['entry_order']['executedQty'])
            assert Decimal(initial['entryPrice']) == Decimal(owner['entry_order']['avgPrice'])
            assert get('mode', '/fapi/v1/positionSide/dual', {})['dualSidePosition'] is False
            pending = get('normal_orders_before', '/fapi/v1/openOrders', dict(symbol=SYMBOL))
            if pending: raise ValueError('unexpected_regular_order_requires_reconcile')
            old = lookup('sv2exit_227296804')
            assert not old.get('ok') and old.get('error', {}).get('code') == -2013
            if args.reduce_only_while_trigger_pending:
                # Explicit operator recovery may only REDUCE the unchanged
                # ONE_WAY position. Keep both original parents, never disable
                # reduceOnly or retry on uncertainty. An eventual old stop fill
                # can therefore reject/reduce this close, never reverse it.
                stopped = get('stuck_stop_exact', '/fapi/v1/algoOrder', dict(algoId=STOP))
                assert stopped['clientAlgoId'] == 'v4stop_BOMEUSDT_e69a4d562059'
                assert stopped['algoStatus'] == 'TRIGGERING'
                state['pending_stop_preserved'] = True; record()
            else:
                stopped = cancel_owned(STOP, 'v4stop_BOMEUSDT_e69a4d562059')
            actual = stopped.get('actualOrderId')
            if actual and int(actual) > 0:
                raise ValueError('stop_child_exists_reconcile_before_operator_post')
            for attempt in (1, 2):
                live = position()
                qty = Decimal(live['positionAmt'])
                if qty == 0: break
                assert qty == Decimal(owner['entry_order']['executedQty']) and Decimal(live['entryPrice']) == Decimal(initial['entryPrice'])
                client_id = ('op_bome_pending_227296804_' if args.reduce_only_while_trigger_pending
                             else 'op_bome_227296804_')+str(attempt)
                absent = lookup(client_id)
                assert not absent.get('ok') and absent.get('error', {}).get('code') == -2013
                request = dict(symbol=SYMBOL, side='SELL', type='MARKET', positionSide='BOTH',
                               reduceOnly='true', quantity=str(qty), newClientOrderId=client_id,
                               newOrderRespType='RESULT')
                action = claim('operator_reduce_only_close_'+str(attempt), request)
                action['response'] = client.submit_order(request); record()
                result = lookup(client_id)
                if result.get('ok'):
                    state['exit_order'] = result['data']; record()
                    if result['data']['status'] != 'FILLED': raise ValueError('operator_exit_not_full_no_retry')
                    break
                response = action['response']
                definitive = (response.get('ok') is False and response.get('http_status') == 400
                              and response.get('error', {}).get('code') == -2022
                              and result.get('error', {}).get('code') == -2013)
                if attempt == 1 and definitive and not args.reduce_only_while_trigger_pending:
                    # Separate explicit recovery step, only after a PROVEN
                    # rejection, not a retry of any unknown order outcome.
                    cancel_owned(TP, 'v4tp1_BOMEUSDT_e69a4d562059')
                    continue
                raise ValueError('operator_close_not_verified_no_retry')
            flat = position(); state['position_after'] = flat; record()
            assert Decimal(flat['positionAmt']) == 0, 'position_not_flat'
            cancel_owned(TP, 'v4tp1_BOMEUSDT_e69a4d562059')
            state['normal_orders_after'] = get('normal_after', '/fapi/v1/openOrders', dict(symbol=SYMBOL))
            state['algo_orders_after'] = get('algos_after', '/fapi/v1/openAlgoOrders', dict(symbol=SYMBOL))
            assert state['normal_orders_after'] == [] and state['algo_orders_after'] == []
            state['flat_and_cleanup_verified'] = True; record()
            # Existing consumer's external-close reconciliation owns canonical
            # closure/exclusion. Do not invent a strategy close or clear claim.
    except Exception as exc:
        state['error_type'] = type(exc).__name__; state['error'] = str(exc)[:180]; record()
        print(json.dumps(dict(journal=str(journal), error=state['error'], actions=state['actions'])), flush=True)
        raise
    print(json.dumps(dict(journal=str(journal), flat_and_cleanup_verified=True,
                         actions=state['actions'], canonical_reconciliation_pending=True)), flush=True)


if __name__ == '__main__': main()
