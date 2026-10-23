"""Real Linux shell/locks: slow ancillary reads must not delay close publication."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


@unittest.skipUnless(os.name=='posix' and shutil.which('bash') and shutil.which('flock'), 'Linux locks required')
class TelemetryIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.binary=self.root/'bin';self.binary.mkdir()
        self.calls=self.root/'calls'
        fake=self.binary/'python3'
        fake.write_text('#!/bin/bash\n[ "$1" = "-" ] && exit 0\n'
            'echo "$1" >> "$TEST_CALLS"\n'
            'if [ "$1" = "sync_recent_fills_once.py" ]; then\n'
            ' touch "$TEST_ROOT/started"\n'
            ' while [ ! -f "$TEST_ROOT/release" ]; do sleep .02; done\n'
            ' [ "$TEST_FAIL" = "1" ] && exit 7\n'
            'fi\nexit 0\n')
        fake.chmod(0o755)
        self.env=dict(os.environ,PATH=str(self.binary)+os.pathsep+os.environ['PATH'],
            TEST_ROOT=str(self.root),TEST_CALLS=str(self.calls),TEST_FAIL='0')
        for name,envvar,lock in (('run_sync_once.sh','TEST_SYNC_SCRIPT','execution-layer-v4-sync.lock'),
                ('run_sync_telemetry_once.sh','TEST_TELEMETRY_SYNC_SCRIPT','execution-layer-v4-telemetry-sync.lock')):
            source=Path(os.environ.get(envvar,str(Path(__file__).resolve().parents[1]/name))).read_text()
            source=source.replace('ROOT="/srv/ai-server/trading/execution_layer_v4"',f'ROOT="{self.root}"',1)
            source=source.replace(f'LOCK="/tmp/{lock}"',f'LOCK="{self.root}/{lock}"',1)
            (self.root/name).write_text(source)
        # Release workers even if an assertion fails; wait before removing fixture.
        self.addCleanup(self.finish)

    def finish(self):
        (self.root/'release').touch()
        path=self.root/'execution-layer-v4-telemetry-sync.lock'
        subprocess.run(['flock','-w','3',str(path),'true'],timeout=4,check=True)

    def cycle(self):
        result=subprocess.run(['bash',str(self.root/'run_sync_once.sh')],env=self.env,
            capture_output=True,text=True,timeout=2)
        self.assertEqual(result.returncode,0,result.stderr)

    def started(self):
        deadline=time.monotonic()+2
        while not (self.root/'started').exists():
            if time.monotonic()>deadline:self.fail('worker not started')
            time.sleep(.01)

    def test_slow_history_does_not_hold_financial_lock_or_block_next_cycle(self):
        self.cycle();self.started()
        result=subprocess.run(['flock','-n',str(self.root/'execution-layer-v4-sync.lock'),'true'])
        self.assertEqual(result.returncode,0,'background inherited financial lock')
        self.cycle()
        calls=self.calls.read_text().splitlines()
        self.assertEqual(calls.count('sync_closed_trades_once.py'),2)
        self.assertEqual(calls.count('materialize_closed_trades_duckdb.py'),2)
        self.assertEqual(calls.count('sync_recent_fills_once.py'),1)
        self.assertNotIn('telemetry_audit_once.py',calls)

    def test_telemetry_failure_is_logged_and_next_worker_recovers(self):
        self.env['TEST_FAIL']='1';self.cycle();self.started();self.finish()
        log=(self.root/'logs/sync_telemetry.log').read_text()
        self.assertIn('timeout_or_failed status=7',log)
        self.assertIn('telemetry_audit_once.py',self.calls.read_text())
        self.env['TEST_FAIL']='0';self.cycle()
        deadline=time.monotonic()+2
        while self.calls.read_text().splitlines().count('telemetry_audit_once.py')<2:
            if time.monotonic()>deadline:self.fail('next telemetry worker failed to recover')
            time.sleep(.01)

    def test_existing_financial_lock_still_prevents_second_publisher(self):
        import fcntl
        with (self.root/'execution-layer-v4-sync.lock').open('w') as handle:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.cycle()
        self.assertFalse(self.calls.exists())
        self.assertIn('v4 sync skipped locked', (self.root/'logs/sync.log').read_text())

    def test_timeout_status_releases_ancillary_lock_without_blocking_close(self):
        timeout=self.binary/'timeout'
        timeout.write_text('#!/bin/bash\nif [ "$1" = "45s" ]; then exit 124; fi\nexec /usr/bin/timeout "$@"\n')
        timeout.chmod(0o755)
        self.cycle()
        deadline=time.monotonic()+2
        log=self.root/'logs/sync_telemetry.log'
        while not log.exists() or 'v4 telemetry done' not in log.read_text():
            if time.monotonic()>deadline:self.fail('timeout path did not drain')
            time.sleep(.01)
        self.assertIn('timeout_or_failed status=124',log.read_text())
        self.cycle()
        deadline=time.monotonic()+2
        while log.read_text().count('v4 telemetry done')<2:
            if time.monotonic()>deadline:self.fail('second timeout cycle did not drain')
            time.sleep(.01)


if __name__=='__main__':unittest.main()
