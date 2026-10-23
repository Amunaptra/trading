import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from execution_layer_v4.tests.test_successor_demo_binding_v2 import fixture
from research_lab.cpc_successor_v1.signal_plan_v2 import digest
from research_lab.cpc_successor_v1.signal_outbox_v2 import (
    MAX_BYTES, MAX_PLANS, SignalPlanOutbox, encoded, read_current)


class SignalOutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'signal_plans.json'
        self.args = fixture()[2]
        self.plan = self.args['signal_plan']
        self.at = self.args['now_ms']
        self.box = SignalPlanOutbox(self.path, membership_sha256=self.plan['membership_sha256'],
            entry_policy_sha256=self.plan['entry_policy_sha256'], clock_fn=lambda:self.at)

    def read(self):
        return read_current(self.path, membership_sha256=self.plan['membership_sha256'],
            entry_policy_sha256=self.plan['entry_policy_sha256'], now_ms=self.at)

    def test_full_plan_roundtrip_both_sides_and_no_authority(self):
        short = fixture('short')[2]['signal_plan']
        original = copy.deepcopy(self.plan)
        report = self.box.publish([self.plan, short])
        self.assertEqual(report['active_plan_count'], 2)
        self.assertEqual(self.read(), [original, short])
        payload = json.loads(self.path.read_text())
        self.assertFalse(payload['orders_enabled'])
        self.assertEqual(payload['consumer_state'], 'V4_DISPATCH_NOT_ACTIVE')
        self.assertLess(self.path.stat().st_size, MAX_BYTES)

    def test_restart_duplicate_never_renews_original_expiry(self):
        self.box.publish([self.plan]); self.at += 100
        restarted = SignalPlanOutbox(self.path, membership_sha256=self.plan['membership_sha256'],
            entry_policy_sha256=self.plan['entry_policy_sha256'], clock_fn=lambda:self.at)
        result = restarted.publish([self.plan])
        self.assertEqual(result['added'], 0)
        self.assertEqual(result['duplicate'], 1)
        self.assertEqual(self.read()[0], self.plan)

    def test_expired_snapshot_is_empty_for_consumer_without_disk_refresh(self):
        self.box.publish([self.plan]); before = self.path.read_bytes()
        self.at = self.plan['expires_at_ms']
        self.assertEqual(self.read(), [])
        self.assertEqual(before, self.path.read_bytes())
        result = self.box.publish([self.plan])
        self.assertEqual(result['expired_before_write'], 1)
        self.assertEqual(result['active_plan_count'], 0)

    def test_commit_expiry_while_waiting_never_returns_active_plan(self):
        times = iter([self.at, self.plan['expires_at_ms']])
        self.box.clock = lambda:next(times)
        self.assertEqual(self.box.publish([self.plan])['active_plan_count'], 0)

    def test_tamper_and_full_plan_required(self):
        for mutation in (lambda p:p.update(stop_price='1'), lambda p:p.pop('join_evidence_id'),
                         lambda p:p.update(executable=True)):
            changed = copy.deepcopy(self.plan); mutation(changed)
            with self.assertRaises(ValueError):
                self.box.publish([changed])
        self.assertFalse(self.path.exists())

    def test_conflicting_same_close_preserves_existing_plan(self):
        self.box.publish([self.plan]); before = self.path.read_bytes()
        changed = dict(self.plan, target_price=str(float(self.plan['target_price'])+1))
        changed['plan_hash'] = digest({k:v for k,v in changed.items() if k != 'plan_hash'})
        with self.assertRaisesRegex(ValueError, 'conflict'):
            self.box.publish([changed])
        self.assertEqual(before, self.path.read_bytes())

    def test_bounds_and_invalid_snapshot_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'count_bound'):
            self.box.publish([self.plan]*(MAX_PLANS+1))
        self.path.write_bytes(b' '*(MAX_BYTES+1))
        with self.assertRaisesRegex(ValueError, 'byte_bound'):
            self.read()

    def test_seal_mismatch_and_future_rejected(self):
        self.box.publish([self.plan]); before = self.path.read_bytes()
        self.box.membership = '0'*64
        with self.assertRaisesRegex(ValueError, 'seal_invalid'):
            self.box.publish([self.plan])
        self.assertEqual(before, self.path.read_bytes())
        self.box.membership = self.plan['membership_sha256']
        self.at -= 100
        with self.assertRaisesRegex(ValueError, 'future'):
            self.read()

    def test_atomic_replace_failure_keeps_last_committed_file(self):
        self.box.publish([self.plan]); before = self.path.read_bytes(); self.at += 100
        with patch('research_lab.cpc_successor_v1.signal_outbox_v2.os.replace', side_effect=OSError):
            with self.assertRaises(OSError): self.box.publish([self.plan])
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(self.read(), [self.plan])

    def test_duplicate_slots_are_rejected_even_with_resealed_snapshot(self):
        self.box.publish([self.plan]); value = json.loads(self.path.read_text())
        value['plans'].append(self.plan)
        value['snapshot_hash'] = digest({k:v for k,v in value.items() if k != 'snapshot_hash'})
        self.path.write_bytes(encoded(value))
        with self.assertRaisesRegex(ValueError, 'duplicate_slot'): self.read()


class CoveragePublicationTests(unittest.IsolatedAsyncioTestCase):
    async def test_hook_before_projection_with_real_full_fixture(self):
        from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import make_worker, release, SYMBOLS
        from tools.probe_coverage_components_v2 import relabel
        args, joined, _ = fixture()
        with tempfile.TemporaryDirectory() as directory:
            worker, at = make_worker(directory)
            try:
                join = relabel(json.loads(json.dumps(joined).replace('ARPAUSDT','AAAUSDT')), SYMBOLS[0])
                join['evidence_id'] = digest({k:v for k,v in join.items() if k != 'evidence_id'})
                await worker.publish_signal_plans({'long':join})
                self.assertEqual(worker.signal_publication['state'], 'PUBLISHED')
                self.assertEqual(worker.signal_publication['active_plan_count'], 1)
                self.assertFalse(worker.snapshot()['orders_enabled'])
                self.assertEqual(worker.snapshot()['signal_publication']['consumer_state'], 'V4_DISPATCH_NOT_ACTIVE')
            finally: release(worker)

    async def test_publication_error_visible_without_market_backoff_and_recovers(self):
        from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import make_worker, release, SYMBOLS
        from tools.probe_coverage_components_v2 import relabel
        _, joined, _ = fixture()
        with tempfile.TemporaryDirectory() as directory:
            worker, _ = make_worker(directory)
            try:
                join = relabel(json.loads(json.dumps(joined).replace('ARPAUSDT','AAAUSDT')), SYMBOLS[0])
                join['evidence_id'] = digest({k:v for k,v in join.items() if k != 'evidence_id'})
                with patch.object(worker.signal_outbox, 'publish', side_effect=OSError):
                    await worker.publish_signal_plans({'long':join})
                self.assertEqual(worker.signal_publication['state'], 'PUBLICATION_FAILED')
                self.assertEqual(worker.market_backoff_until, 0)
                self.assertIn('signal_plan_publication_unavailable', worker.snapshot()['health_reasons'])
                await worker.publish_signal_plans({'long':join})
                self.assertEqual(worker.signal_publication['state'], 'PUBLISHED')
            finally: release(worker)


if __name__ == '__main__': unittest.main()
