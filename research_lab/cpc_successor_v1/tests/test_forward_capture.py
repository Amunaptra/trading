import copy
import tempfile
import unittest
import asyncio
import json
from pathlib import Path

from research_lab.cpc_successor_v1.capture_store import CaptureStore, candidate_has_snapshot
from research_lab.cpc_successor_v1.forward_ledger import ForwardLedger
from research_lab.cpc_successor_v1.run_forward_capture import validate_shortlist
from research_lab.cpc_successor_v1.run_forward_capture import capture


POLICY = {'max_snapshot_age_ms': 3600000, 'max_decision_age_ms': 3600000, 'max_shortlist': 12}


def sweep():
    return {'schema_version': 'CPCSuccessorStructureShortlistV1', 'runtime_authority': 'NONE',
            'execution_authority': 'NONE', 'eligible_for_execution': False,
            'as_of_ms': 100000, 'decision_time': 99999, 'shortlist': []}


class CaptureTests(unittest.TestCase):
    def test_crash_between_snapshot_and_admission_does_not_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = ForwardLedger(Path(folder) / 'forward.sqlite')
            snapshot = {'schema_version': 'CPCSuccessorSetupSnapshotV1', 'snapshot_id': 'frozen',
                'symbol': 'BTCUSDT', 'side': 'long', 'decision_time': 1000, 'evidence_frozen_at_ms': 1001,
                'runtime_authority': 'NONE', 'execution_authority': 'NONE'}
            ledger.append_snapshot(snapshot, inserted_at_ms=1002)
            self.assertTrue(candidate_has_snapshot(ledger, 1000, 'BTCUSDT', 'long'))
            self.assertFalse(candidate_has_snapshot(ledger, 1000, 'BTCUSDT', 'short'))

    def test_empty_fresh_shortlist_has_no_network_or_fake_snapshot(self):
        import time
        now = time.time_ns() // 1000000
        candidate = sweep()
        candidate.update(as_of_ms=now, decision_time=now-1000)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / 'research_lab/runtime'
            runtime.mkdir(parents=True)
            (runtime / 'cpc_successor_structure_sweep_latest.json').write_text(json.dumps(candidate))
            result = asyncio.run(capture(root, POLICY, {'diagnostics': []}))
            self.assertEqual(result['health_state'], 'IDLE_NO_SHORTLIST')
            self.assertEqual(result['subscribed_symbols'], [])

    def test_stale_sweep_cannot_create_measurements(self):
        with self.assertRaisesRegex(ValueError, 'shortlist_stale_or_future'):
            validate_shortlist(sweep(), POLICY, 3700001)

    def test_authority_and_capacity_fail_closed(self):
        candidate = sweep()
        candidate['execution_authority'] = 'DEMO'
        with self.assertRaisesRegex(ValueError, 'shortlist_authority_invalid'):
            validate_shortlist(candidate, POLICY, 100001)
        candidate = sweep()
        candidate['shortlist'] = [{}] * 13
        with self.assertRaisesRegex(ValueError, 'shortlist_resource_bound'):
            validate_shortlist(candidate, POLICY, 100001)

    def test_duplicate_candidates_rejected_before_network(self):
        candidate = sweep()
        row = {'symbol': 'BTCUSDT', 'side': 'long', 'decision_time': 99999,
               'status': 'EVIDENCE_READY', 'runtime_authority': 'NONE', 'execution_authority': 'NONE'}
        candidate['shortlist'] = [row, copy.deepcopy(row)]
        with self.assertRaisesRegex(ValueError, 'shortlist_duplicate_or_invalid_side'):
            validate_shortlist(candidate, POLICY, 100001)

    def test_rejected_controls_require_explicit_policy_and_preserve_cohort(self):
        candidate = sweep()
        row = {'symbol': 'USUSDT', 'side': 'long', 'decision_time': 99999,
               'status': 'EVIDENCE_READY', 'runtime_authority': 'NONE', 'execution_authority': 'NONE',
               'measurement_cohort': 'REJECTED_CONTROL',
               'selection_rejection_reasons': ['movement_overextended']}
        candidate['measurement_watchlist'] = [row]
        self.assertEqual(validate_shortlist(candidate, POLICY, 100001), [])
        enabled = dict(POLICY, include_rejected_measurement_controls=True)
        self.assertEqual(validate_shortlist(candidate, enabled, 100001), [row])
        row['selection_rejection_reasons'] = []
        with self.assertRaisesRegex(ValueError, 'measurement_rejection_identity_invalid'):
            validate_shortlist(candidate, enabled, 100001)

    def test_durable_marks_idempotent_and_conflicts_visible(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'capture.sqlite'
            store = CaptureStore(path)
            mark = {'e': 'markPriceUpdate', 's': 'BTCUSDT', 'E': 100001, 'p': '100'}
            for _ in range(2):
                store.append_mark(mark, received_ms=100010, allowed_symbols={'BTCUSDT'})
            reopened = CaptureStore(path)
            events = reopened.events('BTCUSDT', 100000, 100010, limit=10)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]['source'], 'binance_usdm_public_markPrice_1s')
            with self.assertRaisesRegex(ValueError, 'mark_conflicting_event'):
                reopened.append_mark(dict(mark, p='101'), received_ms=100011, allowed_symbols={'BTCUSDT'})

    def test_wrong_symbol_and_nonfinite_marks_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = CaptureStore(Path(folder) / 'capture.sqlite')
            mark = {'e': 'markPriceUpdate', 's': 'ETHUSDT', 'E': 100001, 'p': '100'}
            with self.assertRaisesRegex(ValueError, 'mark_identity_invalid'):
                store.append_mark(mark, received_ms=100010, allowed_symbols={'BTCUSDT'})
            with self.assertRaisesRegex(ValueError, 'mark_price_invalid'):
                store.append_mark(dict(mark, p='nan'), received_ms=100010, allowed_symbols={'ETHUSDT'})
