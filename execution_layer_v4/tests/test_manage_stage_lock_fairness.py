"""Actual Linux flock fairness and post-acquire close-corridor checks; no API."""
from pathlib import Path
import os
import shutil
import signal
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which('bash') and shutil.which('flock'),'requires Linux bash/flock')
class ManageStageLockTests(unittest.TestCase):
    def case(self,phase=60):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        folder=Path(temp.name);bin_path=folder/'bin';bin_path.mkdir()
        phase_file=folder/'phase';phase_file.write_text(str(phase))
        for name,body in {
            'date':'#!/bin/sh\ncat "$TEST_PHASE"\n',
            'python3':'#!/bin/sh\nprintf stage_ran\n',
        }.items():
            path=bin_path/name;path.write_text(body);path.chmod(0o755)
        script=Path(os.environ.get('TEST_MANAGE_SCRIPT',str(Path(__file__).resolve().parents[1]/'run_manage_once.sh'))).read_text()
        function=script.split('v4_stage() {',1)[1].split('\n}\n',1)[0]
        command='v4_stage() {'+function+'\n}\nv4_stage 60 unused_fixture.py'
        lock=folder/'write.lock'
        env=dict(os.environ,PATH=str(bin_path)+os.pathsep+os.environ['PATH'],
            LOCK=str(lock),TEST_PHASE=str(phase_file))
        return lock,phase_file,command,env

    def hold(self,lock,seconds):
        proc=subprocess.Popen(['flock','-x',str(lock),'bash','-c',
            'printf "ready\\n"; sleep "$1"','fixture',str(seconds)],stdout=subprocess.PIPE,text=True,start_new_session=True)
        def cleanup():
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGTERM)
            proc.wait(timeout=2)
            proc.stdout.close()
        self.addCleanup(cleanup)
        self.assertEqual(proc.stdout.readline().strip(),'ready')
        return proc

    def test_short_successor_section_is_waited_not_skipped(self):
        lock,phase,command,env=self.case()
        holder=self.hold(lock,.4)
        result=subprocess.run(['bash','-c',command],env=env,capture_output=True,text=True,timeout=4)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('stage_ran',result.stdout)
        self.assertIn('event=done script=unused_fixture.py status=0',result.stdout)
        holder.wait(timeout=1)

    def test_busy_lock_has_bounded_wait_and_no_stage_execution(self):
        lock,phase,command,env=self.case();self.hold(lock,4)
        result=subprocess.run(['bash','-c',command],env=env,capture_output=True,text=True,timeout=3)
        self.assertEqual(result.returncode,75);self.assertEqual(result.stdout,'')

    def test_corridor_and_budget_guard_still_prevent_stage(self):
        for value in (0,19,220,279):
            lock,phase,command,env=self.case(value)
            result=subprocess.run(['bash','-c',command],env=env,capture_output=True,text=True,timeout=1)
            self.assertEqual(result.returncode,75)
            self.assertNotIn('stage_ran',result.stdout)
            self.assertIn('reason=close_corridor',result.stdout)

    def test_corridor_is_rechecked_after_wait_not_before_it(self):
        lock,phase,command,env=self.case(60);holder=self.hold(lock,.5)
        proc=subprocess.Popen(['bash','-c',command],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        phase.write_text('0')
        stdout,stderr=proc.communicate(timeout=3)
        self.assertEqual(proc.returncode,75,stderr);self.assertNotIn('stage_ran',stdout);holder.wait(timeout=1)

    def test_open_position_management_precedes_cleanup(self):
        script=Path(os.environ.get('TEST_MANAGE_SCRIPT',str(Path(__file__).resolve().parents[1]/'run_manage_once.sh'))).read_text()
        names=['timeout 90s python3 lifecycle_reconcile_once.py --read-outside-write-lock','v4_stage 60 protect_position_once.py',
               'timeout 90s python3 profit_lock_mirror_once.py --read-outside-write-lock','v4_stage 35 cancel_stale_entry_orders_once.py',
               'v4_stage 40 cancel_orphan_algo_orders_once.py']
        positions=[script.index(name) for name in names]
        self.assertEqual(positions,sorted(positions))


if __name__=='__main__':unittest.main()
