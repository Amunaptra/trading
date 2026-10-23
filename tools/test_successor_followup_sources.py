"""Complete later closures, not loser-only or outcome-fitted source tests."""
from copy import deepcopy
from decimal import Decimal
import gzip
import json
import os
from pathlib import Path
import unittest

from tools.analyze_successor_joint_sources import analyze
from tools.capture_successor_joint_sources import targets


class FollowupSourceTests(unittest.TestCase):
    def fixture(self):
        base = Path(os.environ.get('SUCCESSOR_FOLLOWUP_FIXTURES',
                                   str(Path(__file__).resolve().parents[1] / 'research_lab/reports')))
        path = base / 'successor_matched_followup_sources_20261015_v1.json.gz'
        return json.loads(gzip.decompress(path.read_bytes()))

    def test_complete_sixteen_no_mutation_or_threshold_search(self):
        source = self.fixture()
        original = deepcopy(source)
        out = analyze(source, 16)
        self.assertEqual(source, original)
        self.assertEqual(out['groups']['ALL']['outcomes'], {'stop': 10, 'profit_lock': 4, 'tp1': 2})
        self.assertEqual(Decimal(out['groups']['ALL']['net']), Decimal('-3.10623713'))
        self.assertFalse(out['threshold_search'])
        self.assertFalse(out['causality_of_losses_proved'])
        self.assertFalse(out['economic_validation'])

    def test_review_cannot_drop_winners_or_duplicate_candidates(self):
        source = self.fixture()
        snapshot = dict(new_rows=[r['cash'] for r in source['rows']], new_owners={
            r['candidate']: dict(intent=dict(successor_signal_plan=r['signal'])) for r in source['rows']})
        review = dict(actual_new_count=16, rows=[dict(candidate=r['candidate'],
            symbol=r['cash']['symbol'], side=r['cash']['side'], outcome=r['cash']['outcome'],
            net=r['cash']['net_pnl_usdt']) for r in source['rows']])
        self.assertEqual(len(targets([review], snapshot)), 16)
        review['rows'].pop()
        with self.assertRaisesRegex(ValueError, 'review_count'):
            targets([review], snapshot)
        source['rows'][1] = deepcopy(source['rows'][0])
        with self.assertRaisesRegex(ValueError, 'duplicate_candidate'):
            analyze(source, 16)

    def test_original_price_event_corruption_is_not_normalized(self):
        source = self.fixture()
        source['rows'][0]['original_pattern_event']['symbol'] = 'CORRUPTED'
        with self.assertRaisesRegex(ValueError, 'event_checksum'):
            analyze(source, 16)


if __name__ == '__main__':
    unittest.main()
