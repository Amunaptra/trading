import json
from pathlib import Path
import tempfile
import unittest
from tools.audit_explosion_frozen_forward import read_lane


class FrozenLaneTests(unittest.TestCase):
    def fixture(self,root):
        folder=root/'data_lake/research/cpc_explosion_target_path_v1/hypotheses';folder.mkdir(parents=True)
        for i in range(6):
            r=dict(hypothesis_id=str(i),runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False)
            (folder/f'date={i}.jsonl').write_text(json.dumps(r)+'\n')
        return folder

    def test_complete_unique_source_and_hashes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.fixture(root);rows,proof=read_lane(root,'hypotheses')
            self.assertEqual((len(rows),len(proof)),(6,6))

    def test_duplicate_does_not_silently_first_write_win(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=self.fixture(root)
            with (folder/'date=1.jsonl').open('a') as f:f.write((folder/'date=0.jsonl').read_text())
            with self.assertRaisesRegex(ValueError,'duplicate'):read_lane(root,'hypotheses')

    def test_malformed_json_or_authority_not_ignored(self):
        for raw in ('{broken',json.dumps(dict(hypothesis_id='0',runtime_authority='V4',execution_authority='NONE',eligible_for_execution=False))):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);folder=self.fixture(root);(folder/'date=0.jsonl').write_text(raw)
                with self.assertRaises((ValueError,json.JSONDecodeError)):read_lane(root,'hypotheses')


if __name__=='__main__':unittest.main()
