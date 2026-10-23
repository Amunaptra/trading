"""Real process death; real reservation/intent storage, DISK-FAKE exchange.

This does not prove actual exchange or production-process crash acceptance.
No network, credentials, canonical runtime, or exchange writes are used.
"""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.tests import test_successor_dispatch_v2 as fixtures


class DiskExchange(fixtures.FakeGateway):
    """Committed external evidence survives the crashing dispatcher process."""
    def __init__(self, reservation, path, phase=None):
        super().__init__(reservation['binding'], reservation['signal_plan']['side'])
        self.path = Path(path)
        self.phase = phase
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS facts (key TEXT PRIMARY KEY, value TEXT NOT NULL)')

    def db(self):
        # Commit and close before the injected process death.
        return ClosingConnection(self.path)

    def read(self, key, default=None):
        with self.db() as db:
            row = db.execute('SELECT value FROM facts WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def save(self, key, value):
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO facts VALUES (?,?)', (key, json.dumps(value)))

    def lookup(self, request):
        if request != self.request:
            raise ValueError('disk_exchange_exact_entry_identity_required')
        order = self.read('entry')
        return dict(status='FOUND', order=order) if order else dict(status='NOT_FOUND')

    def submit_entry(self, request):
        if request != self.request:
            raise ValueError('disk_exchange_exact_entry_identity_required')
        if self.phase == 'before_entry':
            os._exit(91)
        if self.read('entry') is not None:
            raise AssertionError('duplicate_entry_attempt')
        self.save('entry_posts', self.read('entry_posts', 0) + 1)
        self.save('entry', self.order)
        if self.phase == 'after_entry':
            os._exit(91)
        return dict(ok=True, data=self.order)

    def ensure_protection(self, intent, position):
        if self.read('entry') is None:
            raise AssertionError('protection_without_entry')
        orders = self.read('protection')
        if orders is None:
            orders = [dict(algoId=1), dict(algoId=2)]
            self.save('protection_posts', 2)
            self.save('protection', orders)
        if self.phase == 'after_protection':
            os._exit(91)
        return dict(verified=True, orders=orders)


class ClosingConnection:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.connection = sqlite3.connect(self.path)
        self.connection.execute('PRAGMA synchronous=FULL')
        return self.connection.__enter__()

    def __exit__(self, *args):
        try:
            return self.connection.__exit__(*args)
        finally:
            self.connection.close()


def crash_child(folder, phase):
    ledger = SuccessorReservations(folder / 'reservations.sqlite3')
    reservation = ledger.active()[0]
    gateway = DiskExchange(reservation, folder / 'exchange.sqlite3', phase)
    dispatcher = DemoDispatcher(ledger, gateway, folder / 'order_intents.jsonl',
                                lambda: reservation['signal_plan']['prepared_at_ms'])
    dispatcher.dispatch_reserved(reservation)
    raise AssertionError('requested_crash_boundary_not_reached')


class ProcessCrashTests(unittest.TestCase):
    def run_boundary(self, side, phase):
        fixture = fixtures.DispatcherTests()
        self.addCleanup(fixture.doCleanups)
        args, ledger, reservation, unused, clock, dispatcher = fixture.setup_case(side)
        folder = ledger.path.parent
        root = Path(__file__).resolve().parents[2]
        result = subprocess.run([
            sys.executable, '-m', 'execution_layer_v4.tests.test_successor_process_crash_v2',
            '--crash-child', str(folder), phase], cwd=root, capture_output=True, text=True, timeout=20)
        self.assertEqual(91, result.returncode, result.stdout + result.stderr)
        restarted = SuccessorReservations(ledger.path)
        saved = restarted.active()[0]
        self.assertEqual(saved['state'], 'FILLED' if phase == 'after_protection' else 'SUBMITTING')
        self.assertEqual(saved['signal_plan'], reservation['signal_plan'])
        gateway = DiskExchange(saved, folder / 'exchange.sqlite3')
        # Restart AFTER original entry deadline; never renew its authority.
        recovery = DemoDispatcher(restarted, gateway, dispatcher.intent_path,
                                  lambda: args['signal_plan']['expires_at_ms'] + 50000)
        for _ in range(2):
            outcome = recovery.recover(restarted.active()[0])
            self.assertEqual(outcome['status'],
                             'OUTCOME_UNKNOWN_NO_RESUBMIT' if phase == 'before_entry' else 'PROTECTED_OPEN')
        self.assertEqual(gateway.read('entry_posts', 0), 0 if phase == 'before_entry' else 1)
        self.assertEqual(len(restarted.active()), 1)
        if phase == 'before_entry':
            self.assertFalse(Path(dispatcher.intent_path).exists())
            self.assertIsNone(gateway.read('protection'))
        else:
            self.assertEqual(gateway.read('protection_posts'), 2)
            self.assertEqual(len(Path(dispatcher.intent_path).read_text().splitlines()), 1)
            self.assertTrue(restarted.active()[0]['verified_protection'])

    def test_abrupt_death_after_claim_before_entry_keeps_unknown_capacity(self):
        for side in ('long', 'short'):
            with self.subTest(side=side):
                self.run_boundary(side, 'before_entry')

    def test_abrupt_death_after_exchange_commit_before_ack_never_resends(self):
        for side in ('long', 'short'):
            with self.subTest(side=side):
                self.run_boundary(side, 'after_entry')

    def test_abrupt_death_after_protection_before_ledger_commit_recovers_once(self):
        for side in ('long', 'short'):
            with self.subTest(side=side):
                self.run_boundary(side, 'after_protection')


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--crash-child':
        crash_child(Path(sys.argv[2]), sys.argv[3])
    else:
        unittest.main()
