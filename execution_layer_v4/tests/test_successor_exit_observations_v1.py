import copy
from contextlib import closing
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from execution_layer_v4.src.successor_exit_observations_v1 import retain_exit_algo_observations
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.tests.test_successor_partial_exit_v2 import PartialExitTests


class ObservationTests(unittest.TestCase):
    def fixture(self):
        leg = dict(algoId=11, clientAlgoId='owned', symbol='ETHUSDT', orderType='STOP_MARKET',
                   algoStatus='NEW', triggerTime=0, triggerPrice='99', quantity='1')
        owner = dict(candidate_id='candidate', entry_order=dict(symbol='ETHUSDT', orderId=1),
                     verified_protection=[leg], protection_history=[copy.deepcopy(leg)])
        row = dict(leg, algoStatus='FINISHED', triggerTime=1900, actualOrderId='2', actualQty='1')
        witness = dict(owned_algo_ids=[11], orders=[dict(orderId=2, symbol='ETHUSDT')],
                       algo_observations=[dict(received_at_ms=2000, response=row)])
        return owner, witness

    def test_terminal_retained_without_rewriting_original(self):
        owner, witness = self.fixture(); original = copy.deepcopy(owner)
        retain_exit_algo_observations(owner, witness)
        saved = owner.pop('exit_algo_observations')
        self.assertEqual(owner, original)
        self.assertEqual(saved['observations'][0]['response']['triggerTime'], 1900)
        self.assertEqual(saved['observations'][0]['response']['actualOrderId'], '2')

    def test_idempotent_stale_cannot_replace_newer(self):
        owner, witness = self.fixture()
        retain_exit_algo_observations(owner, witness); before = copy.deepcopy(owner)
        retain_exit_algo_observations(owner, witness); self.assertEqual(owner, before)
        witness['algo_observations'][0]['received_at_ms'] -= 1
        witness['algo_observations'][0]['response']['triggerTime'] = 0
        retain_exit_algo_observations(owner, witness); self.assertEqual(owner, before)

    def test_unknown_trigger_preserved_as_zero_or_missing(self):
        for missing in (True, False):
            owner, witness = self.fixture(); row = witness['algo_observations'][0]['response']
            row['triggerTime'] = 0
            if missing: row.pop('triggerTime')
            retain_exit_algo_observations(owner, witness)
            saved = owner['exit_algo_observations']['observations'][0]['response']
            self.assertEqual(saved.get('triggerTime'), None if missing else 0)

    def test_invalid_optional_does_not_raise_or_destroy_prior_evidence(self):
        for bad in ('foreign', 'duplicate', 'bound', 'child', 'clock', 'bytes'):
            owner, witness = self.fixture(); retain_exit_algo_observations(owner, witness)
            before = copy.deepcopy(owner['exit_algo_observations'])
            row = witness['algo_observations'][0]
            if bad == 'foreign': row['response']['symbol'] = 'OTHER'
            if bad == 'duplicate': witness['algo_observations'] *= 2
            if bad == 'bound': witness['algo_observations'] *= 65
            if bad == 'child': row['response']['actualOrderId'] = '999'
            if bad == 'clock': row['received_at_ms'] = 0
            if bad == 'bytes': row['response']['algoStatus'] = 'X'*65537
            retain_exit_algo_observations(owner, witness)
            self.assertIn('exit_algo_observation_error', owner)
            self.assertEqual(before, owner['exit_algo_observations'])

    def test_legacy_missing_evidence_unchanged(self):
        owner, _ = self.fixture(); before = copy.deepcopy(owner)
        retain_exit_algo_observations(owner, {})
        self.assertEqual(before, owner)

    def test_complete_actual_fields_and_future_fields_preserved(self):
        owner, witness = self.fixture()
        response = witness['algo_observations'][0]['response']
        response.update(actualPrice='98.5', actualType='MARKET',
                        futureDetail=dict(values=['not_a_trading_input']))
        original = copy.deepcopy(response)
        retain_exit_algo_observations(owner, witness)
        saved = owner['exit_algo_observations']['observations'][0]['response']
        self.assertEqual(saved, original)
        response['futureDetail']['values'].append('later_mutation')
        self.assertEqual(saved, original)

    def test_nonfinite_response_is_optional_audit_error_not_gate(self):
        owner, witness = self.fixture()
        witness['algo_observations'][0]['response']['newField'] = float('nan')
        retain_exit_algo_observations(owner, witness)
        self.assertIn('exit_algo_observation_error', owner)
        self.assertNotIn('exit_algo_observations', owner)

    def test_pending_owned_leg_and_partial_child_supported(self):
        owner, witness = self.fixture(); leg = owner.pop('verified_protection')[0]
        owner['protection_history'] = []
        owner['pending_stop_move'] = dict(request=leg)
        witness['orders'][0]['status'] = 'PARTIALLY_FILLED'
        retain_exit_algo_observations(owner, witness)
        self.assertNotIn('exit_algo_observation_error', owner)

    def test_actual_gateway_returns_terminal_without_extra_reads(self):
        owner, witness = self.fixture(); owner['symbol'] = 'ETHUSDT'
        gateway = DemoGateway.__new__(DemoGateway)
        calls = []
        class Client:
            def demo_get(self, path, params):
                calls.append((path, params))
                row = (witness['algo_observations'][0]['response'] if path.endswith('algoOrder')
                       else witness['orders'][0])
                return dict(ok=True, data=row)
        gateway.client = Client()
        gateway.parallel = lambda jobs, **_: ({k: f() for k, f in jobs.items()}, {})
        gateway.lookup = lambda _: dict(status='NOT_FOUND')
        with patch('socket.socket.connect', side_effect=AssertionError('network_forbidden')):
            result = gateway.owned_exit_evidence(owner)
        self.assertEqual(len(calls), 2)  # same one Algo + one child as before
        self.assertEqual(result['algo_observations'][0]['response']['triggerTime'], 1900)
        self.assertGreater(result['algo_observations'][0]['received_at_ms'], 0)


