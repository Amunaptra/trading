import json
from pathlib import Path
import tempfile
import unittest
from tools.summarize_successor_historical_price_layer import summarize, digest


class SummaryTests(unittest.TestCase):
    def fixture(self, root):
        base = dict(symbol='TEST', side='long', decision_time=0,
                    route='CLOSED_5M_BREAKOUT', paths={'120':'STOP_FIRST'})
        rows = [dict(base, signal_close_time=600000),
                dict(base, signal_close_time=300000, paths={'120':'TARGET_FIRST'})]
        result = dict(rows=rows, archive_proof=[], native_inventory_projection_parity_samples=6,
                      warmup_closed_hours=1600, first_measured_decision=0)
        path = root/'TEST.json'
        path.write_text(json.dumps(result))
        manifest = dict(errors=[], all_declared_symbols_completed=True,
                        results=[dict(symbol='TEST', sha256=digest(path), structural_candidates=2)])
        (root/'manifest.json').write_text(json.dumps(manifest))

    def test_first_is_causal_earliest_not_best_result(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); self.fixture(root); r=summarize(root)
            self.assertEqual((r['raw_observations'],r['first_eligible_hour_side_observations']), (2,1))
            groups=[g for g in r['groups'] if g['scope']=='overall']
            first=next(g for g in groups if g['population']=='first_eligible_per_hour_side')
            self.assertEqual(first['counts'], {'TARGET_FIRST':1})
            all_rows=next(g for g in groups if g['population']=='all_observations')
            self.assertEqual(all_rows['counts'], {'TARGET_FIRST':1,'STOP_FIRST':1})

    def test_changed_result_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); self.fixture(root)
            with (root/'TEST.json').open('a') as f: f.write(' ')
            with self.assertRaisesRegex(ValueError,'hash_mismatch'): summarize(root)

    def test_incomplete_run_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'manifest.json').write_text(json.dumps(dict(errors=['failure'],all_declared_symbols_completed=False)))
            with self.assertRaisesRegex(ValueError,'incomplete'): summarize(root)


if __name__=='__main__': unittest.main()
