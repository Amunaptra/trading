import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock,patch

from execution_layer_v4 import protect_position_once as protection
from execution_layer_v4 import profit_lock_mirror_once as management
from successor_management_hold_v1 import management_hold


class ManagementHoldTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.runtime=Path(self.temp.name)
        self.settings=dict(runtime_dir=str(self.runtime),apply_stop_update_enabled=True,
            profit_lock_mirror=dict(apply_stop_update=True,tp2_capture=dict(enabled=True)))
        self.row=dict(symbol='BOMEUSDT',side='long',positionAmt='162919',markPrice='.0006028',
            lifecycle=dict(tp2_hit=True),plan_meta=dict(engine='cpc_successor_entry_v2'))
        self.owner=dict(candidate_id='test_candidate',symbol='BOMEUSDT',emergency_exit_attempted=True,
            entry_order=dict(orderId=227296804),execution_incident=dict(reason='retained'))

    def save(self,owner=None,state='FILLED',symbol='BOMEUSDT'):
        path=self.runtime/'successor_reservations_v2.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS reservations(candidate TEXT,state TEXT,symbol TEXT,payload TEXT)')
            db.execute('DELETE FROM reservations')
            db.execute('INSERT INTO reservations VALUES(?,?,?,?)',('test_candidate',state,symbol,json.dumps(owner or self.owner)))
            db.commit()

    def test_consumed_claim_blocks_both_writers(self):
        self.save()
        with patch.object(protection,'BinanceClient') as client:
            result=protection.submit_protection(self.settings,{},self.row,{})
            self.assertEqual(result['reason'],'successor_emergency_owner_recovery_hold')
            self.assertFalse(result['ok']);client.assert_not_called()
        fake=Mock();fake.has_credentials.return_value=True
        fake.signed_post.side_effect=AssertionError('no_exchange_post')
        fake.cancel_algo_order.side_effect=AssertionError('no_exchange_cancel')
        with patch.object(management,'BinanceClient',return_value=fake):
            result=management.apply_recommended_stop_updates(self.settings,[self.row],{})
        self.assertEqual(result[0]['reason'],'successor_emergency_owner_recovery_hold')
        self.assertEqual(result[0]['management_hold']['exchange_posts'],0)
        fake.signed_post.assert_not_called();fake.cancel_algo_order.assert_not_called()

    def test_claim_and_incident_never_mutated(self):
        self.save();path=self.runtime/'successor_reservations_v2.sqlite3';before=path.read_bytes()
        management_hold(self.settings,self.row,self.runtime)
        self.assertEqual(path.read_bytes(),before)

    def test_legacy_metadata_cannot_bypass_active_owner(self):
        self.save();self.row['plan_meta']={}
        self.assertIsNotNone(management_hold(self.settings,self.row,self.runtime))

    def test_healthy_owner_not_held(self):
        self.save(dict(self.owner,emergency_exit_attempted=False))
        self.assertIsNone(management_hold(self.settings,self.row,self.runtime))

    def test_different_symbol_not_held(self):
        self.save();self.row=dict(symbol='OTHERUSDT')
        self.assertIsNone(management_hold(self.settings,self.row,self.runtime))

    def test_terminal_owner_not_reactivated(self):
        self.save(state='CLOSED');self.row['plan_meta']={}
        self.assertIsNone(management_hold(self.settings,self.row,self.runtime))

    def test_missing_or_broken_successor_owner_fail_closed(self):
        self.assertEqual(management_hold(self.settings,self.row,self.runtime)['reason'],'successor_owner_database_missing')
        (self.runtime/'successor_reservations_v2.sqlite3').write_bytes(b'broken')
        self.assertEqual(management_hold(self.settings,self.row,self.runtime)['reason'],'successor_owner_read_unavailable')

    def test_legacy_without_successor_db_unchanged(self):
        self.assertIsNone(management_hold(self.settings,dict(symbol='OLDUSDT'),self.runtime))

    def test_verified_resolution_not_permanently_disabled(self):
        owner=dict(self.owner,emergency_exit_transport=dict(definitive_rejection=True,error_code=-2022),
            emergency_exit_resolution=dict(schema_version='SuccessorRejectedEmergencyRecoveryV1',
                definitive_rejection_and_protection_verified=True,entry_order_id=227296804))
        self.save(owner)
        self.assertIsNone(management_hold(self.settings,self.row,self.runtime))


if __name__=='__main__':unittest.main()
