import importlib.util
import json
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / 'ui/app.py'
SPEC = importlib.util.spec_from_file_location('successor_ui_app', PATH)
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


class SuccessorUiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.patcher = patch.object(APP, 'RESEARCH_RUNTIME', self.root)
        self.patcher.start()
        self.stamp = int(time.time()*1000)
        for name, schema in [('structure_sweep', 'CPCSuccessorStructureShortlistV1'),
                             ('sweep_worker', 'CPCSuccessorSweepWorkerStatusV1'),
                             ('forward_capture', 'CPCSuccessorForwardCaptureStatusV1'),
                             ('funding', 'CPCSuccessorFundingStatusV1')]:
            self.write(name, dict(schema_version=schema, runtime_authority='NONE', execution_authority='NONE',
                eligible_for_execution=False, updated_at_ms=self.stamp, health_state='HEALTHY'))
        with closing(sqlite3.connect(self.root/'cpc_successor_forward.sqlite')) as db, db:
            db.executescript('CREATE TABLE snapshots(symbol,side,decision_time,snapshot_id PRIMARY KEY,payload_json);'
                'CREATE INDEX chronology ON snapshots(decision_time);'
                'CREATE TABLE outcomes(snapshot_id PRIMARY KEY,status,closed_at_ms,payload_json);'
                'CREATE TABLE funding_labels(snapshot_id PRIMARY KEY,payload_json);')

    def write(self, name, value):
        (self.root/f'cpc_successor_{name}_latest.json').write_text(json.dumps(value), encoding='utf-8')

    def tearDown(self):
        self.patcher.stop()
        self.temp.cleanup()

    def test_empty_is_healthy_and_no_legacy_reader_or_exchange_used(self):
        with patch.object(APP, 'read_jsonl_tail', side_effect=AssertionError('legacy_read')):
            result = APP.successor_overview_payload()
        self.assertEqual(result['health_state'], 'HEALTHY')
        self.assertEqual(result['ledger']['counts']['snapshots'], 0)
        self.assertEqual(result['execution_authority'], 'NONE')
        self.assertEqual(result['selection_state'], 'ZERO_STRICT_CANDIDATES')

    def test_stale_missing_corrupt_and_authority_drift_visible_not_zero(self):
        self.write('structure_sweep', dict(schema_version='CPCSuccessorStructureShortlistV1', runtime_authority='NONE',
            execution_authority='NONE', eligible_for_execution=False, updated_at_ms=self.stamp-5_000_000))
        (self.root/'cpc_successor_forward_capture_latest.json').unlink()
        self.write('funding', dict(schema_version='CPCSuccessorFundingStatusV1', runtime_authority='EXECUTE',
            execution_authority='NONE', eligible_for_execution=False, updated_at_ms=self.stamp))
        result = APP.successor_overview_payload()
        self.assertEqual(result['health_state'], 'DEGRADED')
        self.assertFalse(result['sources']['sweep']['available'])
        self.assertEqual(result['sweep'], {})
        self.assertEqual(len(result['diagnostics']), 3)

    def test_read_bounds_and_connection_recovery(self):
        self.write('forward_capture', 'x'*300_000)
        self.assertEqual(APP.successor_overview_payload()['health_state'], 'DEGRADED')
        self.write('forward_capture', dict(schema_version='CPCSuccessorForwardCaptureStatusV1', runtime_authority='NONE',
            execution_authority='NONE', eligible_for_execution=False, updated_at_ms=self.stamp, diagnostics=[]))
        self.assertEqual(APP.successor_overview_payload()['health_state'], 'HEALTHY')

    def test_real_result_projection_is_bounded_and_read_only(self):
        path=self.root/'cpc_successor_forward.sqlite'
        with closing(sqlite3.connect(path)) as db, db:
            for i in range(20):
                db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?)',('BTCUSDT','long',i,str(i),
                    json.dumps({'measurement_cohort': 'REJECTED_CONTROL' if i == 19 else 'STRICT_ELIGIBLE',
                                'selection_rejection_reasons': ['movement_overextended'] if i == 19 else []})))
            db.execute('INSERT INTO outcomes VALUES(?,?,?,?)',('19','CLOSED',30,json.dumps({'outcome':'TARGET','estimated_net_r_ex_funding':1.9})))
            db.execute('INSERT INTO funding_labels VALUES(?,?)',('19',json.dumps({'status':'COMPLETE','estimated_net_r_including_funding':1.8})))
        original=path.read_bytes()
        result=APP.successor_overview_payload()
        self.assertEqual(result['ledger']['counts']['closed'],1)
        self.assertEqual(len(result['ledger']['rows']),12)
        self.assertEqual(result['ledger']['rows'][0]['estimated_net_r_including_funding'],1.8)
        self.assertEqual(result['ledger']['counts']['rejected_controls'], 1)
        self.assertEqual(result['ledger']['rows'][0]['measurement_cohort'], 'REJECTED_CONTROL')
        self.assertEqual(path.read_bytes(),original)

    def test_route_no_store_and_distinct_legacy_label(self):
        response=APP.create_app().test_client().get('/api/cpc/successor/overview')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers['Cache-Control'],'no-store')
        app=APP.create_app(); app.template_folder=str(PATH.parent/'templates')
        html=app.test_client().get('/').get_data(as_text=True)
        self.assertIn('id="successor"',html)
        self.assertNotIn('id="cpc"',html)
        self.assertNotIn('CPC Motor Izleme',html)


if __name__=='__main__':
    unittest.main()
