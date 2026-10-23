from threading import Event,Lock
from unittest import TestCase
from tools.staged_successor_ready_cohort import run_ready_cohort


def p(i):return dict(candidate_id=str(i),symbol='P%dUSDT'%i)


class ReadyCohortTests(TestCase):
    def test_second_ready_enters_before_first_protection_finishes(self):
        first_started=Event();second_started=Event();first_finished=Event();events=[];lock=Lock()
        def worker(plan,admission):
            if plan['candidate_id']=='0':
                first_started.set()
                if not second_started.wait(3):raise AssertionError('ready sibling queued behind protection')
                with lock:events.append('FIRST_PROTECTION_FINISHED')
                first_finished.set()
            else:
                with lock:events.append('SECOND_STARTED')
                self.assertFalse(first_finished.is_set());second_started.set()
            return dict(status='PROTECTED_FIXTURE')
        def ready():return [p(1)] if first_started.is_set() else []
        results,stopped=run_ready_cohort([p(0)],worker,ready,max_workers=2)
        self.assertFalse(stopped);self.assertEqual(len(results),2)
        self.assertEqual(events,['SECOND_STARTED','FIRST_PROTECTION_FINISHED'])

    def test_failed_protection_stops_later_admission_but_drains_started(self):
        started=Event();stop_published=Event();drained=Event();seen=[]
        def worker(plan,admission):
            seen.append(plan['candidate_id'])
            if plan['candidate_id']=='0':
                if not started.wait(3):raise AssertionError('sibling never started')
                admission.stop('FIXTURE_UNPROTECTED')
                stop_published.set()
            else:
                started.set()
                # This worker still owns its fill/protection after the stop.
                if not stop_published.wait(3):raise AssertionError('stop intent never published')
                drained.set()
            return dict(status='FIXTURE')
        def ready():return [p(2)] if stop_published.is_set() else []
        results,stopped=run_ready_cohort([p(0),p(1)],worker,ready,max_workers=2)
        self.assertTrue(stopped);self.assertTrue(drained.is_set())
        self.assertEqual(set(seen),{'0','1'});self.assertEqual(len(results),2)

    def test_duplicate_identity_symbol_and_frontier_do_not_repeat(self):
        calls=[]
        def worker(plan,admission):calls.append(plan['candidate_id']);return {}
        results,_=run_ready_cohort([p(0),p(0)],worker,lambda:[p(0),dict(p(0),candidate_id='alternate')],max_workers=1)
        self.assertEqual(calls,['0']);self.assertEqual(len(results),1)

    def test_callback_exception_does_not_abandon_started_worker(self):
        finished=Event()
        def worker(plan,admission):finished.set();return {}
        def complete(item):raise ValueError('fixture journal failure')
        with self.assertRaises(ValueError):run_ready_cohort([p(0)],worker,lambda:[],on_completed=complete)
        self.assertTrue(finished.is_set())

    def test_source_exception_drains_worker_and_stops_admission(self):
        done=Event();recorded=[]
        def worker(plan,admission):done.set();return {}
        def ready():raise ValueError('fixture source failure')
        with self.assertRaises(ValueError):run_ready_cohort([p(0)],worker,ready,on_completed=recorded.append)
        self.assertTrue(done.is_set())
        self.assertEqual(len(recorded),1)

    def test_failed_journal_callback_still_records_other_started_workers(self):
        both=Event();started=[];recorded=[];lock=Lock()
        def worker(plan,admission):
            with lock:
                started.append(plan['candidate_id'])
                if len(started)==2:both.set()
            if not both.wait(3):raise AssertionError('both workers must start')
            return {}
        def complete(item):
            recorded.append(item['candidate_id'])
            if len(recorded)==1:raise ValueError('first journal failure')
        with self.assertRaises(ValueError):run_ready_cohort([p(0),p(1)],worker,lambda:[],max_workers=2,on_completed=complete)
        self.assertEqual(set(recorded),{'0','1'})

    def test_resource_bound_not_operator_limit_changed(self):
        for options in (dict(max_workers=11),dict(max_workers=0),dict(poll_seconds=.01)):
            with self.assertRaises(ValueError):run_ready_cohort([],lambda *a:None,lambda:[],**options)
