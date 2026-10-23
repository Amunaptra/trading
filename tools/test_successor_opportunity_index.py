import json
import sqlite3
from unittest import TestCase
from tools.build_successor_opportunity_index import add_pattern,verify_span_digest,first_reload_hour_clocks


class IndexTests(TestCase):
    def database(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE patterns(symbol,close_time,recorded_at,payload,pointer,PRIMARY KEY(symbol,close_time))')
        self.addCleanup(db.close);return db

    def event(self):
        return dict(symbol='TESTUSDT',close_time=299999,recorded_at_ms=300005,
            results=dict(long=dict(status='WAIT_BREAKOUT')),market_admission='NO_STRUCTURALLY_ADMISSIBLE_WINDOW',
            membership_sha256='a'*64,entry_policy_sha256='b'*64,aggressor_flow_evidence=dict(large_blob='not_copied'))

    def test_retains_both_wait_and_entry_without_archive_duplication(self):
        db=self.database();add_pattern(db,self.event(),dict(path='cold',offset=10,bytes=20))
        row=db.execute('SELECT payload,pointer FROM patterns').fetchone();event=json.loads(row[0])
        self.assertEqual(event['results']['long']['status'],'WAIT_BREAKOUT')
        self.assertNotIn('aggressor_flow_evidence',event)
        self.assertEqual(json.loads(row[1])['offset'],10)

    def test_duplicate_symbol_clock_cannot_overwrite(self):
        db=self.database();add_pattern(db,self.event(),{})
        changed=self.event();changed['results']={}
        with self.assertRaises(sqlite3.IntegrityError):add_pattern(db,changed,{})

    def test_prior_hash_cannot_silently_become_new_capture(self):
        with self.assertRaisesRegex(ValueError,'pinned_span_changed'):
            verify_span_digest(dict(scanned_sha256='a'*64),'b'*64)
        self.assertEqual(verify_span_digest(dict(scanned_sha256='a'*64),'a'*64),'MATCHED_PREVIOUS_FULL_HASH')

    def test_new_locator_hash_does_not_claim_previous_full_pin(self):
        self.assertEqual(verify_span_digest({},'a'*64),'FULL_HASH_CAPTURED_NOW_ENDPOINTS_MATCHED_PREVIOUS_LOCATOR')

    def test_reload_timebox_has_all_twelve_clocks_not_closure_subset(self):
        clocks=first_reload_hour_clocks('2026-10-14T16:48:02.987902076Z')
        self.assertEqual(len(clocks),12)
        self.assertEqual(clocks[0],1791996599999)
        self.assertEqual(clocks[-1],1791999899999)
        self.assertTrue(all(b-a==300000 for a,b in zip(clocks,clocks[1:])))
