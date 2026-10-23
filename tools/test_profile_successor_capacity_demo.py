from contextlib import contextmanager
import unittest
from types import SimpleNamespace
from tools.profile_successor_capacity_demo import Timing


class TimingTests(unittest.TestCase):
    def test_result_and_args_unchanged(self):
        t = Timing()
        request = {'symbol': 'ETHUSDT'}
        result = object()
        def original(instance, value):
            self.assertIs(value, request)
            return result
        wrapped = t.wrap('ENTRY_POST', original, lambda a, k: a[0]['symbol'])
        self.assertIs(wrapped(None, request), result)
        self.assertEqual(t.events[0]['symbol'], 'ETHUSDT')
        self.assertNotIn('request', t.events[0])

    def test_original_failure_not_swallowed(self):
        t = Timing()
        def fail(instance):
            raise ValueError('private response text')
        with self.assertRaises(ValueError):
            t.wrap('TEST', fail)(None)
        self.assertEqual(len(t.events), 1)
        self.assertNotIn('private response', str(t.events))

    def test_admission_denial_and_context_preserved(self):
        t = Timing()
        states = []
        @contextmanager
        def original(instance):
            states.append('enter')
            try:
                yield False
            finally:
                states.append('exit')
        with t.admission(original)(None) as allowed:
            self.assertFalse(allowed)
            self.assertEqual(states, ['enter'])
        self.assertEqual(states, ['enter', 'exit'])
        self.assertFalse(t.events[0]['allowed'])

    def test_memory_bound_does_not_abort_trading_path(self):
        t = Timing(limit=1)
        t.record('A', 1)
        t.record('B', 2)
        self.assertEqual(len(t.events), 1)
        self.assertEqual(t.dropped, 1)

    def test_get_metadata_no_payload_or_signature_and_reply_identity(self):
        t=Timing()
        instance=SimpleNamespace(_local=SimpleNamespace(read_deadline_ms=123))
        reply=dict(ok=False,error=dict(code='ReadTimeout',message='SECRET'),
                   read_attempt_count=2,data='SECRET')
        wrapped=t.reads(lambda *a,**k:reply)
        self.assertIs(wrapped(instance,'GET','SECRET','/fapi/v1/exchangeInfo',
                              dict(signature='SECRET')),reply)
        self.assertEqual(t.events[0]['attempts'],2)
        self.assertTrue(t.events[0]['scoped'])
        self.assertNotIn('SECRET',str(t.events))

    def test_write_has_no_new_behavior_or_event(self):
        t=Timing();reply=object();calls=[]
        def original(*a,**k):calls.append(a);return reply
        self.assertIs(t.reads(original)(None,'POST','host','path',{}),reply)
        self.assertEqual(len(calls),1)
        self.assertEqual(t.events,[])

    def test_get_exception_preserved_without_raw_text(self):
        t=Timing();instance=SimpleNamespace(_local=SimpleNamespace())
        def original(*a,**k):raise ValueError('SECRET')
        with self.assertRaises(ValueError):
            t.reads(original)(instance,'GET','host','/fapi/v2/account')
        self.assertEqual(len(t.events),1)
        self.assertNotIn('SECRET',str(t.events))


if __name__ == '__main__':
    unittest.main()
