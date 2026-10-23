import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from research_lab.cpc_successor_v1.run_structure_sweep import _archive_selection
from research_lab.cpc_successor_v1.tests.test_orchestrator import row, THRESHOLDS


class SelectionAuditTests(unittest.TestCase):
    def test_partition_contains_every_rejected_row_and_frozen_clocks(self):
        result = {'decision_time': 1790870399999, 'as_of_ms': 1790870525751,
                  'measurement_policy_id': 'test'}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = _archive_selection(root, result, [row(confidence=.3, extension=4)], THRESHOLDS)
            path = root / metadata['path']
            self.assertIn('2026-10-01', str(path))
            self.assertEqual(metadata['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            payload = json.loads(gzip.decompress(path.read_bytes()))
            self.assertEqual(payload['as_of_ms'], result['as_of_ms'])
            self.assertEqual(payload['rows'][0]['selection_rejection_reasons'],
                             ['regime_confidence_below_bound', 'movement_overextended'])
            self.assertFalse(payload['eligible_for_execution'])
            self.assertEqual(list(path.parent.glob('*.tmp')), [])