class LedgerObservationTests(PartialExitTests):
    def test_partial_and_closed_persist_in_same_ledger_transaction(self):
        ledger, gateway, clock, dispatcher, qty, order = self.case()
        saved = ledger.active()[0]; original = copy.deepcopy(saved['intent'])
        # Fixture's FakeGateway has minimal IDs; provide one exact owned leg.
        leg = dict(algoId=11, clientAlgoId='owned', symbol=saved['symbol'])
        import sqlite3
        with closing(sqlite3.connect(ledger.path)) as db, db:
            row = json.loads(db.execute('SELECT payload FROM reservations WHERE candidate=?',
                                       (saved['candidate_id'],)).fetchone()[0])
            row['verified_protection'] = [leg]; row['protection_history'] = [leg]
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                       (json.dumps(row), saved['candidate_id']))
        witness = dict(orders=[order(91, qty/2)], owned_order_ids=[91], owned_algo_ids=[11],
                       algo_observations=[dict(received_at_ms=clock[0]+2,
                           response=dict(leg, actualOrderId='91', triggerTime=clock[0]+1))])
        position = dict(gateway.pos, positionAmt=str(qty/2))
        ledger.save_exit_progress(candidate_id=saved['candidate_id'], position=position, exit_evidence=witness)
        self.assertIn('exit_algo_observations', ledger.active()[0])
        witness['orders'] = [order(91, qty)]
        witness['cleanup_verified'] = True
        ledger.save_closure(candidate_id=saved['candidate_id'], position=dict(position, positionAmt='0'),
                            exit_evidence=witness)
        with closing(sqlite3.connect(ledger.path)) as db, db:
            state, payload = db.execute('SELECT state,payload FROM reservations WHERE candidate=?',
                                       (saved['candidate_id'],)).fetchone()
        result = json.loads(payload)
        self.assertEqual(state, 'CLOSED'); self.assertEqual(result['intent'], original)
        self.assertIn('exit_algo_observations', result)
