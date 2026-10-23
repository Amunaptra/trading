"""Real SQLite claim/recovery and real manager apply; no exchange authority."""
import copy
import json
from decimal import Decimal
from pathlib import Path
import shutil
import unittest
from unittest.mock import Mock, patch

from execution_layer_v4 import profit_lock_mirror_once as manager
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.src import successor_stop_moves_v2 as moves
from execution_layer_v4.tests import test_successor_dispatch_v2 as fixtures


class StopMoveTests(unittest.TestCase):
    def case(self, side='long'):
        fixture = fixtures.DispatcherTests()
        fixture.addCleanup = self.addCleanup
        args, ledger, reservation, gateway, clock, dispatcher = fixture.setup_case(side)
        self.assertEqual(dispatcher.dispatch_reserved(reservation)['status'], 'PROTECTED_OPEN')
        path = ledger.path.parent/'successor_reservations_v2.sqlite3'
        shutil.copy2(ledger.path, path); ledger = SuccessorReservations(path)
        owner = ledger.active()[0]; entry = owner['entry_order']
        stop = dict(algoId=1, clientAlgoId='original_stop', symbol=entry['symbol'],
            side='SELL' if side == 'long' else 'BUY', positionSide='BOTH', reduceOnly=True,
            orderType='STOP_MARKET', algoStatus='NEW', quantity=entry['executedQty'],
            triggerPrice=str(Decimal(entry['avgPrice'])*Decimal('.98' if side == 'long' else '1.02')),
            workingType='MARK_PRICE')
        target = dict(stop, algoId=2, clientAlgoId='original_target', orderType='TAKE_PROFIT_MARKET')
        ledger.save_protection(candidate_id=owner['candidate_id'], orders=[stop, target])
        position = dict(gateway.pos, markPrice=str(Decimal(entry['avgPrice'])*Decimal('1.04' if side == 'long' else '.96')))
        request = dict(symbol=entry['symbol'], side=stop['side'], type='STOP_MARKET',
            triggerPrice=str(Decimal(entry['avgPrice'])*Decimal('1.01' if side == 'long' else '.99')),
            workingType='MARK_PRICE', positionSide='BOTH', quantity=entry['executedQty'], reduceOnly='true')
        identity = dict(candidate_id=owner['candidate_id'], entry_order_id=entry['orderId'])
        meta = dict(identity, engine='cpc_successor_entry_v2')
        row = dict(symbol=entry['symbol'], side=side, positionAmt=position['positionAmt'],
            markPrice=position['markPrice'], current_stop=stop['triggerPrice'],
            effective_stop_breach=stop['triggerPrice'], current_stop_order=stop, plan_meta=meta,
            lifecycle={}, profit_lock={'recommended_stop_update': {'new_stop': request['triggerPrice'], 'reason': 'test'}})
        client = Mock(); client.has_credentials.return_value = True
        observed = {}
        def submit(sent):
            # Durable claim MUST exist at the point of transport, before ACK.
            pending = SuccessorReservations(path).active()[0]['pending_stop_move']
            self.assertEqual(sent, pending['request'])
            observed.update(sent, algoId=98, algoStatus='NEW', orderType=sent['type'])
            return {'ok': True, 'data': dict(observed)}
        client.submit_algo_order.side_effect = submit
        client.signed_get.side_effect = lambda *a, **kw: {'ok': True, 'data': dict(observed)} if observed else {'ok': False, 'error': {'code': -2013}}
        return ledger, identity, meta, position, request, row, client, observed

    def claim(self, ledger, identity, request, position):
        return ledger.claim_stop_move(**identity, request=request, position=position, now_ms=100000)

    def test_commit_before_post_and_preserves_plan_tp_and_initial_stop_both_sides(self):
        for side in ('long', 'short'):
            ledger, identity, meta, pos, req, row, client, order = self.case(side)
            before = copy.deepcopy(ledger.active()[0])
            cid, submit, verification = moves.submit_once(client, ledger, **identity, request=req, position=pos)
            saved = ledger.active()[0]
            self.assertTrue(verification['ok']); self.assertTrue(cid.startswith('v4pl_'))
            self.assertNotIn('pending_stop_move', saved)
            self.assertEqual(saved['verified_protection'], before['verified_protection'])
            self.assertEqual(saved['intent'], before['intent']); self.assertEqual(saved['binding'], before['binding'])
            self.assertEqual({r['algoId'] for r in saved['protection_history']}, {1, 2, 98})
            client.submit_algo_order.assert_called_once(); client.cancel_algo_order.assert_not_called()

    def test_unknown_response_never_resubmits_after_reopen_or_changed_recommendation(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        client.submit_algo_order.side_effect = TimeoutError('unknown')
        with self.assertRaises(ValueError): moves.submit_once(client, ledger, **identity, request=req, position=pos)
        pending = copy.deepcopy(ledger.active()[0]['pending_stop_move'])
        restarted = SuccessorReservations(ledger.path)
        for _ in range(3):
            with self.assertRaises(ValueError):
                moves.submit_once(client, restarted, **identity, request=dict(req, triggerPrice=str(Decimal(req['triggerPrice'])+1)), position=pos)
        self.assertEqual(restarted.active()[0]['pending_stop_move'], pending)
        client.submit_algo_order.assert_called_once(); client.cancel_algo_order.assert_not_called()

    def reject(self, client):
        client.submit_algo_order.side_effect = None
        client.submit_algo_order.return_value = dict(ok=False, http_status=400, error=dict(code=-2021))

    def test_explicit_rejection_durable_both_sides_preserves_geometry_no_lookup(self):
        for side in ('long', 'short'):
            ledger, identity, meta, pos, req, row, client, order = self.case(side)
            before = copy.deepcopy(ledger.active()[0]); self.reject(client)
            cid, submit, verified = moves.submit_once(client, ledger, **identity, request=req, position=pos)
            saved = SuccessorReservations(ledger.path).active()[0]
            self.assertFalse(verified['ok']); self.assertEqual(verified['matched_by'], 'explicit_rejection')
            self.assertNotIn('pending_stop_move', saved)
            self.assertEqual(saved['last_stop_move']['state'], 'REJECTED')
            self.assertEqual(saved['rejected_stop_moves'][0]['request']['clientAlgoId'], cid)
            for key in ('intent', 'binding', 'verified_protection'):
                self.assertEqual(saved[key], before[key])
            client.signed_get.assert_not_called(); client.cancel_algo_order.assert_not_called()

    def test_same_rejected_recommendation_not_resubmitted_after_restart(self):
        ledger, identity, meta, pos, req, row, client, order = self.case(); self.reject(client)
        first = moves.submit_once(client, ledger, **identity, request=req, position=pos)
        for _ in range(3):
            result = moves.submit_once(client, SuccessorReservations(ledger.path), **identity, request=req, position=pos)
            self.assertEqual(result[0], first[0]); self.assertFalse(result[2]['ok'])
        client.submit_algo_order.assert_called_once(); client.signed_get.assert_not_called()

    def test_changed_recommendation_after_rejection_uses_new_identity_and_recovers(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        accept = client.submit_algo_order.side_effect; self.reject(client)
        first = moves.submit_once(client, ledger, **identity, request=req, position=pos)
        client.submit_algo_order.side_effect = accept
        second = moves.submit_once(client, ledger, **identity,
            request=dict(req, triggerPrice=str(Decimal(req['triggerPrice'])+Decimal('.001'))), position=pos)
        self.assertNotEqual(first[0], second[0]); self.assertTrue(second[2]['ok'])
        self.assertEqual(client.submit_algo_order.call_count, 2)
        self.assertEqual(len(ledger.active()[0]['rejected_stop_moves']), 1)

    def test_unknown_or_conflicting_rejection_never_clears_pending(self):
        for response in (dict(ok=False, error=dict(code=-2021)),
                dict(ok=False, http_status=503, error=dict(code=-2021)),
                dict(ok=False, http_status=400, error=dict(code=-1007)),
                dict(ok=False, http_status=400, error=dict(code=-2013)),
                dict(ok=False, http_status=400, error=dict(code=-2021), data=dict(algoId=98)),
                dict(ok=False, http_status=400, error=dict(code=-2021), algoId=98)):
            ledger, identity, meta, pos, req, row, client, order = self.case()
            client.submit_algo_order.side_effect = None; client.submit_algo_order.return_value = response
            with self.assertRaises(ValueError):
                moves.submit_once(client, ledger, **identity, request=req, position=pos)
            self.assertEqual(ledger.active()[0]['pending_stop_move']['state'], 'SUBMITTING')
            self.assertNotIn('rejected_stop_moves', ledger.active()[0])
            client.cancel_algo_order.assert_not_called()

    def test_rejection_commit_failure_stays_pending_and_never_retries(self):
        ledger, identity, meta, pos, req, row, client, order = self.case(); self.reject(client)
        with patch.object(moves, 'record_rejection', side_effect=OSError('disk')):
            with self.assertRaises(OSError): moves.submit_once(client, ledger, **identity, request=req, position=pos)
        with self.assertRaises(ValueError):
            moves.submit_once(client, SuccessorReservations(ledger.path), **identity, request=req, position=pos)
        client.submit_algo_order.assert_called_once()
        self.assertIn('pending_stop_move', ledger.active()[0])

    def test_rejection_cannot_clear_a_different_claim(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        pending = self.claim(ledger, identity, req, pos)['pending']
        self.reject(client)
        with self.assertRaises(ValueError): moves.record_rejection(ledger, **identity,
            pending=dict(pending, sequence=999), response=client.submit_algo_order.return_value)
        self.assertEqual(ledger.active()[0]['pending_stop_move'], pending)

    def test_actual_manager_explicit_rejection_is_not_applied_and_keeps_old_stop(self):
        ledger, identity, meta, pos, req, row, client, order = self.case(); self.reject(client)
        result = self.apply(ledger, pos, row, client)
        self.assertFalse(result[-1]['applied'])
        self.assertEqual(result[-1]['verification']['matched_by'], 'explicit_rejection')
        self.assertNotIn('pending_stop_move', ledger.active()[0])
        client.submit_algo_order.assert_called_once(); client.cancel_algo_order.assert_not_called()

    def test_crash_before_transport_is_recovery_only_and_keeps_old_stop(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        first = self.claim(ledger, identity, req, pos)
        second = self.claim(SuccessorReservations(ledger.path), identity, req, pos)
        self.assertTrue(first['first_attempt']); self.assertFalse(second['first_attempt'])
        with self.assertRaises(ValueError): moves.submit_once(client, ledger, **identity, request=req, position=pos)
        client.submit_algo_order.assert_not_called(); client.cancel_algo_order.assert_not_called()

    def test_lost_ack_recovers_exact_order_without_second_post(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        original = client.submit_algo_order.side_effect
        def lost(sent):
            original(sent)
            raise TimeoutError('response lost after accepted')
        client.submit_algo_order.side_effect = lost
        result = moves.submit_once(client, ledger, **identity, request=req, position=pos)
        self.assertTrue(result[2]['ok']); client.submit_algo_order.assert_called_once()

    def test_immediate_trigger_is_owned_but_not_claimed_as_active_protection(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        original = client.submit_algo_order.side_effect
        def triggered(sent):
            response = original(sent); order.update(algoStatus='FINISHED', actualOrderId=991)
            return response
        client.submit_algo_order.side_effect = triggered
        result = moves.submit_once(client, ledger, **identity, request=req, position=pos)
        self.assertFalse(result[2]['ok'])
        self.assertEqual(ledger.active()[0]['protection_history'][-1]['actualOrderId'], 991)
        client.cancel_algo_order.assert_not_called()

    def test_foreign_geometry_or_entry_cannot_claim(self):
        for mutation in (dict(symbol='OTHERUSDT'), dict(positionAmt='0'), dict(positionSide='LONG'), dict(entryPrice='1')):
            ledger, identity, meta, pos, req, row, client, order = self.case()
            with self.assertRaises((ValueError, KeyError)):
                self.claim(ledger, identity, req, dict(pos, **mutation))
            self.assertNotIn('pending_stop_move', ledger.active()[0])
        with self.assertRaises(ValueError): self.claim(ledger, dict(identity, entry_order_id=999), req, pos)

    def test_foreign_cid_or_changed_stop_cannot_clear_pending(self):
        for mutation in (dict(clientAlgoId='foreign'), dict(triggerPrice='1'), dict(quantity='999'), dict(symbol='OTHERUSDT')):
            ledger, identity, meta, pos, req, row, client, order = self.case()
            pending = self.claim(ledger, identity, req, pos)['pending']
            obs = dict(pending['request'], algoId=98, algoStatus='NEW')
            with self.assertRaises(ValueError): ledger.observe_stop_move(**identity, order=dict(obs, **mutation))
            self.assertIn('pending_stop_move', ledger.active()[0])

    def test_existing_pending_identity_read_is_nonmutating_and_missing_db_not_created(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        pending = self.claim(ledger, identity, req, pos)['pending']; before = ledger.path.read_bytes()
        self.assertEqual(moves.read_pending(ledger.path, meta), pending)
        self.assertEqual(ledger.path.read_bytes(), before)
        missing = ledger.path.parent/'missing.sqlite'
        self.assertIsNone(moves.read_pending(missing, meta)); self.assertFalse(missing.exists())

    def apply(self, ledger, pos, row, client):
        settings = dict(runtime_dir=str(ledger.path.parent), apply_stop_update_enabled=True,
            profit_lock_mirror={'apply_stop_update': True})
        live = dict(ok=True, row=pos, quantity=abs(Decimal(pos['positionAmt'])), markPrice=pos['markPrice'])
        with patch.object(manager, 'ROOT', ledger.path.parent), patch.object(manager, 'BinanceClient', return_value=client), \
                patch.object(manager, 'live_position_context', return_value=live), \
                patch.object(manager, 'recover_rejected_managed_algos', return_value=[]):
            return manager.apply_recommended_stop_updates(settings, [row], {row['symbol']: {'tick_size': Decimal('.000001')}})

    def test_actual_manager_apply_uses_committed_claim_and_does_not_cancel_original(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        result = self.apply(ledger, pos, row, client)
        self.assertTrue(result[-1]['applied'], result)
        self.assertNotIn('pending_stop_move', ledger.active()[0])
        client.submit_algo_order.assert_called_once(); client.cancel_algo_order.assert_not_called()

    def test_actual_manager_recovers_without_recommendation_or_resubmit(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        pending = self.claim(ledger, identity, req, pos)['pending']
        order.update(pending['request'], algoId=98, algoStatus='NEW')
        row['profit_lock'] = {}
        result = self.apply(ledger, pos, row, client)
        self.assertEqual(result[0]['event_type'], 'profit_lock.stop_move_recovery'); self.assertTrue(result[0]['ok'])
        client.submit_algo_order.assert_not_called(); client.cancel_algo_order.assert_not_called()

    def test_actual_manager_unknown_lookup_is_visible_and_does_not_resubmit(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        self.claim(ledger, identity, req, pos)
        result = self.apply(ledger, pos, row, client)
        self.assertEqual(result[0]['recovery_status'], 'PENDING_UNRESOLVED_KEEP_EXISTING_STOP')
        self.assertFalse(result[0]['applied']); client.submit_algo_order.assert_not_called()

    def test_preparation_schedules_recovery_even_without_new_recommendation(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        self.claim(ledger, identity, req, pos)
        client.position_risk.return_value = {'ok': True, 'data': [pos]}
        client.all_algo_orders.return_value = {'ok': True, 'data': []}
        mirror = dict(row, status='mirrored', profit_lock={})
        original = dict(row, position=pos)
        with patch.object(manager, 'BinanceClient', return_value=client), \
                patch.object(manager, 'mirror_row', return_value=mirror):
            prepared, actionable, errors = manager.prepare_management_rows(
                {'runtime_dir': str(ledger.path.parent)}, [original], {})
        self.assertEqual(errors, []); self.assertEqual(prepared, actionable)
        self.assertEqual(len(actionable), 1); client.submit_algo_order.assert_not_called()

    def test_gateway_owns_immediately_triggered_pending_stop_and_cleans_originals(self):
        from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
        ledger, identity, meta, pos, req, row, client, order = self.case()
        pending = self.claim(ledger, identity, req, pos)['pending']
        owner = ledger.active()[0]
        triggered = dict(pending['request'], algoId=98, algoStatus='FINISHED', actualOrderId=991)
        orders = {r['algoId']: copy.deepcopy(r) for r in owner['verified_protection']}
        orders[98] = triggered
        child = dict(orderId=991, symbol=req['symbol'], side=req['side'], positionSide='BOTH',
            status='FILLED', reduceOnly=True, executedQty=req['quantity'], origQty=req['quantity'])
        gateway = DemoGateway.__new__(DemoGateway); gateway.client = Mock()
        def get(path, params):
            if path.endswith('/order'): return {'ok': True, 'data': child}
            identity = params.get('algoId', 98)
            return {'ok': True, 'data': copy.deepcopy(orders[identity])}
        gateway.client.demo_get.side_effect = get
        gateway.parallel = lambda tasks, **kw: ({k: fn() for k, fn in tasks.items()}, {})
        gateway.lookup = Mock(return_value={'status': 'NOT_FOUND'})
        gateway.position = Mock(return_value=dict(pos, positionAmt='0'))
        def cancel(symbol, algo_id):
            orders[algo_id]['algoStatus'] = 'CANCELED'
            return {'ok': True}
        gateway.client.cancel_algo_order.side_effect = cancel
        evidence = gateway.owned_exit_evidence(owner)
        self.assertEqual(evidence['owned_order_ids'], [991])
        self.assertEqual(evidence['orders'], [child])
        cleaned = gateway.cleanup_owned_protection(owner)
        self.assertEqual(cleaned['owned_order_ids'], [991])
        self.assertEqual(gateway.client.cancel_algo_order.call_count, 2)
        self.assertIn('pending_stop_move', ledger.active()[0])  # Read-side does not rewrite ownership.
        gateway.client.submit_algo_order.assert_not_called()

    def test_gateway_unresolved_pending_does_not_authorize_cleanup(self):
        from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
        ledger, identity, meta, pos, req, row, client, order = self.case()
        self.claim(ledger, identity, req, pos)
        gateway = DemoGateway.__new__(DemoGateway); gateway.client = Mock()
        gateway.client.demo_get.return_value = {'ok': False, 'error': {'code': -2013}}
        gateway.position = Mock(return_value=dict(pos, positionAmt='0'))
        with self.assertRaises(ValueError): gateway.cleanup_owned_protection(ledger.active()[0])
        gateway.client.cancel_algo_order.assert_not_called()
        self.assertEqual(len(ledger.active()), 1)


if __name__ == '__main__': unittest.main()
