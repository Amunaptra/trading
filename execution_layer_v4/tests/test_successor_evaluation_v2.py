import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from execution_layer_v4.src.successor_evaluation_v2 import classify, annotate_closes
from execution_layer_v4.tests import test_successor_dispatch_v2 as dispatcher_fixtures


POLICY = dict(schema_version='SuccessorEvaluationV2', evaluation_id='clean-test',
              entries_from_ms=1000, incident_plan_hashes=['historical-incident'])
ROW = dict(reporting_cohort_id='cpc_successor_v1', plan_hash='hash',
           opened_at='2026-10-05T08:00:00Z', net_pnl_usdt='2')
PROOF = dict(intent=dict(plan_hash='hash'), signal_plan={}, verified_protection=[{}, {}])


class EvaluationTests(unittest.TestCase):
    def test_incident_winner_and_loser_excluded_without_changing_pnl(self):
        for pnl in ('2', '-4'):
            row = dict(ROW, net_pnl_usdt=pnl)
            for evidence in (dict(PROOF, execution_incident={'stage': 'protection'}),
                             dict(PROOF, emergency_exit_attempted=True)):
                out = classify(row, POLICY, evidence)
                self.assertFalse(out['evaluation_eligible'])
                self.assertEqual(out['evaluation_reason'], 'EXECUTION_INCIDENT')
                self.assertEqual(out['net_pnl_usdt'], pnl)
                self.assertNotIn('evaluation_id', row)

    def test_boundary_is_entry_not_close_and_identity_required(self):
        row = dict(ROW, opened_at='1970-01-01T00:00:00Z', closed_at='2099-01-01T00:00:00Z')
        self.assertEqual(classify(row, POLICY, PROOF)['evaluation_reason'], 'PRE_CLEAN_START')
        self.assertTrue(classify(ROW, POLICY, PROOF)['evaluation_eligible'])
        self.assertFalse(classify(ROW, POLICY, dict(PROOF, intent={}))['evaluation_eligible'])
        self.assertFalse(classify(ROW, POLICY)['evaluation_eligible'])
        self.assertFalse(classify(ROW, POLICY, dict(PROOF, signal_plan={'synthetic_test':True}))['evaluation_eligible'])
        self.assertFalse(classify(ROW, POLICY, dict(PROOF, verified_protection=[]))['evaluation_eligible'])

    def test_missing_database_is_visible_unverified_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); config=root/'execution_layer_v4/config'; config.mkdir(parents=True)
            (config/'successor_evaluation_v2.json').write_text(json.dumps(POLICY))
            first=annotate_closes(root,[ROW]); second=annotate_closes(root,first)
            self.assertEqual(first, second)
            self.assertEqual(first[0]['evaluation_reason'], 'EXECUTION_EVIDENCE_UNAVAILABLE')

    def test_ui_scope_retains_archive_and_rejects_stale_projection(self):
        from execution_layer_v4.tests.test_ui_closed_source_scope import APP
        with tempfile.TemporaryDirectory() as tmp:
            config=Path(tmp)/'policy.json'; config.write_text(json.dumps(POLICY))
            valid=dict(classify(ROW,POLICY,PROOF),source_label='CPC')
            rows=[valid,dict(valid,evaluation_eligible=False),dict(valid,evaluation_id='stale'),
                  dict(valid,opened_at='1970-01-01T00:00:00Z')]
            with patch.object(APP,'SUCCESSOR_EVALUATION_POLICY',config):
                self.assertEqual(APP.current_reporting_closed_trades(rows),[valid])
            self.assertEqual(len(rows),4)

    def test_failure_evidence_survives_later_successful_recovery(self):
        fixture=dispatcher_fixtures.DispatcherTests(); self.addCleanup(fixture.doCleanups)
        args,ledger,reservation,gateway,clock,dispatcher=fixture.setup_case()
        gateway.protected=False
        dispatcher.dispatch_reserved(reservation)
        saved=ledger.active()[0]
        self.assertTrue(saved['execution_incident'])
        # Health repaired without rewriting the immutable incident proof.
        ledger.save_protection(candidate_id=saved['candidate_id'],orders=[{'algoId':1},{'algoId':2}])
        repaired=ledger.active()[0]
        self.assertNotIn('recovery_failure',repaired)
        self.assertEqual(repaired['execution_incident'],saved['execution_incident'])


if __name__=='__main__': unittest.main()
