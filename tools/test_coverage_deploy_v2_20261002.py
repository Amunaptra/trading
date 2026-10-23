import copy
import json
from pathlib import Path
import unittest
import tempfile

from tools.deploy_coverage_feed_v2_20261002 import derive_compose
from tools.verify_coverage_feed_v2_20261002 import audit_proof
from research_lab.cpc_successor_v1.segmented_audit_v2 import SegmentedAuditWriter


def previous():
    return json.loads(Path('deploy/truenas/cpc_successor_entry_feed_pilot_v2_app.json').read_text())['custom_compose_config']


class CoverageDeployTests(unittest.TestCase):
    def test_only_command_healthcheck_grace_and_known_writable_mounts_change(self):
        old = previous()
        original = copy.deepcopy(old)
        new = derive_compose(old)
        self.assertEqual(old, original)
        self.assertEqual(set(new['services']), {'feed'})
        before, after = old['services']['feed'], new['services']['feed']
        for key in set(before)-{'command', 'healthcheck', 'volumes'}:
            self.assertEqual(before[key], after[key])
        self.assertIn('--run-coverage', after['command'])
        writes = [v for v in after['volumes'] if v.endswith(':rw')]
        self.assertEqual(len(writes), 2)
        self.assertTrue(all('/entry_v2_coverage:' in v for v in writes))
        # Existing private masks/mounts never widened or copied to template.
        for v in before['volumes']:
            if v.endswith(':ro'):
                self.assertIn(v, after['volumes'])

    def test_unknown_service_command_resource_or_writable_scope_fails(self):
        for mode in ('service', 'command', 'memory', 'rw', 'duplicate'):
            old = previous()
            if mode == 'service': old['services']['other'] = {}
            if mode == 'command': old['services']['feed']['command'] = ['anything']
            if mode == 'memory': old['services']['feed']['mem_limit'] = '4g'
            if mode == 'rw': old['services']['feed']['volumes'].append('/tmp:/arbitrary:rw')
            if mode == 'duplicate': old['services']['feed']['volumes'].append(old['services']['feed']['volumes'][0])
            with self.assertRaises(ValueError):
                derive_compose(old)

    def test_cold_proof_links_actual_receipts_and_evaluations_without_hot_history(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with SegmentedAuditWriter(root) as writer:
                writer.append_batch([
                    dict(kind='LIVE_CLOSED_RECEIPT', recorded_at_ms=1001, receipt=dict(
                        symbol='AAAUSDT', close_time=1000, received_at_ms=1001,
                        receipt_origin='LIVE_WS_CLOSED_EVENT')),
                    dict(kind='PATTERN_EVALUATION', recorded_at_ms=1004, symbol='AAAUSDT',
                        close_time=1000, evaluated_at_ms=1004)])
            proof = audit_proof(root, 1001)
            self.assertEqual(proof['receipt_count'], 1)
            self.assertEqual(proof['evaluation_count'], 1)
            self.assertEqual(proof['close_to_evaluation_ms']['p95'], 4)
            self.assertEqual(proof['receipt_to_evaluation_ms']['maximum'], 3)
            p = next(root.glob('date=*/segment=*.jsonl'))
            with p.open('ab') as stream:
                stream.write(b'{')
            with self.assertRaisesRegex(ValueError, 'incomplete_row'):
                audit_proof(root, 1001)

    def test_cold_verifier_rejects_evaluation_without_actual_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with SegmentedAuditWriter(root) as writer:
                writer.append_batch([dict(kind='PATTERN_EVALUATION', recorded_at_ms=1004,
                    symbol='AAAUSDT', close_time=1000, evaluated_at_ms=1004)])
            with self.assertRaisesRegex(ValueError, 'without_ws_receipt'):
                audit_proof(root, 1001)

    def test_history_rate_is_explicitly_successful_gets_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with SegmentedAuditWriter(root) as writer:
                writer.append_batch([
                    dict(kind='REST_HISTORY_OBSERVATION', recorded_at_ms=1004, requested_at_ms=1001),
                    dict(kind='HISTORY_UNAVAILABLE', recorded_at_ms=1010, error_code='timeout')])
            proof = audit_proof(root, 1000)
            self.assertEqual(proof['max_successful_history_starts_in_rolling_minute'], 1)
            self.assertNotIn('max_history_starts_in_rolling_minute', proof)
            self.assertEqual(proof['history_rate_evidence'], 'SUCCESSFUL_GET_STARTS_ONLY_NOT_ALL_ATTEMPTS')
