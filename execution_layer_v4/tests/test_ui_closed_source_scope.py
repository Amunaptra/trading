from __future__ import annotations

import importlib.util
import unittest
import tempfile
import json
from unittest.mock import patch, Mock
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


class ClosedSourceScopeTest(unittest.TestCase):
    def setUp(self):
        # Scope fixtures do not inherit the operator's current live display epoch.
        epoch = patch.object(APP, 'UI_EVALUATION_EPOCH', Path('/nonexistent-test-ui-epoch.json'))
        epoch.start(); self.addCleanup(epoch.stop)

    def test_read_only_gunicorn_connection_has_bounded_write_time(self):
        connection = Mock()
        with APP.app.test_request_context('/api/health', method='GET',
                environ_overrides={'gunicorn.socket': connection}):
            APP.app.preprocess_request()
        connection.settimeout.assert_called_once_with(8.0)

    def test_order_post_socket_policy_is_unchanged(self):
        connection = Mock()
        with APP.app.test_request_context('/api/admin/positions/close', method='POST',
                environ_overrides={'gunicorn.socket': connection}):
            APP.app.preprocess_request()
        connection.settimeout.assert_not_called()

    def test_operator_annotation_survives_compact_ui_without_financial_change(self):
        row=dict(outcome='unattributed_close',net_pnl_usdt='0.67',evaluation_eligible=False,
                 operator_intervention=dict(action='MANUAL_CLOSE',confirmed_by='HUMAN_OPERATOR'))
        result=APP.compact_closed_trade(APP.normalize_closed_trade(row))
        self.assertEqual(result['operator_intervention'],row['operator_intervention'])
        self.assertEqual(result['outcome'],row['outcome'])
        self.assertEqual(result['net_pnl_usdt'],row['net_pnl_usdt'])
        source=(APP_PATH.parent/'static/app.js').read_text(encoding='utf-8')
        self.assertIn('Manuel müdahale · değerlendirme dışı',source)

    def test_versioned_new_close_uses_db_time_without_migration_rewrite(self):
        row=dict(closed_at='2026-10-06T14:00:00Z',updated_at='2026-10-06T14:00:10Z',
                 db_materialized_at='2026-10-06T14:00:20Z')
        legacy=APP.normalize_closed_trade(dict(row))
        self.assertEqual(legacy['sync_delay_seconds'],10)
        current=APP.normalize_closed_trade(dict(row,publication_timing_version=2))
        self.assertEqual(current['sync_delay_seconds'],20)
        self.assertEqual(current['sync_timing_source'],'duckdb_commit_ready')
        self.assertEqual(APP.compact_closed_trade(current)['publication_timing_version'],2)

    def test_invalid_or_older_db_time_does_not_replace_published_time(self):
        for value in ['invalid','2026-10-06T13:59:59Z']:
            row=APP.normalize_closed_trade(dict(closed_at='2026-10-06T14:00:00Z',
                updated_at='2026-10-06T14:00:10Z',db_materialized_at=value,publication_timing_version=2))
            self.assertEqual(row['sync_delay_seconds'],10)

    def test_file_fallback_covers_bounded_canonical_ledger(self) -> None:
        source = APP_PATH.read_text(encoding="utf-8")
        self.assertIn('read_jsonl_head(files["closed_trades"], limit=5000)', source)

    def test_active_closed_trades_includes_signal_and_cpc_but_excludes_retired_lineages(self) -> None:
        rows = [
            {"source_label": "Signal", "net_pnl_usdt": "1.25"},
            {"source_label": "CPC", "net_pnl_usdt": "1.05"},
            {"source_label": "LLM", "net_pnl_usdt": "-9"},
            {"source_label": "Shadow", "net_pnl_usdt": "2"},
        ]

        self.assertEqual(APP.active_closed_trades(rows), rows[:2])

    def test_closed_source_breakdown_preserves_audit_totals(self) -> None:
        rows = [
            {"source_label": "Signal", "net_pnl_usdt": "1.25"},
            {"source_label": "Signal", "realized_pnl_usdt": "0.75"},
            {"source_label": "LLM", "net_pnl_usdt": "-9"},
        ]

        self.assertEqual(
            APP.closed_source_breakdown(rows),
            {
                "LLM": {"closed_count": 1, "net_pnl_usdt": -9.0},
                "Signal": {"closed_count": 2, "net_pnl_usdt": 2.0},
            },
        )

    def test_current_cohort_never_accepts_generic_cpc_or_time_based_lineage(self):
        old = {"source_label": "CPC", "engine": "cpc_alpha_program_v1",
               "closed_at": "2099-01-01T00:00:00Z", "net_pnl_usdt": "500"}
        current = {"source_label": "CPC", "reporting_cohort_id": "cpc_successor_v1", "net_pnl_usdt": "2"}
        rows = [old, current, dict(current, reporting_cohort_id="v7"),
                dict(current, source_label="LLM")]
        with patch.object(APP, 'SUCCESSOR_EVALUATION_POLICY', Path('/nonexistent-test-policy.json')):
            self.assertEqual(APP.current_reporting_closed_trades(rows), [current])
        self.assertEqual(APP.milestone_performance([], APP.current_reporting_closed_trades([old]))['closed_count'], 0)
        self.assertEqual(len(rows), 4)  # archive is untouched

    def test_frozen_plan_lineage_is_retained_and_conflicts_fail_closed(self):
        row = {"source_plan": {"reporting_cohort_id": "cpc_successor_v1"}}
        value = APP.compact_closed_trade(APP.normalize_closed_trade(row))
        self.assertEqual(value['reporting_cohort_id'], 'cpc_successor_v1')
        conflict = APP.normalize_closed_trade(dict(row, reporting_cohort_id='v7'))
        self.assertIsNone(conflict['reporting_cohort_id'])

    def test_ui_defaults_to_new_cohort_and_preserves_archive_selector(self):
        template=(APP_PATH.parent/'templates/index.html').read_text(encoding='utf-8')
        self.assertIn('value="current" selected', template)
        self.assertIn('value="all">Arşiv', template)
        source=APP_PATH.read_text(encoding='utf-8')
        self.assertIn('closed_sorted = current_reporting_closed_trades(closed_all_sorted)', source)

    def test_source_cash_retains_both_incident_winner_and_loser_without_reclassifying(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'policy.json'
            path.write_text(json.dumps(dict(entries_from_ms=1000,evaluation_id='epoch')))
            base=dict(source_label='Signal',reporting_cohort_id='cpc_successor_v1',
                      evaluation_id='epoch',opened_at='2026-10-05T08:00:00Z')
            clean=dict(base,id='clean',evaluation_eligible=True,net_pnl_usdt='-2')
            win=dict(base,id='win',evaluation_eligible=False,evaluation_reason='EXECUTION_INCIDENT',net_pnl_usdt='3')
            loss=dict(base,id='loss',evaluation_eligible=False,evaluation_reason='EXECUTION_INCIDENT',net_pnl_usdt='-4')
            rows=[clean,win,loss,dict(win,id='old',evaluation_id='prior'),
                  dict(win,id='legacy',reporting_cohort_id='v7')]
            with patch.object(APP,'SUCCESSOR_EVALUATION_POLICY',path):
                self.assertEqual(APP.current_lineage_closed_trades(rows),[clean,win,loss])
                self.assertEqual(APP.current_reporting_closed_trades(rows),[clean])
            self.assertFalse(win['evaluation_eligible']);self.assertFalse(loss['evaluation_eligible'])
            self.assertEqual(APP.pnl_summary([],[clean,win,loss])['net_pnl_usdt'],-3)

    def test_invalid_policy_does_not_invent_current_account_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'policy.json';path.write_text('{}')
            with patch.object(APP,'SUCCESSOR_EVALUATION_POLICY',path):
                self.assertEqual(APP.current_lineage_closed_trades([dict(source_label='Signal',
                    reporting_cohort_id='cpc_successor_v1')]),[])

    def test_incident_view_has_bounded_separate_payload_and_clear_net_labels(self):
        template=(APP_PATH.parent/'templates/index.html').read_text(encoding='utf-8')
        frontend=(APP_PATH.parent/'static/app.js').read_text(encoding='utf-8')
        backend=APP_PATH.read_text(encoding='utf-8')
        self.assertIn('value="current_excluded"',template)
        self.assertIn('Temiz Örneklem · Net',frontend)
        self.assertIn('Kaynak Kapanışları · Net',frontend)
        self.assertIn('"closed_trades_evaluation_excluded": evaluation_excluded[:128]',backend)


if __name__ == "__main__":
    unittest.main()
