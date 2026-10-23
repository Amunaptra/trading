import copy
import importlib.util
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

PATH=Path(__file__).resolve().parents[1]/'ui/app.py'
spec=importlib.util.spec_from_file_location('epoch_ui',PATH)
APP=importlib.util.module_from_spec(spec);spec.loader.exec_module(APP)

class UiEpochTests(unittest.TestCase):
    def test_entry_not_close_time_boundary_with_cash_and_incident_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);policy=root/'financial.json';epoch=root/'ui_epoch.json'
            policy.write_text(json.dumps(dict(evaluation_id='original',entries_from_ms=1)))
            epoch.write_text(json.dumps(dict(schema='V4UiEvaluationEpochV1',id='fresh',entries_from_ms=1792339200000)))
            base=dict(source_label='Signal',reporting_cohort_id='cpc_successor_v1',evaluation_id='original',
                      evaluation_eligible=True,net_pnl_usdt='-1',closed_at='2026-10-19T20:00:00Z')
            old=dict(base,id='old_open_late_close',opened_at='2026-10-18T15:59:59.999Z')
            fresh=dict(base,id='fresh',opened_at='2026-10-18T16:00:00Z')
            incident=dict(fresh,id='incident',evaluation_eligible=False,evaluation_reason='EXECUTION_INCIDENT',net_pnl_usdt='4')
            unknown=dict(base,id='unknown',opened_at=None)
            rows=[old,fresh,incident,unknown];before=copy.deepcopy(rows)
            with patch.object(APP,'SUCCESSOR_EVALUATION_POLICY',policy),patch.object(APP,'UI_EVALUATION_EPOCH',epoch):
                self.assertEqual(APP.current_lineage_closed_trades(rows),[fresh,incident])
                self.assertEqual(APP.current_reporting_closed_trades(rows),[fresh])
                self.assertEqual(APP.active_closed_trades(rows),rows)
            self.assertEqual(rows,before)

    def test_absent_epoch_preserves_legacy_and_invalid_never_claims_zero_success(self):
        with tempfile.TemporaryDirectory() as d:
            epoch=Path(d)/'epoch.json'
            with patch.object(APP,'UI_EVALUATION_EPOCH',epoch):
                self.assertIsNone(APP.load_ui_evaluation_epoch())
                epoch.write_text('{}')
                with self.assertRaises(ValueError):APP.load_ui_evaluation_epoch()

    def test_display_epoch_does_not_reclassify_financial_policy_or_reservations(self):
        source=PATH.read_text(encoding='utf-8')
        self.assertIn('"ui_epoch": load_ui_evaluation_epoch()',source)
        policy=(Path(__file__).resolve().parents[1]/'src/successor_evaluation_v2.py').read_text()
        self.assertNotIn('ui_evaluation_epoch',policy)

if __name__=='__main__':unittest.main()
