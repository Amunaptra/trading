"""No second entry in same batch after unknown/unprotected first entry."""
from contextlib import contextmanager
from itertools import chain, repeat
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
from execution_layer_v4 import successor_demo_consumer_v2 as module

@contextmanager
def granted_lock():yield True

class BatchSafetyTests(unittest.TestCase):
    def make_consumer(self, folder, rows):
        consumer=module.Consumer.__new__(module.Consumer)
        consumer.root=Path(folder);consumer.runtime=Path(folder)
        consumer.activation=Mock(return_value=dict(orders_enabled=True,mode='ACTIVE_DEMO'))
        consumer.limits={};consumer.membership='a';consumer.entry_policy='b';consumer.symbols={'BRUSDT','BTCUSDT'}
        consumer.seen=set();consumer.last_recovery=0;consumer.last_result=None;consumer.recovery_cursor=0
        consumer.published_ms=0;consumer.outbox_seen=True;consumer.handoff_state='CURRENT_OUTBOX_VALIDATED'
        consumer.ledger=Mock();consumer.ledger.active.side_effect=lambda:rows
        consumer.dispatcher=Mock();consumer.dispatcher.recover.return_value=dict(status='RECOVERY_PENDING')
        consumer.prepare_and_dispatch=Mock()
        return consumer

    def test_unsafe_recovery_has_priority_even_at_close_corridor(self):
        with tempfile.TemporaryDirectory() as folder:
            healthy=dict(candidate_id='healthy',symbol='BTCUSDT',state='FILLED',verified_protection=[{'algoId':1}])
            unsafe=dict(candidate_id='unsafe',symbol='BRUSDT',state='FILLED',verified_protection=[{'algoId':2}],protection_verification_failed=True)
            consumer=self.make_consumer(folder,[healthy,unsafe])
            with patch.object(module,'milliseconds',return_value=600001),patch.object(module,'write_lock',granted_lock):
                consumer.cycle()
            consumer.dispatcher.recover.assert_called_once_with(unsafe)
            consumer.prepare_and_dispatch.assert_not_called()
            import json
            status=json.loads((Path(folder)/'successor_demo_consumer_v2.json').read_text())
            self.assertFalse(status['orders_enabled'])
            self.assertTrue(status['active_reservations'][1]['recovery_required'])

    def test_pause_after_source_read_is_honored_under_write_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            consumer=self.make_consumer(folder,[])
            consumer.activation.side_effect=chain(
                [dict(orders_enabled=True,mode='ACTIVE_DEMO')],
                repeat(dict(orders_enabled=False,mode='ACTIVE_DEMO')))
            with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=[dict(candidate_id='first',symbol='BRUSDT')]),patch.object(module,'write_lock',granted_lock):
                consumer.cycle()
            consumer.prepare_and_dispatch.assert_not_called()
            self.assertNotIn('first',consumer.seen)

    def test_candidate_exception_keeps_identity_and_stage_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            consumer=self.make_consumer(folder,[])
            consumer.attempts=module.Attempts(Path(folder)/'attempts.sqlite3')
            consumer.last_trace=dict(current_stage='demo_quote')
            consumer.prepare_and_dispatch.side_effect=ValueError('demo_stream_fresh_post_plan_quote_unavailable')
            plan=dict(candidate_id='first',symbol='BRUSDT',plan_hash='hash',expires_at_ms=1)
            with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=[plan]),patch.object(module,'write_lock',granted_lock):
                with self.assertRaises(ValueError):consumer.cycle()
            result=consumer.attempts.recent()[0]
            self.assertEqual(result['candidate_id'],'first')
            self.assertEqual(result['preparation_trace']['current_stage'],'demo_quote')
            self.assertEqual(result['status'],'PREPARATION_OR_DISPATCH_ERROR')

    def test_batch_stops_immediately_on_first_unprotected_or_unknown(self):
        for state in ('SUBMITTING','OUTCOME_UNKNOWN','FILLED'):
            with tempfile.TemporaryDirectory() as folder:
                consumer=module.Consumer.__new__(module.Consumer)
                consumer.root=Path(folder);consumer.runtime=Path(folder)
                consumer.activation=Mock(return_value=dict(orders_enabled=True,mode='ACTIVE_DEMO'))
                consumer.limits={};consumer.membership='a';consumer.entry_policy='b';consumer.symbols={'BRUSDT','BTCUSDT'}
                consumer.seen=set();consumer.last_recovery=10**20;consumer.last_result=None
                consumer.published_ms=10**20;consumer.outbox_seen=True;consumer.handoff_state='CURRENT_OUTBOX_VALIDATED'
                rows=[];consumer.ledger=Mock();consumer.ledger.active.side_effect=lambda:rows
                def dispatch(plan,**kwargs):
                    rows.append(dict(state=state,symbol=plan['symbol']))
                    return dict(status='FILL_RECONCILIATION_OR_PROTECTION_FAILED')
                consumer.prepare_and_dispatch=Mock(side_effect=dispatch)
                plans=[dict(candidate_id='first',symbol='BRUSDT'),dict(candidate_id='second',symbol='BTCUSDT')]
                with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=plans),patch.object(module,'write_lock',granted_lock):
                    consumer.cycle()
                self.assertEqual(consumer.prepare_and_dispatch.call_count,1)
                self.assertNotIn('second',consumer.seen)

    def test_cycle_auto_quarantines_unresolved_resets_each_time_under_write_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            consumer=self.make_consumer(folder,[])
            consumer.activation.side_effect=chain(
                [dict(orders_enabled=True,mode='ACTIVE_DEMO')],
                repeat(dict(orders_enabled=False,mode='ACTIVE_DEMO')))
            with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=[dict(candidate_id='first',symbol='BRUSDT')]),patch.object(module,'write_lock',granted_lock):
                consumer.cycle()
            consumer.prepare_and_dispatch.assert_not_called()
            consumer.ledger.auto_quarantine_unresolved_resets.assert_called_once()


if __name__=='__main__':unittest.main()
