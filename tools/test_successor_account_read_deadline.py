from contextlib import contextmanager
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tools.verify_successor_full_universe import account_evidence,DemoAccountReadUnavailable


class BoundedAccountReads(TestCase):
    def client(self, fail=False):
        class Fake:
            scopes=[];reads=[];deadline=None
            def __init__(self,settings):pass
            @contextmanager
            def read_deadline(self,deadline):
                self.deadline=deadline;self.scopes.append(deadline)
                try:yield
                finally:self.deadline=None
            def demo_get(self,path,*,signed):
                if self.deadline is None:raise AssertionError('unbounded read')
                self.reads.append(path)
                if fail:return dict(ok=False,error=dict(code='ConnectTimeout'))
                return dict(ok=True,data=dict(positions=[dict(symbol='ETHUSDT',positionAmt='1',isolated=True)]))
            def open_algo_orders(self,symbol):
                if self.deadline is None:raise AssertionError('unbounded protection read')
                self.reads.append(symbol);return dict(ok=True,data=[])
        return Fake

    def test_account_and_protection_are_get_only_bounded(self):
        fake=self.client()
        with patch('tools.verify_successor_full_universe.bounded_load',return_value={}),\
             patch('tools.verify_successor_full_universe.time.time',return_value=1),\
             patch('execution_layer_v4.src.successor_demo_transport_v2.DemoTransport',fake):
            result=account_evidence(Path('/unused'))
        self.assertEqual(fake.scopes,[6000,6000]);self.assertEqual(fake.reads,['/fapi/v2/account','ETHUSDT'])
        self.assertEqual(result['exchange_writes'],0)

    def test_failed_read_remains_failure_and_cannot_read_protection(self):
        fake=self.client(True)
        with patch('tools.verify_successor_full_universe.bounded_load',return_value={}),\
             patch('execution_layer_v4.src.successor_demo_transport_v2.DemoTransport',fake):
            with self.assertRaises(DemoAccountReadUnavailable):account_evidence(Path('/unused'))
        self.assertEqual(fake.reads,['/fapi/v2/account'])
