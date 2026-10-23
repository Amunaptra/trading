import json
from pathlib import Path
import tempfile
import unittest
from execution_layer_v4.src.operator_intervention_projection import load_notes, project


class OperatorProjectionTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id='ENA_x',symbol='ENAUSDT',side='long',plan_hash='x',
                        opened_at='2026-10-08T20:15:07Z',closed_at='2026-10-08T22:25:24Z',
                        status='closed',evaluation_eligible=False,evaluation_reason='EXECUTION_INCIDENT',
                        outcome='unattributed_close',net_pnl_usdt='0.67440560')
        self.note = {k:self.row[k] for k in ('id','symbol','side','plan_hash','opened_at','closed_at')}
        self.note.update(action='MANUAL_CLOSE',confirmed_by='HUMAN_OPERATOR',
                         confirmed_at='2026-10-09T09:55:02Z',confirmation_reference='direct-user-reply')

    def test_exact_note_adds_display_only_without_mutation(self):
        out=project(self.row,{self.row['id']:self.note})
        self.assertIn('operator_intervention',out)
        self.assertNotIn('operator_intervention',self.row)
        for key,value in self.row.items(): self.assertEqual(out[key],value)

    def test_identity_mismatch_never_matches_other_same_symbol_trade(self):
        for key in ('id','symbol','side','plan_hash','opened_at','closed_at'):
            row=dict(self.row,**{key:'other'})
            self.assertEqual(project(row,{self.row['id']:self.note}),row)

    def test_eligible_or_open_trade_not_overlaid(self):
        for change in ({'evaluation_eligible':True},{'evaluation_eligible':None},{'status':'open'}):
            row=dict(self.row,**change)
            self.assertEqual(project(row,{self.row['id']:self.note}),row)

    def test_bounded_loader_valid_absent_malformed_duplicate(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); path=root/'execution_layer_v4/config/operator_interventions_v1.json'
            self.assertEqual(load_notes(root),({},'ABSENT'))
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(schema_version='OperatorInterventionsV1',notes=[self.note])))
            self.assertEqual(load_notes(root),({self.row['id']:self.note},'VALIDATED'))
            for raw in ('{', 'x'*65537, json.dumps(dict(schema_version='OperatorInterventionsV1',notes=[self.note,self.note])),
                        json.dumps(dict(schema_version='OperatorInterventionsV1',notes=[dict(self.note,confirmed_by='INFERRED')]))):
                path.write_text(raw)
                self.assertEqual(load_notes(root),({},'INVALID_NOT_APPLIED'))
