"""Entry-disable contract only; no HTTP, exchange or production-file writes."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from execution_layer_v4 import successor_demo_consumer_v2 as consumer_module
from execution_layer_v4.tests import test_successor_consumer_batch_v2 as batch


class EntryDisableRecoveryTests(unittest.TestCase):
    def run_disabled(self, row, now):
        with tempfile.TemporaryDirectory() as folder:
            owner=batch.BatchSafetyTests().make_consumer(folder, [row] if row else [])
            owner.activation.return_value=dict(mode='ACTIVE_DEMO',orders_enabled=False)
            with patch.object(consumer_module,'milliseconds',return_value=now), \
                    patch.object(consumer_module,'write_lock',batch.granted_lock), \
                    patch.object(consumer_module,'read_current') as outbox, \
                    patch.object(consumer_module,'validate_activation') as activation_validation:
                owner.cycle()
            owner.prepare_and_dispatch.assert_not_called()
            outbox.assert_not_called()
            activation_validation.assert_not_called()
            status=json.loads((Path(folder)/'successor_demo_consumer_v2.json').read_text())
            self.assertEqual(status['state'],'ENTRY_DISABLED_RECOVERY_ONLY')
            self.assertFalse(status['orders_enabled'])
            self.assertEqual(status['counters']['attempted_candidates'],0)
            return owner, status

    def test_existing_protected_position_still_gets_recovery(self):
        row=dict(candidate_id='existing',symbol='BTCUSDT',state='FILLED',verified_protection=[{'algoId':1}])
        owner,status=self.run_disabled(row,620000)
        owner.dispatcher.recover.assert_called_once_with(row)
        self.assertEqual(len(status['active_reservations']),1)
        self.assertFalse(status['active_reservations'][0]['recovery_required'])

    def test_unsafe_position_recovery_is_not_paused_at_close_corridor(self):
        row=dict(candidate_id='unsafe',symbol='BTCUSDT',state='FILLED',verified_protection=[])
        owner,status=self.run_disabled(row,600001)
        owner.dispatcher.recover.assert_called_once_with(row)
        self.assertTrue(status['active_reservations'][0]['recovery_required'])

    def test_flat_disabled_source_does_not_start_entries_or_recovery(self):
        owner,status=self.run_disabled(None,620000)
        owner.dispatcher.recover.assert_not_called()
        self.assertEqual(status['active_reservations'],[])


if __name__=='__main__':unittest.main()
