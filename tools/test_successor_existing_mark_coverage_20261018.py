import copy
import json
from pathlib import Path
import unittest
from tools.analyze_successor_existing_mark_coverage_20261018 import analyze

PACK=Path(__file__).resolve().parents[1]/'data_lake/research/successor_recent_public_paths_20261018_v1'


class ExistingMarkCoverageTests(unittest.TestCase):
    def setUp(self):
        self.capture=json.loads((PACK/'existing_mark_coverage_v1.json').read_bytes())
        manifest=json.loads((PACK/'manifest.json').read_bytes());self.owners={}
        for group in manifest['groups']:
            self.owners.update({r['candidate']:r['owner'] for r in json.loads((PACK/group['name']/'capture.json').read_bytes())['owners']})

    def test_no_record_windows_are_unknown_not_false(self):
        out=analyze(self.capture,self.owners)
        self.assertEqual(out['unknown_hot_windows'],9)
        for row in out['rows']:
            if row['records']==0:self.assertIsNone(row['stop_touched'])

    def test_magic_public_mark_contact_is_observed_not_demo_trigger_proof(self):
        row=next(r for r in analyze(self.capture,self.owners)['rows'] if r['symbol']=='MAGICUSDT')
        self.assertTrue(row['stop_touched']);self.assertEqual(row['records'],1936)
        self.assertEqual(row['first_touch_ms'],1792303298005)
        self.assertEqual(row['first_touch_before_demo_exit_ms'],43062)
        self.assertFalse(row['full_tick_coverage']);self.assertFalse(row['demo_trigger_audit'])

    def test_wrong_environment_refused(self):
        self.capture['environment']='DEMO'
        with self.assertRaisesRegex(ValueError,'public_mark_identity'):analyze(self.capture,self.owners)

    def test_post_exit_data_refused(self):
        row=next(r for r in self.capture['rows'] if r['records'])
        row['records'][-1][0]=row['exit_ms']+1
        with self.assertRaisesRegex(ValueError,'record_clock'):analyze(self.capture,self.owners)

    def test_duplicate_event_refused(self):
        row=next(r for r in self.capture['rows'] if r['records'])
        row['records'].insert(1,copy.deepcopy(row['records'][0]))
        with self.assertRaisesRegex(ValueError,'record_clock'):analyze(self.capture,self.owners)

    def test_owner_clock_change_refused(self):
        self.capture['rows'][0]['exit_ms']+=1
        with self.assertRaisesRegex(ValueError,'owner_clock'):analyze(self.capture,self.owners)


if __name__=='__main__':unittest.main()
