import json
from pathlib import Path
import tempfile
import unittest
from tools.analyze_successor_historical_impulse_origin import summarize,SYMBOLS,sha


class SummaryTests(unittest.TestCase):
    def fixture(self,root):
        items=[]
        for symbol in SYMBOLS:
            path=root/(symbol+'.json')
            path.write_text(json.dumps(dict(symbol=symbol,rows=[],archive_proof=[],input_bars=0)),encoding='utf-8')
            items.append(dict(symbol=symbol,sha256=sha(path),events=0))
        manifest=dict(results=items,errors=[],all_symbols_completed=True)
        (root/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
        return manifest

    def test_complete_zero_population_not_a_win(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);self.fixture(root);r=summarize(root)
            self.assertEqual(r['total_births'],0)
            self.assertTrue(all(g['ideal_mean_r'] is None for g in r['groups']))

    def test_missing_symbol_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);m=self.fixture(root);m['results'].pop()
            (root/'manifest.json').write_text(json.dumps(m),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'incomplete'):summarize(root)

    def test_result_bytes_changed_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);self.fixture(root)
            (root/(SYMBOLS[0]+'.json')).write_text('{}',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'hash'):summarize(root)

    def test_rehashed_foreign_event_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);m=self.fixture(root);path=root/(SYMBOLS[0]+'.json')
            value=json.loads(path.read_bytes());value['rows']=[dict(symbol='FOREIGN',event_id='x')]
            path.write_text(json.dumps(value),encoding='utf-8')
            m['results'][0].update(sha256=sha(path),events=1)
            (root/'manifest.json').write_text(json.dumps(m),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'foreign'):summarize(root)


if __name__=='__main__':unittest.main()
