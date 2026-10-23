from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


DUCKDB_AVAILABLE = importlib.util.find_spec("duckdb") is not None


@unittest.skipUnless(DUCKDB_AVAILABLE, "duckdb is supplied by the V4 sync container")
class ClosedTradesDuckDBMaterializerTests(unittest.TestCase):
    def setUp(self) -> None:
        from execution_layer_v4.materialize_closed_trades_duckdb import materialize

        self.materialize = materialize
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "execution_layer_v4" / "runtime").mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_rows(self, rows: list[dict]) -> None:
        path = self.root / "execution_layer_v4" / "runtime" / "closed_trades.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_exact_snapshot_and_compact_read_model(self) -> None:
        rows = [
            {"id": "new", "symbol": "BTCUSDT", "outcome": "tp1", "closed_at": "2026-09-25T02:00:00Z", "net_pnl_usdt": "2.5", "nested": {"kept": True}},
            {"id": "old", "symbol": "ETHUSDT", "outcome": "stop", "closed_at": "2026-09-25T01:00:00Z", "net_pnl_usdt": "-1"},
        ]
        self.write_rows(rows)
        result = self.materialize(self.root)
        report = json.loads((self.root / "research_lab" / "reports" / "v4_closed_trades_db_read_model.json").read_text())
        self.assertEqual(result["rows"], 2)
        self.assertTrue(report["parity"]["ok"])
        self.assertEqual(report["summary"]["closed_count"], 2)
        self.assertEqual([row["id"] for row in report["closed_trades"]], ["new", "old"])
        self.assertNotIn("nested", report["closed_trades"][0])

    def test_second_run_replaces_snapshot_without_duplicates(self) -> None:
        self.write_rows([{"id": "first", "closed_at": "2026-09-25T01:00:00Z", "net_pnl_usdt": "1"}])
        self.materialize(self.root)
        self.write_rows([{"id": "second", "closed_at": "2026-09-25T02:00:00Z", "net_pnl_usdt": "2"}])
        result = self.materialize(self.root)
        report = json.loads((self.root / "research_lab" / "reports" / "v4_closed_trades_db_read_model.json").read_text())
        self.assertEqual(result["rows"], 1)
        self.assertEqual(report["closed_trades"][0]["id"], "second")

    def test_operator_note_only_changes_read_model_not_database_or_audit(self):
        import hashlib
        row=dict(id='manual',symbol='ENAUSDT',side='long',plan_hash='exact',
                 opened_at='2026-10-08T20:15:07Z',closed_at='2026-10-08T22:25:24Z',
                 status='closed',evaluation_eligible=False,net_pnl_usdt='0.67',outcome='unattributed_close')
        self.write_rows([row]); self.materialize(self.root)
        database=self.root/'data_lake/duckdb/trading_research.duckdb'
        ledger=self.root/'execution_layer_v4/runtime/closed_trades.jsonl'
        before=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (database,ledger)]
        path=self.root/'execution_layer_v4/config/operator_interventions_v1.json'
        path.parent.mkdir(parents=True)
        note={k:row[k] for k in ('id','symbol','side','plan_hash','opened_at','closed_at')}
        note.update(action='MANUAL_CLOSE',confirmed_by='HUMAN_OPERATOR',
                    confirmed_at='2026-10-09T09:55:02Z',confirmation_reference='user-reply')
        path.write_text(json.dumps(dict(schema_version='OperatorInterventionsV1',notes=[note])))
        result=self.materialize(self.root)
        report=json.loads((self.root/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
        self.assertEqual(report['operator_intervention_notes_status'],'VALIDATED')
        self.assertEqual(report['closed_trades'][0]['operator_intervention']['action'],'MANUAL_CLOSE')
        self.assertEqual(report['closed_trades'][0]['outcome'],'unattributed_close')
        self.assertEqual(before,[hashlib.sha256(p.read_bytes()).hexdigest() for p in (database,ledger)])
        self.assertFalse(result['database_write_performed'])
        self.assertTrue(all(result['parity'].values()))

    def test_evaluation_view_keeps_financial_history_and_both_incident_signs(self):
        import duckdb
        rows=[dict(id=str(i),net_pnl_usdt=pnl,evaluation_eligible=eligible,
                   evaluation_id='clean',evaluation_reason=reason,opened_at='2026-10-05T08:00:00Z')
              for i,(pnl,eligible,reason) in enumerate([
                  ('2',True,'NATURAL_PROTECTED'),('3',False,'EXECUTION_INCIDENT'),
                  ('-4',False,'EXECUTION_INCIDENT')])]
        self.write_rows(rows)
        self.materialize(self.root); self.materialize(self.root)
        report=json.loads((self.root/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
        self.assertEqual(report['summary']['closed_count'],3)
        self.assertEqual(report['summary']['net_pnl_usdt'],1)
        self.assertEqual(report['strategy_evaluation_summary']['closed_count'],1)
        self.assertEqual(report['strategy_evaluation_summary']['net_pnl_usdt'],2)
        self.assertEqual(report['closed_trades'][0]['evaluation_id'],'clean')
        with duckdb.connect(str(self.root/'data_lake/duckdb/trading_research.duckdb'),read_only=True) as db:
            self.assertEqual(db.execute('select count(*) from lake.v4_closed_trades_canonical').fetchone()[0],3)
            self.assertEqual(db.execute('select count(*) from lake.v4_successor_strategy_evaluation').fetchone()[0],1)

    def test_unchanged_rows_keep_materialization_time(self):
        from unittest.mock import patch
        self.write_rows([dict(id='a', net_pnl_usdt='1')])
        with patch('execution_layer_v4.materialize_closed_trades_duckdb.utc_now', return_value='2026-10-06T14:00:00Z'):
            self.materialize(self.root)
        with patch('execution_layer_v4.materialize_closed_trades_duckdb.utc_now', return_value='2026-10-06T15:00:00Z'):
            result = self.materialize(self.root)
        report = json.loads((self.root/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
        self.assertEqual(result['changed_rows'], 0)
        self.assertEqual(report['closed_trades'][0]['db_materialized_at'], '2026-10-06T14:00:00Z')

    def test_reorder_preserves_time_and_nonfinancial_update_is_applied(self):
        from unittest.mock import patch
        self.write_rows([dict(id='a', extra='old'), dict(id='b')])
        with patch('execution_layer_v4.materialize_closed_trades_duckdb.utc_now', return_value='2026-10-06T14:00:00Z'):
            self.materialize(self.root)
        self.write_rows([dict(id='b'), dict(id='a', extra='new')])
        with patch('execution_layer_v4.materialize_closed_trades_duckdb.utc_now', return_value='2026-10-06T15:00:00Z'):
            result = self.materialize(self.root)
        self.assertEqual(result['changed_rows'], 1)
        self.assertEqual(result['reordered_rows'], 1)
        self.assertTrue(result['parity']['full_payload_match'])
        report = json.loads((self.root/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
        times = {r['id']: r['db_materialized_at'] for r in report['closed_trades']}
        self.assertEqual(times['b'], '2026-10-06T14:00:00Z')
        self.assertEqual(times['a'], '2026-10-06T15:00:00Z')

    def test_empty_source_removes_rows_transactionally(self):
        self.write_rows([dict(id='a')]); self.materialize(self.root)
        self.write_rows([])
        result = self.materialize(self.root)
        self.assertEqual(result['rows'], 0)
        self.assertEqual(result['removed_rows'], 1)

    def test_identical_ledger_does_not_dirty_database_file(self):
        import hashlib
        self.write_rows([dict(id='same',net_pnl_usdt='1')]);self.materialize(self.root)
        database=self.root/'data_lake/duckdb/trading_research.duckdb'
        before=(database.stat().st_mtime_ns,hashlib.sha256(database.read_bytes()).hexdigest())
        result=self.materialize(self.root)
        after=(database.stat().st_mtime_ns,hashlib.sha256(database.read_bytes()).hexdigest())
        self.assertFalse(result['database_write_performed'])
        self.assertEqual(before,after)
        self.assertTrue(all(result['parity'].values()))

    def test_missing_view_is_repaired_without_restamping_rows(self):
        import duckdb
        self.write_rows([dict(id='same',net_pnl_usdt='1')]);self.materialize(self.root)
        report=self.root/'research_lab/reports/v4_closed_trades_db_read_model.json'
        before=json.loads(report.read_text())['closed_trades'][0]['db_materialized_at']
        database=self.root/'data_lake/duckdb/trading_research.duckdb'
        with duckdb.connect(str(database)) as db:
            db.execute('DROP VIEW lake.v4_successor_strategy_evaluation')
        result=self.materialize(self.root)
        self.assertTrue(result['database_write_performed'])
        self.assertEqual(json.loads(report.read_text())['closed_trades'][0]['db_materialized_at'],before)
        with duckdb.connect(str(database),read_only=True) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM lake.v4_successor_strategy_evaluation').fetchone()[0],0)

    def test_source_format_metadata_change_is_written_without_row_replacement(self):
        self.write_rows([dict(id='same',net_pnl_usdt='1')]);self.materialize(self.root)
        ledger=self.root/'execution_layer_v4/runtime/closed_trades.jsonl'
        ledger.write_text(ledger.read_text()+'\n')
        result=self.materialize(self.root)
        self.assertTrue(result['database_write_performed'])
        self.assertEqual(result['changed_rows'],0)
        self.assertTrue(all(result['parity'].values()))


if __name__ == "__main__":
    unittest.main()
