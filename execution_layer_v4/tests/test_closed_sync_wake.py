"""Bounded hints only; no financial data or exchange authority in the watcher."""
import os
import json
import subprocess
import sys
import time
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from execution_layer_v4.wake_closed_sync_once import stamp,watch


class CloseWakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.sqlite';self.path.write_bytes(b'old')
        self.at=0.
    def clock(self):return self.at
    def sleep(self,n):self.at+=n
    def run_watch(self,baseline,call,sleep=None):
        return watch(self.path,baseline,call,seconds=2,poll=.5,clock=self.clock,sleep=sleep or self.sleep)

    def test_unchanged_ledger_does_not_dispatch_or_read_history(self):
        call=Mock();out=self.run_watch(stamp(self.path),call)
        self.assertEqual(out['status'],'WATCH_WINDOW_EXPIRED');call.assert_not_called()
        self.assertEqual(self.at,2)

    def test_change_during_prior_projection_dispatches_once_immediately(self):
        before=stamp(self.path);self.path.write_bytes(b'new closure hint')
        call=Mock(return_value={'returncode':0});out=self.run_watch(before,call)
        self.assertEqual(out['status'],'LEDGER_CHANGE_DISPATCHED');call.assert_called_once()
        self.assertEqual(self.at,0)

    def test_new_change_during_watch_dispatches_once(self):
        before=stamp(self.path)
        def sleep(n):self.sleep(n);self.path.write_bytes(b'changed')
        call=Mock();self.run_watch(before,call,sleep);call.assert_called_once()

    def test_busy_publisher_retries_original_hint_until_acquired(self):
        before=stamp(self.path);self.path.write_bytes(b'close')
        call=Mock(side_effect=[{'returncode':75},{'returncode':0}])
        out=self.run_watch(before,call)
        self.assertEqual(out['status'],'LEDGER_CHANGE_DISPATCHED')
        self.assertEqual(out['lock_busy_retries'],1)
        self.assertEqual(call.call_count,2)
        self.assertEqual(self.at,.5)

    def test_permanently_busy_publisher_has_bounded_retry_not_false_success(self):
        before=stamp(self.path);self.path.write_bytes(b'close')
        call=Mock(return_value={'returncode':75})
        out=self.run_watch(before,call)
        self.assertEqual(out['status'],'LOCK_BUSY_WINDOW_EXPIRED')
        self.assertEqual(out['lock_busy_retries'],4)
        self.assertEqual(self.at,2)

    def test_other_failure_is_visible_and_not_retried_as_lock_contention(self):
        before=stamp(self.path);self.path.write_bytes(b'close')
        call=Mock(return_value={'returncode':1})
        out=self.run_watch(before,call)
        self.assertEqual(out['status'],'LEDGER_CHANGE_DISPATCH_FAILED')
        call.assert_called_once()

    def test_missing_file_keeps_bounded_periodic_fallback(self):
        self.path.unlink();call=Mock();self.run_watch(None,call);call.assert_not_called()
        self.assertEqual(self.at,2)

    def test_symlink_hint_is_not_followed(self):
        other=self.path.with_name('link');other.symlink_to(self.path)
        with self.assertRaisesRegex(ValueError,'symlink'):stamp(other)

    def test_event_mode_cannot_recursively_spawn_watch_and_uses_same_financial_lock(self):
        root=Path(__file__).resolve().parents[1]
        source=Path(os.environ.get('TEST_SYNC_SCRIPT',str(root/'run_sync_once.sh'))).read_text()
        watcher=Path(os.environ.get('TEST_CLOSED_WAKE_SCRIPT',str(root/'wake_closed_sync_once.py'))).read_text()
        self.assertIn('"${1:-}" != "--event-trigger"',source)
        self.assertIn('flock -w 3 9',source)
        self.assertIn('"--event-trigger" ]; then exit 75',source)
        self.assertIn('9>&- </dev/null',source)
        self.assertIn("'--event-trigger'",watcher)
        self.assertIn('close_fds=True',watcher)
        self.assertNotIn('user_trades(',watcher)

    def fixture_process(self,body):
        root=self.path.parent
        (root/'runtime').mkdir()
        ledger=root/'runtime/successor_reservations_v2.sqlite3';ledger.write_bytes(b'new')
        (root/'run_sync_once.sh').write_text('#!/bin/bash\n'+body)
        source=Path(os.environ.get('TEST_CLOSED_WAKE_SCRIPT',str(Path(__file__).resolve().parents[1]/'wake_closed_sync_once.py')))
        return root,[sys.executable,str(source),'--root',str(root),'--baseline','null',
                     '--lock-path',str(root/'wake.lock')]

    def test_actual_process_dispatches_exactly_event_mode_once(self):
        root,args=self.fixture_process('echo "$1" >> calls\n')
        result=subprocess.run(args,capture_output=True,text=True,timeout=3)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((root/'calls').read_text().splitlines(),['--event-trigger'])
        self.assertEqual(json.loads(result.stdout)['exchange_calls_by_watcher'],0)

    def test_actual_process_retries_busy_without_recursive_watcher(self):
        root,args=self.fixture_process('echo "$1" >> calls\nif [ ! -f first ]; then touch first; exit 75; fi\n')
        result=subprocess.run(args,capture_output=True,text=True,timeout=3)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((root/'calls').read_text().splitlines(),['--event-trigger']*2)
        out=json.loads(result.stdout)
        self.assertEqual(out['status'],'LEDGER_CHANGE_DISPATCHED')
        self.assertEqual(out['lock_busy_retries'],1)

    def test_actual_singleflight_rejects_second_watcher_during_first_dispatch(self):
        root,args=self.fixture_process('echo "$1" >> calls\ntouch started\nwhile [ ! -f release ]; do sleep .02; done\n')
        first=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+3
            while not (root/'started').exists():
                if time.monotonic()>deadline:self.fail('first wake did not dispatch')
                time.sleep(.01)
            second=subprocess.run(args,capture_output=True,text=True,timeout=2)
            self.assertEqual(second.returncode,0,second.stderr)
            self.assertEqual((root/'calls').read_text().splitlines(),['--event-trigger'])
        finally:
            (root/'release').touch();first.communicate(timeout=3)


if __name__=='__main__':unittest.main()
