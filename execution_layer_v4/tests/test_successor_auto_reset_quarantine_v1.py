"""Auto-protects symbols left in ACCOUNT_RESET_UNRESOLVED without an explicit
quarantine decision (the BOME/ZK gap: detection was manual, enforcement was
not). Never overrides an explicit human False decision - only fills in a
genuinely undecided (missing) flag. Restriction-only: can only add
protection, never remove it.
"""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.tests.test_successor_reservations_v2 import candidate


class AutoResetQuarantineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'owners.sqlite'
        self.ledger = SuccessorReservations(self.path)

    def tombstone(self, *, symbol='TEST0USDT', candidate_id='old', account_reset_extra=None):
        account_reset = dict(exit_fill_verified=False, net_pnl_usdt=None)
        if account_reset_extra:
            account_reset.update(account_reset_extra)
        owner = dict(symbol=symbol, candidate_id=candidate_id, account_reset=account_reset)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',
                (candidate_id, candidate_id + '-plan', symbol, 'ACCOUNT_RESET_UNRESOLVED', 1, json.dumps(owner)))
            db.commit()
        return owner

    def test_missing_flag_gets_auto_quarantined(self):
        self.tombstone()  # symbol='TEST0USDT', no symbol_quarantine_active key at all
        result = self.ledger.auto_quarantine_unresolved_resets()
        self.assertEqual(result['newly_quarantined'], ['TEST0USDT'])
        blocked = self.ledger.reserve(**candidate(0))
        self.assertEqual(blocked['status'], 'REJECTED')
        self.assertEqual(blocked['reason'], 'symbol_quarantined_after_demo_reset')

    def test_explicit_false_is_never_overridden(self):
        self.tombstone(account_reset_extra=dict(symbol_quarantine_active=False))
        result = self.ledger.auto_quarantine_unresolved_resets()
        self.assertEqual(result['newly_quarantined'], [])
        allowed = self.ledger.reserve(**candidate(0))
        self.assertEqual(allowed['status'], 'RESERVED')

    def test_already_true_is_idempotent(self):
        self.tombstone(account_reset_extra=dict(symbol_quarantine_active=True))
        result = self.ledger.auto_quarantine_unresolved_resets()
        self.assertEqual(result['newly_quarantined'], [])
        with closing(sqlite3.connect(self.path)) as db:
            payload = json.loads(db.execute('SELECT payload FROM reservations').fetchone()[0])
        self.assertIs(payload['account_reset']['symbol_quarantine_active'], True)

    def test_multiple_unresolved_symbols_evaluated_independently(self):
        self.tombstone(symbol='TEST0USDT', candidate_id='old0')
        self.tombstone(symbol='TEST1USDT', candidate_id='old1', account_reset_extra=dict(symbol_quarantine_active=False))
        result = self.ledger.auto_quarantine_unresolved_resets()
        self.assertEqual(result['newly_quarantined'], ['TEST0USDT'])
        self.assertEqual(result['scanned'], 2)

    def test_non_unresolved_rows_are_never_scanned_or_touched(self):
        self.ledger.reserve(**candidate(0))  # a normal RESERVED row, unrelated to any reset
        result = self.ledger.auto_quarantine_unresolved_resets()
        self.assertEqual(result['scanned'], 0)
        self.assertEqual(result['newly_quarantined'], [])


if __name__ == '__main__':
    unittest.main()
