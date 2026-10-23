"""Cadence and actual Linux sync stage order; no network or exchange writes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from execution_layer_v4 import sync_closed_trades_once as m


class ClosedCadenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'config').mkdir()
        self.runtime=self.root/'runtime';self.runtime.mkdir()
        (self.root/'config/successor_demo_activation_v2.json').write_text(json.dumps(dict(
            execution_authority='V4_DEMO_SUCCESSOR_V2',environment='binance_futures_demo')))
        self.root_patch=patch.object(m,'ROOT',self.root);self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def test_cold_due_once_hot_every_cycle_and_pause_still_syncs(self):
        only,info=m.active_owner_scan({},self.runtime,1000)
        self.assertFalse(only);self.assertTrue(info['legacy_due'])
        only,info=m.active_owner_scan({},self.runtime,2000)
        self.assertTrue(only);self.assertFalse(info['legacy_due'])
        only,info=m.active_owner_scan({},self.runtime,901000)
        self.assertFalse(only);self.assertTrue(info['legacy_due'])

    def test_legacy_owner_and_environment_retain_full_scan(self):
        for activation in ({},{'execution_authority':'V4_DEMO_SUCCESSOR_V2','environment':'mainnet'}):
            (self.root/'config/successor_demo_activation_v2.json').write_text(json.dumps(activation))
            self.assertFalse(m.active_owner_scan({},self.runtime,1000)[0])
        self.assertFalse((self.runtime/'closed_legacy_scan_cadence.json').exists())

    def test_corrupt_oversize_future_cadence_repairs_without_cold_burst(self):
        path=self.runtime/'closed_legacy_scan_cadence.json'
        for raw in ('{broken','x'*4097,json.dumps(dict(schema_version='ClosedLegacyScanCadenceV1',last_attempt_ms=2000))):
            path.write_text(raw)
            only,info=m.active_owner_scan({},self.runtime,1000)
            self.assertTrue(only);self.assertEqual(info['quality'],'DEGRADED')
            state=json.loads(path.read_text())
            self.assertTrue(info['repaired']);self.assertIsNone(state['last_attempt_ms'])
            self.assertEqual(state['defer_until_ms'],901000)
            self.assertTrue(m.active_owner_scan({},self.runtime,900999)[0])
            only,info=m.active_owner_scan({},self.runtime,901000)
            self.assertFalse(only);self.assertTrue(info['legacy_due'])
            self.assertEqual(json.loads(path.read_text())['last_attempt_ms'],901000)
            self.assertTrue(m.active_owner_scan({},self.runtime,901001)[0])

    def test_non_object_wrong_schema_and_boolean_timestamp_recover(self):
        path=self.runtime/'closed_legacy_scan_cadence.json'
        for state in ([],None,{},dict(schema_version='bad',last_attempt_ms=0),
                      dict(schema_version='ClosedLegacyScanCadenceV1',last_attempt_ms=True)):
            path.write_text(json.dumps(state))
            only,info=m.active_owner_scan({},self.runtime,1000)
            self.assertTrue(only);self.assertTrue(info['repaired'])

    def test_v1_state_is_backward_compatible_and_promoted_only_when_due(self):
        path=self.runtime/'closed_legacy_scan_cadence.json'
        raw=json.dumps(dict(schema_version='ClosedLegacyScanCadenceV1',last_attempt_ms=1000))
        path.write_text(raw)
        self.assertTrue(m.active_owner_scan({},self.runtime,2000)[0])
        self.assertEqual(path.read_text(),raw)
        self.assertFalse(m.active_owner_scan({},self.runtime,901000)[0])
        self.assertEqual(json.loads(path.read_text())['schema_version'],'ClosedLegacyScanCadenceV2')

    def test_repair_write_failure_keeps_hot_and_preserves_raw(self):
        path=self.runtime/'closed_legacy_scan_cadence.json';path.write_text('{broken')
        with patch.object(m,'atomic_write',side_effect=PermissionError('denied')):
            only,info=m.active_owner_scan({},self.runtime,1000)
        self.assertTrue(only);self.assertFalse(info['repaired'])
        self.assertEqual(info['reason'],'legacy_cadence_repair_failed')
        self.assertEqual(path.read_text(),'{broken')

    def test_due_attempt_write_failure_preserves_valid_cache_and_hot_scan(self):
        path=self.runtime/'closed_legacy_scan_cadence.json'
        raw=json.dumps(dict(schema_version='ClosedLegacyScanCadenceV2',last_attempt_ms=1000,defer_until_ms=0))
        path.write_text(raw)
        with patch.object(m,'atomic_write',side_effect=PermissionError('denied')):
            only,info=m.active_owner_scan({},self.runtime,901000)
        self.assertTrue(only);self.assertEqual(info['quality'],'DEGRADED')
        self.assertEqual(info['reason'],'legacy_cadence_attempt_write_failed')
        self.assertFalse(info['legacy_due']);self.assertEqual(path.read_text(),raw)
        self.assertFalse(m.active_owner_scan({},self.runtime,901001)[0])
        self.assertEqual(json.loads(path.read_text())['last_attempt_ms'],901001)

    def test_first_attempt_io_failure_does_not_create_fake_timestamp_or_cold_burst(self):
        path=self.runtime/'closed_legacy_scan_cadence.json'
        with patch.object(m,'atomic_write',side_effect=OSError(28,'full')):
            for stamp in (1000,2000):
                only,info=m.active_owner_scan({},self.runtime,stamp)
                self.assertTrue(only);self.assertEqual(info['error_type'],'OSError')
        self.assertFalse(path.exists())
        self.assertFalse(m.active_owner_scan({},self.runtime,3000)[0])
        self.assertTrue(m.active_owner_scan({},self.runtime,3001)[0])

    def test_actual_main_still_builds_and_publishes_hot_closes_on_attempt_io_failure(self):
        from contextlib import ExitStack
        actual_write=m.atomic_write
        def write(path,value):
            if path.name=='closed_legacy_scan_cadence.json':raise PermissionError('controlled fault')
            actual_write(path,value)
        with ExitStack() as stack:
            stack.enter_context(patch.object(m.sys,'argv',['sync_closed_trades_once.py','--active-owner-first']))
            stack.enter_context(patch.object(m,'atomic_write',side_effect=write))
            build=stack.enter_context(patch.object(m,'build_closed_rows',return_value=[]))
            stack.enter_context(patch.object(m,'load_cpc_journal_close_reasons',return_value={}))
            stack.enter_context(patch('execution_layer_v4.src.successor_evaluation_v2.annotate_closes',return_value=[]))
            stack.enter_context(patch('builtins.print'))
            self.assertEqual(m.main(),0)
        self.assertTrue(build.call_args.kwargs['successor_only'])
        report=json.loads((self.runtime/'closed_trades_report.json').read_text())
        self.assertEqual(report['status'],'degraded')
        self.assertEqual(report['scan']['reason'],'legacy_cadence_attempt_write_failed')
        self.assertTrue((self.runtime/'closed_trades.jsonl').exists())

    def test_recovery_survives_reopen_and_clock_rollback_without_scan_storm(self):
        path=self.runtime/'closed_legacy_scan_cadence.json';path.write_text('{broken')
        self.assertTrue(m.active_owner_scan({},self.runtime,1000000)[0])
        self.assertTrue(m.active_owner_scan({},self.runtime,1000001)[0])
        only,info=m.active_owner_scan({},self.runtime,1000)
        self.assertTrue(only);self.assertTrue(info['repaired'])
        self.assertEqual(json.loads(path.read_text())['defer_until_ms'],901000)

    @unittest.skipUnless(os.name=='posix','actual Linux symlink required')
    def test_unowned_symlink_is_not_replaced(self):
        target=self.runtime/'foreign.json';target.write_text('{broken')
        path=self.runtime/'closed_legacy_scan_cadence.json';path.symlink_to(target)
        only,info=m.active_owner_scan({},self.runtime,1000)
        self.assertTrue(only);self.assertEqual(info['reason'],'legacy_cadence_unreadable')
        self.assertTrue(path.is_symlink());self.assertEqual(target.read_text(),'{broken')

    def test_interval_is_configured_and_bounded(self):
        self.assertFalse(m.active_owner_scan({'closed_sync_legacy_catchup_seconds':60},self.runtime,1000)[0])
        self.assertTrue(m.active_owner_scan({'closed_sync_legacy_catchup_seconds':60},self.runtime,60999)[0])
        self.assertFalse(m.active_owner_scan({'closed_sync_legacy_catchup_seconds':60},self.runtime,61000)[0])
        for value in (0,59,86401):
            with self.assertRaises(ValueError):m.active_owner_scan({'closed_sync_legacy_catchup_seconds':value},self.runtime,62000)


@unittest.skipUnless(shutil.which('bash') and shutil.which('flock'),'actual Linux shell required')
class ClosedSyncOrderTests(unittest.TestCase):
    def run_fixture(self,fail=False):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);binary=root/'bin';binary.mkdir();calls=root/'calls'
            python=binary/'python3'
            python.write_text('#!/bin/sh\n[ "$1" = "-" ] && exit 0\nprintf "%s\\n" "$*" >> "$TEST_CALLS"\n'
                'if [ "$1" = "sync_closed_trades_once.py" ] && [ "$TEST_FAIL" = "1" ]; then exit 7; fi\n')
            python.chmod(0o755)
            source=Path(os.environ.get('TEST_SYNC_SCRIPT',str(Path(__file__).resolve().parents[1]/'run_sync_once.sh'))).read_text()
            script=root/'run.sh'
            source=source.replace('ROOT="/srv/ai-server/trading/execution_layer_v4"',f'ROOT="{root}"',1)
            source=source.replace('LOCK="/tmp/execution-layer-v4-sync.lock"',f'LOCK="{root}/sync.lock"',1)
            script.write_text(source)
            telemetry=Path(os.environ.get('TEST_TELEMETRY_SYNC_SCRIPT',str(Path(__file__).resolve().parents[1]/'run_sync_telemetry_once.sh'))).read_text()
            telemetry=telemetry.replace('ROOT="/srv/ai-server/trading/execution_layer_v4"',f'ROOT="{root}"',1)
            telemetry=telemetry.replace('LOCK="/tmp/execution-layer-v4-telemetry-sync.lock"',f'LOCK="{root}/telemetry.lock"',1)
            (root/'run_sync_telemetry_once.sh').write_text(telemetry)
            result=subprocess.run(['bash',str(script)],capture_output=True,text=True,timeout=5,
                env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],
                    TEST_CALLS=str(calls),TEST_FAIL='1' if fail else '0'))
            self.assertEqual(result.returncode,0,result.stderr)
            import time
            deadline=time.monotonic()+3
            while time.monotonic()<deadline:
                path=root/'logs/sync_telemetry.log'
                if path.exists() and 'v4 telemetry done' in path.read_text():break
                time.sleep(.01)
            else:self.fail('bounded telemetry worker did not finish')
            self.assertTrue(calls.exists(), (root/'logs/sync.log').read_text()+'\n'+path.read_text())
            return calls.read_text().splitlines(),(root/'logs/sync.log').read_text()+'\n'+path.read_text()

    def test_closed_and_database_publish_before_general_fill_scan(self):
        calls,log=self.run_fixture()
        wake=[call for call in calls if call.startswith('wake_closed_sync_once.py ')]
        if wake:
            self.assertEqual(len(wake),1)
            self.assertGreater(calls.index(wake[0]),calls.index('materialize_closed_trades_duckdb.py'))
        calls=[call for call in calls if not call.startswith('wake_closed_sync_once.py ')]
        self.assertEqual(calls,['sync_closed_trades_once.py --active-owner-first',
            'materialize_closed_trades_duckdb.py','sync_recent_fills_once.py','telemetry_audit_once.py',
            '-m tools.refresh_successor_funding'])
        self.assertLess(log.index('STEP_DONE materialize'),log.index('STEP_DONE sync_recent'))

    def test_closed_failure_is_logged_and_previous_db_can_still_materialize(self):
        calls,log=self.run_fixture(fail=True)
        self.assertIn('sync_closed_trades_once.py timeout_or_failed status=7',log)
        self.assertEqual(calls[1],'materialize_closed_trades_duckdb.py')


if __name__=='__main__':unittest.main()
