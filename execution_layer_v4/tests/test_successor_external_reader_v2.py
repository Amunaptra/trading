"""Exercise the real external evidence reader with a strict read-only client."""
from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.tests.test_successor_external_close_v2 import fixture


class ReadClient:
    def __init__(self, proof):
        self.proof = proof
        self.calls = []

    def demo_get(self, path, args):
        self.calls.append((path, dict(args)))
        if path == '/fapi/v1/userTrades':
            value = self.proof['trades']
        elif path == '/fapi/v1/order':
            value = {1: self.proof['entry'], 2: self.proof['exit_order']}[args['orderId']]
        else:
            raise AssertionError('unexpected request: ' + path)
        return dict(ok=True, data=deepcopy(value))

    def open_orders(self, symbol):
        self.calls.append(('open_orders', symbol))
        return dict(ok=True, data=deepcopy(self.proof['normal_orders']))

    def open_algo_orders(self, symbol):
        self.calls.append(('open_algo_orders', symbol))
        return dict(ok=True, data=dict(orders=deepcopy(self.proof['algo_orders'])))


class ExternalReaderTests(unittest.TestCase):
    def case(self, side='long'):
        proof = fixture(side)
        owner = dict(proof['reservation'], state='FILLED', signal_plan=dict(plan_hash='plan'))
        gateway = DemoGateway.__new__(DemoGateway)
        gateway.client = ReadClient(proof)
        gateway.position = Mock(side_effect=[deepcopy(proof['position']), deepcopy(proof['position'])])
        gateway.parallel = lambda calls, **kwargs: ({k: f() for k, f in calls.items()}, {})
        return proof, owner, gateway

    def read(self, owner, gateway, owned=()):
        with patch('execution_layer_v4.successor_demo_gateway_v2.milliseconds', return_value=3000):
            return gateway.external_close_evidence(owner, owned)

    def test_both_sides_actual_reader_validates_explicit_window_only_gets(self):
        for side in ('long', 'short'):
            proof, owner, gateway = self.case(side)
            evidence = self.read(owner, gateway)
            self.assertEqual(evidence['exit_order'], proof['exit_order'])
            self.assertEqual(gateway.position.call_count, 2)
            self.assertEqual(len(gateway.client.calls), 5)
            self.assertEqual(gateway.client.calls[0], ('/fapi/v1/userTrades',
                dict(symbol='TESTUSDT', startTime=1000, endTime=3000, limit=1000)))

    def test_initial_nonflat_cannot_read_or_release(self):
        _, owner, gateway = self.case()
        gateway.position.side_effect = [dict(symbol='TESTUSDT', positionSide='BOTH', positionAmt='1')]
        with self.assertRaisesRegex(ValueError, 'requires_flat'):
            self.read(owner, gateway)
        self.assertEqual(gateway.client.calls, [])

    def test_final_nonflat_rejected_after_reads(self):
        proof, owner, gateway = self.case()
        gateway.position.side_effect = [proof['position'], dict(proof['position'], positionAmt='1')]
        with self.assertRaises(ValueError):
            self.read(owner, gateway)

    def test_missing_saturated_foreign_or_owned_exit_rejected(self):
        for mode in ('missing', 'saturated', 'foreign', 'owned'):
            proof, owner, gateway = self.case()
            if mode == 'missing':
                proof['trades'] = proof['trades'][:1]
            elif mode == 'saturated':
                proof['trades'] *= 500
            elif mode == 'foreign':
                proof['trades'].append(dict(proof['trades'][1], id=3, orderId=3))
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                self.read(owner, gateway, [2] if mode == 'owned' else [])
            self.assertEqual(len(gateway.client.calls), 1)

    def test_resting_orders_or_unsafe_exit_rejected(self):
        for mode in ('normal_orders', 'algo_orders', 'unsafe_exit'):
            proof, owner, gateway = self.case()
            if mode == 'unsafe_exit':
                proof['exit_order']['reduceOnly'] = False
            else:
                proof[mode] = [dict(orderId=99)]
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                self.read(owner, gateway)

    def test_failed_authenticated_read_never_falls_back(self):
        _, owner, gateway = self.case()
        gateway.client.demo_get = Mock(return_value=dict(ok=False, error=dict(code='injected')))
        with self.assertRaisesRegex(ValueError, 'injected'):
            self.read(owner, gateway)


if __name__ == '__main__':
    unittest.main()
