"""Single-owner session retains committed parity without repeated shutdowns."""
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from execution_layer_v4 import materialize_closed_trades_duckdb as m


class MaterializationSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = self.root / 'execution_layer_v4/runtime/closed_trades.jsonl'
        self.ledger.parent.mkdir(parents=True)

    def write(self, rows):
        self.ledger.write_text(''.join(json.dumps(row)+'\n' for row in rows), encoding='utf-8')

    def test_multiple_committed_publications_share_one_connection_and_close(self):
        original = m.duckdb.connect
        counts = dict(open=0, close=0)
        class Proxy:
            def __init__(self, connection): self.connection = connection
            def __getattr__(self, name): return getattr(self.connection, name)
            def close(self):
                counts['close'] += 1
                return self.connection.close()
        def connect(*args, **kwargs):
            counts['open'] += 1
            return Proxy(original(*args, **kwargs))
        with patch.object(m.duckdb, 'connect', side_effect=connect):
            with m.ClosedTradeMaterializationSession(self.root) as session:
                for count in (1, 3, 9):
                    self.write([dict(id=str(i), net_pnl_usdt=str(i)) for i in range(count)])
                    result = m.materialize(self.root, session=session)
                    self.assertTrue(all(result['parity'].values()))
                    self.assertEqual(result['rows'], count)
                    self.assertEqual(counts, dict(open=1, close=0))
                    self.assertEqual(session.connection.execute('SELECT count(*) FROM lake.v4_closed_trades_store').fetchone()[0], count)
            self.assertEqual(counts, dict(open=1, close=1))
        with original(str(self.root/'data_lake/duckdb/trading_research.duckdb'), read_only=True) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM lake.v4_closed_trades_store').fetchone()[0], 9)

    def test_other_root_and_worker_thread_cannot_borrow(self):
        errors = []
        with m.ClosedTradeMaterializationSession(self.root) as session:
            with self.assertRaises(ValueError): session.connection_for(self.root/'other')
            def borrow():
                try: session.connection_for(self.root)
                except ValueError as exc: errors.append(str(exc))
            worker=Thread(target=borrow);worker.start();worker.join(2)
            self.assertFalse(worker.is_alive())
            self.assertEqual(len(errors), 1)
        with self.assertRaises(ValueError): session.connection_for(self.root)

    def test_exception_closes_and_releases_for_next_owner(self):
        with self.assertRaisesRegex(RuntimeError, 'controlled'):
            with m.ClosedTradeMaterializationSession(self.root) as session:
                self.write([dict(id='committed', net_pnl_usdt='1')])
                m.materialize(self.root, session=session)
                raise RuntimeError('controlled')
        with m.ClosedTradeMaterializationSession(self.root) as next_session:
            self.assertTrue(m.materialize(self.root, session=next_session)['parity']['full_payload_match'])

    def test_corrupt_ledger_cannot_replace_prior_published_parity(self):
        report=self.root/'research_lab/reports/v4_closed_trades_db_read_model.json'
        with m.ClosedTradeMaterializationSession(self.root) as session:
            self.write([dict(id='kept')]);m.materialize(self.root,session=session)
            original=report.read_bytes()
            self.ledger.write_text('{bad json\n')
            with self.assertRaises(ValueError):m.materialize(self.root,session=session)
            self.assertEqual(report.read_bytes(),original)


if __name__ == '__main__':
    unittest.main()
